"""Private full-F adapter for the common fixed-library intake, no candidate synthesis.

Draft owner glue. It cannot enable a PPA entry before the shared executable,
model, resource profile and direct-P bridge are frozen and actually qualified.
"""
import argparse
import concurrent.futures
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback

sys.dont_write_bytecode=True
import verify as comparison
from safe_snapshot import snapshot_netlist, CandidateError as SnapshotRejected
import safe_snapshot
import functional_binding


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,sort_keys=True)+'\n')


def pinned(item):
    path=Path(item['path'])
    if not path.is_absolute() or path.is_symlink() or not path.is_file() or sha(path)!=item['sha256']:
        raise RuntimeError('trusted direct-netlist dependency mismatch: '+str(path))
    return path


def load(item,name):
    path=pinned(item);spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def compile_functional(functional,model,work,limits):
    work.mkdir(mode=0o755)
    inputs={}
    for source,name in [(functional,'functional.v'),(model,'fixed-cells.v'),(comparison.DRIVER,'tb.v')]:
        target=work/name;shutil.copyfile(source,target);inputs[name]=sha(target)
        target.chmod(0o644)
    runtime={str(pinned(ref)):ref['sha256'] for ref in limits['runtime_dependencies']}
    if not runtime:raise RuntimeError('complete actual compiler/runtime dependency closure required')
    os.chown(work,1002,1002)
    functional_profile=pinned(limits['functional_profile'])
    profile=json.loads(functional_profile.read_text())
    if profile['icarus_flags']!=['-g2012','-gno-specify','-DTETRAMAX'] or sha(model)!=profile['model_sha256']:
        raise RuntimeError('official functional model/profile mismatch')
    argv=['/usr/bin/iverilog']+profile['icarus_flags']+['-s','tb','-o','sim.vvp','functional.v','fixed-cells.v','tb.v']
    start=time.monotonic()
    code,out,err=comparison.run_bounded(argv,cwd=work,uid=1002,timeout=limits['wall_sec'],memory=limits['memory_bytes'],merge_output=True)
    (work/'compile.log').write_bytes(out)
    receipt={'format':'chip-direct-netlist-functional-compile-v1','argv':argv,'cwd':str(work),
             'compiler_uid':1002,'exit_code':code,'timed_out':code is None,'cleanup_errors':[],
             'seconds':time.monotonic()-start,
             'tools':[{'path':'/usr/bin/iverilog','sha256':sha('/usr/bin/iverilog')}],
             'runtime_dependencies':[{'path':path,'sha256':value} for path,value in runtime.items()],
             'inputs':[{'path':str((work/name).absolute()),'argv_path':name,'sha256_before':value,
                        'sha256_after':sha(work/name)} for name,value in inputs.items()],
             'inputs_unchanged':all(sha(work/name)==h for name,h in inputs.items()) and all(sha(path)==h for path,h in runtime.items()),
             'bounded_launcher':{'path':'/usr/bin/prlimit','sha256':sha('/usr/bin/prlimit'),
                 'address_space_bytes':limits['memory_bytes'],'process_group_wait_and_timeout_reap':True}}
    if code!=0 or not receipt['inputs_unchanged'] or not (work/'sim.vvp').is_file():
        save(work/'compile-receipt.json',receipt)
        raise RuntimeError('trusted fixed-model functional compilation failed')
    receipt['model']={'path':str((work/'sim.vvp').absolute()),'argv_path':'sim.vvp','sha256':sha(work/'sim.vvp')}
    receipt['outputs']=[receipt['model']]
    save(work/'compile-receipt.json',receipt)
    return work/'sim.vvp',work/'compile-receipt.json'


