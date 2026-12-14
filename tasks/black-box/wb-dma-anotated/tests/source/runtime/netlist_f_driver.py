"""Private WB glue around the common same-netlist F/P cycle transport."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import time
from concurrent.futures import ProcessPoolExecutor,as_completed
from decimal import Decimal

class PowerBodyMismatch(RuntimeError):
    """A P-only replay differs at an original defined output; retain full F."""

def sha(path):
    with Path(path).open('rb')as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def save(path,value):
    Path(path).write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n')

def ref(path):
    path=Path(path).resolve()
    return {'path':str(path),'sha256':sha(path)}

def checked(reference):
    path=Path(reference['path']).resolve()
    if sha(path)!=reference['sha256']:raise RuntimeError('trusted artifact changed: '+str(path))
    return path

def load(reference,name):
    path=checked(reference)
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def rows_for(case,interface,config):
    decoder=load(config['functional_runtime']['trace_decoder'],'original_WB_trace_reader')
    order=[name for name in interface['inputs']if name!='clk']
    return list(decoder.trace_rows('/opt/grader',case['trace'],interface,input_pins=order))

def one_case(case,profile,interface,config,work,*,capture_start_fs=None):
    cycle=load(config['functional_runtime']['cycle_replay'],'shared_fixedcell_case_cycle')
    alignment=load(config['functional_runtime']['step_alignment'],'shared_step_comparator_transport')
    rows=rows_for(case,interface,config)
    execution=cycle.run_case(profile,[row[0]for row in rows],work,timeout=600,
                             uid=1002,capture_start_fs=capture_start_fs)
    runtime=config['functional_runtime']
    try:
        summary=alignment.compare_step_recorded(execution['output']['path'],interface,rows,
            Path('/opt/grader')/case['trace']['file'],case['trace']['format'],case['name'],
            runtime['comparator']['sha256'],comparator_path=runtime['comparator']['path'],
            decoder_path=runtime['trace_decoder']['path'],expected_decoder_sha256=runtime['trace_decoder']['sha256'],
            runtime_receipt=execution,strict=capture_start_fs is not None,return_case_result=True)
    except RuntimeError as error:
        if capture_start_fs is not None and str(error)=='native mapped replay differs from original oracle-defined outputs':
            raise PowerBodyMismatch('power replay differs from original defined outputs')from error
        raise
    save(Path(work)/'alignment-summary.json',summary)
    return {'case_result':summary['case_result'],'execution':ref(Path(work)/'case-execution.json'),
            'alignment_summary':ref(Path(work)/'alignment-summary.json'),
            'observed':dict(execution['output'])}


def prepare_power_profile(config,intake_path,fixed_model,work,profile,binding_path,runtime_dependencies):
    """The public power-only INIT rule; the full F result is already immutable."""
    support=config['direct_netlist_runtime']
    power=load(support['power_capture'],'native_power_view')
    cycle=load(config['functional_runtime']['cycle_replay'],'native_power_cycle')
    binder=load(config['functional_runtime']['functional_binding'],'native_power_binder')
    view=power.build_view(support['power_init'],intake_path,fixed_model,Path(work)/'power-view')
    fref=ref(binding_path)
    if view['noop']:
        if checked(view['view']).read_bytes()!=checked(view['functional_view']).read_bytes():
            raise RuntimeError('no-op power view differs from F')
        power_profile,power_binding=profile,fref
    else:
        power_profile=cycle.compile_model(checked(view['view']),fixed_model,profile['interface'],Path(work)/'power-compiled',
            compiler='/opt/ppa-cad/bin/iverilog',vvp='/opt/ppa-cad/bin/vvp',
            plugin=profile['plugin'],clock_port=profile['clock_port'],timeout=300,uid=None,extra_sources=(checked(view['power_cells']),))
        receipt_path=checked(power_profile['compile_receipt']);receipt=json.loads(receipt_path.read_text())
        if any(sha(item['path'])!=item['sha256']for item in runtime_dependencies):
            raise RuntimeError('native compiler dependency changed during power compilation')
        receipt['runtime_dependencies'] += [dict(item)for item in runtime_dependencies]
        save(receipt_path,receipt);power_profile['compile_receipt']=ref(receipt_path)
        profile_path=Path(work)/'power-compiled/model-profile.json';save(profile_path,power_profile)
        power_binding,_=power.write_binding(intake_path=intake_path,functional_binding_path=binding_path,
            rule_ref=support['power_init'],cell_model=fixed_model,view=view['view'],state=view['state'],power_cells=view['power_cells'],
            compile_receipt_path=receipt_path,profile_path=profile_path,binder=binder,output=Path(work)/'power-binding.json')
    _,_,state=power.verify(power_binding,intake_path=intake_path,functional_binding_ref=fref,
        rule_ref=support['power_init'],cell_model=fixed_model,binder=binder)
    return power_profile,{'binding':power_binding,'summary':state}

def run_functional(intake_result,model_reference,work,output,*,runtime_dependencies,uid=1002):
    config_path=Path('/opt/chip/netlist/config.json')
    config=json.loads(config_path.read_text())
    accepted=json.loads(Path(intake_result).read_text())
    if accepted['status']!='accepted'or accepted['mapping_executed']is not False or accepted['config_sha256']!=sha(config_path):
        raise RuntimeError('accepted direct-netlist source/config is required')
    functional=checked(accepted['artifacts']['functional.v'])
    for key in ('hardware.json','physical.v','initial-state.json'):checked(accepted['artifacts'][key])
    fixed_model=checked(model_reference)
    if sha(fixed_model)!=accepted['functional_model_sha256']:
        raise RuntimeError('fixed cells differ from accepted netlist')
    work=Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    cycle=load(config['functional_runtime']['cycle_replay'],'shared_fixedcell_compile_cycle')
    binder=load(config['functional_runtime']['functional_binding'],'root_functional_binding_r2')
    plugin_source=checked(config['functional_runtime']['settle_plugin'])
    plugin=work/'named_settle.vpi';shutil.copy2(plugin_source,plugin);plugin.chmod(0o444)
    original=json.loads(Path('/opt/chip/interface.json').read_text())
    interface={'inputs':original['inputs'],'outputs':original['outputs']}
    if any(sha(item['path'])!=item['sha256']for item in runtime_dependencies):
        raise RuntimeError('native tool dependency differs before actual compilation')
    before_dependencies=[dict(item)for item in runtime_dependencies]
    started=time.monotonic()
    profile=cycle.compile_model(functional,fixed_model,interface,work/'compiled',
        compiler='/opt/ppa-cad/bin/iverilog',vvp='/opt/ppa-cad/bin/vvp',plugin=ref(plugin),timeout=300,uid=None)
    receipt_path=Path(profile['compile_receipt']['path'])
    receipt=json.loads(receipt_path.read_text())
    if any(sha(item['path'])!=item['sha256']for item in before_dependencies):
        raise RuntimeError('native compiler dependency changed during actual execution')
    shutil.copy2(receipt_path,work/'functional-compile-receipt.original.json')
    receipt['runtime_dependencies'] += before_dependencies
    save(receipt_path,receipt)
    profile['compile_receipt']=ref(receipt_path)
    save(work/'compiled/model-profile.json',profile)
    binding=binder.bind(intake_result,receipt_path,work/'functional-binding.json')
    # Real ABI health on the same compiled model; not an extra functional case.
    zero=[0]*(len(interface['inputs'])-1)
    health=cycle.run_case(profile,[list(zero)for _ in range(3)],work/'transport-health',timeout=30,uid=uid)
    if health['original_complete_input_rows']!=3:raise RuntimeError('native named-event ABI health failed')
    from case_replay import replay_workers
    suite=json.loads(Path('/opt/grader/cases.json').read_text())
    if not suite or len({c['name']for c in suite})!=len(suite):raise RuntimeError('empty/duplicate trusted case set')
    workers=replay_workers();records={};case_records={}
    ordered=sorted(suite,key=lambda case:-case['trace']['cycles'])
    with ProcessPoolExecutor(max_workers=workers)as pool:
        futures={pool.submit(one_case,case,profile,interface,config,work/('F-case-'+str(index).zfill(4))):case
                 for index,case in enumerate(ordered)}
        for future in as_completed(futures):
            case=futures[future];row=future.result();records[case['name']]=row['case_result'];case_records[case['name']]=row
            save(work/'F-progress.json',{'completed':len(records),'total':len(suite),'passed':sum(x['passed']for x in records.values())})
    passed=sum(record['passed']for record in records.values())
    report={'format':'chip-direct-netlist-full-functional-v1','status':'graded','score':round(passed/len(suite),6),
        'passed':passed,'total':len(suite),'case_results':records,'case_records':case_records,
        'cases':[dict(name=case['name'],group=case['group'],**records[case['name']])for case in suite],
        'binding_path':binding['binding_path'],'binding_sha256':binding['binding_sha256'],
        **binding['ppa_fields'],'ppa_direct_netlist_intake_path':str(Path(intake_result)),
        'ppa_direct_netlist_intake_sha256':sha(intake_result),'mapping_executed':False,
        'compiled_profile':ref(work/'compiled/model-profile.json'),'transport_health':ref(work/'transport-health/case-execution.json'),
        'replay':{'workers':workers,'order':'longest first','fresh_model_per_case':True,'seconds':time.monotonic()-started},
        'runtime_cleanup_scope':'common success-path pilot; isolated timeout descendant qualification remains separate',
        'PPA_measurement_or_reward_performed':False}
    save(output,report)
    if passed!=len(suite):
        report['PPA_skipped_incomplete_function']=True;save(output,report);return report
    # Fixed original P cases, only after complete F=1; the x->0 view is confined to P.
    power_profile,power_model=prepare_power_profile(config,intake_result,fixed_model,work,profile,work/'functional-binding.json',before_dependencies)
    report['power_initial_state']=power_model['summary']
    plan_path=Path('/opt/chip/ppa_private/power-plan.json')
    plan=json.loads(plan_path.read_text());by_id={c['name']:c for c in suite};captures={}
    sources=json.loads(Path('/opt/chip/ppa_private/power-workload.json').read_text())['configurations']['default']['case_sources']
    for index,item in enumerate(plan['cases']):
        identifier=item['functional_case_id'];case=by_id[identifier];rows=rows_for(case,interface,config)
        stimulus=Path('/opt/chip/ppa_private')/sources[item['id']]['path']
        data=stimulus.read_bytes()
        if sha(stimulus)!=item['stimulus_sha256'] or data!=''.join(' '.join(map(str,row[0]))+'\n'for row in rows).encode():
            raise RuntimeError('original fixed P stimulus differs from complete F inputs')
        fs=Decimal(item['window']['start_tick'])*Decimal(str(item['window']['time_unit_s']))*Decimal('1e15')
        if fs!=fs.to_integral_value():raise RuntimeError('fixed capture start is not an exact fs')
        case_work=work/('P-case-'+str(index).zfill(2))
        try:
            row=one_case(case,power_profile,interface,config,case_work,capture_start_fs=int(fs))
        except PowerBodyMismatch as error:
            report['power_capture_unavailable']={'status':'unavailable','reason':str(error),'power_case_id':item['id']}
            save(output,report);return report
        summary=json.loads(Path(row['alignment_summary']['path']).read_text())
        if summary['case_result']!=records[identifier]:raise RuntimeError('P replay differs from original F comparison')
        derived=dict(summary,observed=row['observed'],derived_from=row['alignment_summary'])
        save(case_work/'power-alignment.json',derived)
        execution=json.loads(Path(row['execution']['path']).read_text())
        case_record={'format':'chip-direct-netlist-power-case-v1','power_model':power_model,'power_case_id':item['id'],
            'functional_case_id':identifier,'execution':row['execution'],'alignment':ref(case_work/'power-alignment.json'),
            'original_stimulus':ref(stimulus),'scope':execution['vcd']['scope'],'window_exact':item['window'],
            'testcase_manifest_sha256':sha(plan_path),
            'replay_driver_sha256':config['functional_runtime']['cycle_replay']['sha256']}
        save(case_work/'power-case.json',case_record);captures[item['id']]=ref(case_work/'power-case.json')
    report['fixed_power_case_captures']=captures
    report['fixed_power_plan_sha256']=sha(plan_path)
    save(output,report)
    return report
