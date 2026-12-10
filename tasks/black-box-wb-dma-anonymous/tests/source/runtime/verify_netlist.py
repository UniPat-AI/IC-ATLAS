"""Private fixed-cell submission adapter; shared intake owns all HDL parsing."""
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
sys.path[:0]=['/opt/chip/netlist','/opt/chip','/opt/chip/ppa_private']
from netlist_f_driver import run_functional,sha,save

FLOW=Path('/opt/chip/netlist/flow.json')
OUTPUT=Path('/logs/verifier')

def pinned_module(reference,name):
    path=Path(reference['path'])
    if sha(path)!=reference['sha256']:
        raise RuntimeError('shared netlist module differs from frozen flow')
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def main():
    OUTPUT.mkdir(parents=True,exist_ok=True)
    target=OUTPUT/'report.json';target.unlink(missing_ok=True)
    from private_integrity import validate_suite
    validate_suite(Path('/opt/chip'))
    flow=json.loads(FLOW.read_text())
    if flow.get('shared_modules_frozen') is not True:
        raise RuntimeError('new structural-netlist revision awaits frozen common modules')
    # The safe filesystem snapshot is also common code, run as the submitting
    # UID. No old RTL package preprocessor or compiler fallback is retained here.
    snapshotter=pinned_module(flow['snapshot_module'],'shared_fixedlib_snapshot')
    try:
        snapshot=getattr(snapshotter,flow['snapshot_function'])(
            Path('/app/submission'),OUTPUT/'netlist-snapshot',reader_uid=1000,
            timeout_sec=30,limits=flow['snapshot_limits'])
    except snapshotter.CandidateError as error:
        suite=json.loads(Path('/opt/grader/cases.json').read_text())
        save(target,{'status':'candidate_rejected','score':0.0,'passed':0,
                     'total':len(suite),'reason':str(error),'mapping_executed':False})
        return 0
    save(OUTPUT/'netlist-snapshot-receipt.json',snapshot)
    engine=pinned_module(flow['intake_module'],'shared_fixedlib_structural_intake')
    intake_path=OUTPUT/'netlist-intake.json'
    rc=engine.intake(Path(flow['config_path']),[Path(p['path'])for p in snapshot['files']],
        OUTPUT/'netlist-intake',intake_path,source_root=Path(snapshot['source_root']))
    accepted=json.loads(intake_path.read_text())
    if accepted['status']=='candidate_rejected':
        suite=json.loads(Path('/opt/grader/cases.json').read_text())
        save(target,{'status':'candidate_rejected','score':0.0,'passed':0,'total':len(suite),
                     'reason':accepted['error'],'mapping_executed':False,
                     'netlist_intake_path':str(intake_path),'netlist_intake_sha256':sha(intake_path)})
        return 0
    if rc or accepted['status']!='accepted':
        raise RuntimeError('shared structural intake failed: '+accepted.get('error','unknown infrastructure failure'))
    report=run_functional(intake_path,flow['functional_model'],OUTPUT/'netlist-functional',target,
                          runtime_dependencies=flow['compiler_runtime_dependencies'])
    report.update(ppa_direct_netlist_intake_path=str(intake_path),
                  ppa_direct_netlist_intake_sha256=sha(intake_path))
    report['ppa_direct_netlist_job_path']='/logs/verifier/direct-ppa-job.json'
    save(target,report)
    from bind_functional_registry import bind_report
    bind_report(report)
    save(target,report)
    if report['score']==1 and 'power_capture_unavailable'not in report:
        from netlist_job import write_job
        write_job(target,Path('/logs/verifier/direct-ppa-job.json'))
    print(json.dumps(report))
    return 0

if __name__=='__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        print(json.dumps({'status':'harness_error','error':str(error)}),file=sys.stderr)
        raise