def grade(submission,work,profile):
    if profile.get('status')!='qualified_direct_netlist_runtime':
        raise RuntimeError('shared direct intake/model and actual mapped runtime profile are not frozen/qualified')
    config_path=pinned(profile['intake_config']);config=json.loads(config_path.read_text())
    engine=load(profile['intake_engine'],'trusted_fixedlib_intake')
    cases=comparison.load_cases();work.mkdir(parents=True,exist_ok=False)
    if sha(Path(safe_snapshot.__file__))!=profile['snapshot_helper_sha256']:
        raise RuntimeError('shared safe snapshot identity differs')
    snap=snapshot_netlist(submission,work/'submitted',reader_uid=1000,timeout_sec=profile['package']['wall_sec'],limits=profile['package']['limits'])
    records=snap['files'];save(work/'snapshot-receipt.json',snap)
    result_path=work/'intake-result.json'
    code=engine.intake(config_path,[Path(r['path']) for r in records],work/'intake',result_path,source_root=snap['source_root'])
    result=json.loads(result_path.read_text())
    if code==2 and result.get('status')=='candidate_rejected':
        report=comparison.rejected(cases,result.get('error','invalid fixed-library netlist'))
        report.update(F=0.0,submitted_sources=records,intake_result_sha256=sha(result_path))
        return report
    if code!=0 or result.get('status')!='accepted' or result.get('mapping_executed') is not False:
        raise RuntimeError('trusted direct intake unavailable: '+str(result.get('error')))
    functional=pinned(result['artifacts']['functional.v']);model=pinned(config['functional_model'])
    if sha(functional)!=result['functional_netlist_sha256'] or sha(model)!=result['functional_model_sha256']:
        raise RuntimeError('accepted same-view functional/model identity differs')
    executable,receipt=compile_functional(functional,model,work/'compile',profile['compile'])
    if sha(Path(functional_binding.__file__))!=profile['functional_binding_sha256']:
        raise RuntimeError('shared functional binding identity differs')
    bound=functional_binding.bind(result_path,receipt,(work/'functional-binding.json').absolute())
    save(work/'functional-binding-result.json',bound)
    replay=profile['replay']
    comparison.CASE_MEMORY_BYTES=replay['case_memory_bytes'];comparison.CASE_WALL_SEC=replay['case_wall_sec']
    comparison.REPLAY_BUDGET_SEC=replay['wall_sec'];comparison.DECLARED_CPUS=replay['max_parallel']
    comparison.DECLARED_MEMORY_MB=replay['memory_mb']
    items,workers=comparison.replay_cases(cases,executable,work,1002)
    runtime_health={'performed':False}
    if any(row.get('failure')=='simulation' for row in items.values()):
        # This unchanged shared diagnostic compiles/replays its own trusted
        # control design. It never resynthesizes or modifies submitted cells.
        # Preserve the original grader's runtime-fault distinction before F.
        save(work/'simulation-failure-records.json',items)
        try:
            comparison.simulator_control(1002)
            runtime_health={'performed':True,'status':'passed',
                            'scope':'trusted simulator control only, no candidate or PAD authority'}
        except Exception as error:
            save(work/'runtime-health.json',{'performed':True,'status':'failed','error':repr(error)})
            raise RuntimeError('trusted simulator control failed after mapped replay failure') from error
        save(work/'runtime-health.json',runtime_health)
    ordered=[items[c['id']] for c in cases];passed=sum(bool(r.get('passed')) for r in ordered);F=passed/len(cases)
    report={'status':'graded','F':F,'score':F,'passed':passed,'total':len(cases),'cases':ordered,'replay_workers':workers,
            'submitted_sources':records,'submitted_netlist_binding':result,'intake_result_path':str(result_path),
            'intake_result_sha256':sha(result_path),'functional_compile_receipt':{'path':str(receipt),'sha256':sha(receipt)},
            'actual_model_sha256':sha(executable),'functional_binding':bound['functional_binding'],
            'ppa_fields':bound['ppa_fields'],'functional_binding_path':bound['binding_path'],'oracle_comparator_sha256':sha(Path(comparison.__file__)),
            'runtime_health_control':runtime_health,
            'candidate_hardware_resynthesized':False,'scope':'actual same submitted fixed-library graph full F; no PAD assertion'}
    report['cost_status']='not_performed_by_functional_component'
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument('--profile',default='/opt/grader/netlist-profile.json')
    p.add_argument('--submission',default='/app/submission');p.add_argument('--work',default='/logs/verifier/direct-netlist')
    p.add_argument('--output',default='/logs/verifier/report.json');a=p.parse_args()
    try:
        report=grade(Path(a.submission),Path(a.work),json.loads(Path(a.profile).read_text()))
        # This is only a private F component. The final shared reward entry
        # separately binds direct AD/P and the actual reference baseline.
        code=0
    except SnapshotRejected as error:
        # File snapshot rejections are candidate errors; shared execution errors
        # are raised as RuntimeError and preserve infrastructure classification.
        cases=comparison.load_cases();report=comparison.rejected(cases,str(error));report.update(F=0.0);code=0
    except Exception as error:
        report={'status':'infrastructure_error','reward':None,'error':repr(error),'traceback':traceback.format_exc()};code=3
    Path(a.output).parent.mkdir(parents=True,exist_ok=True);save(a.output,report);return code


if __name__=='__main__':raise SystemExit(main())
