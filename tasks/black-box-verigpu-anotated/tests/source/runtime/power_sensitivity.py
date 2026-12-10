"""Native per-window initial-state sensitivity; official P remains mode0."""
import hashlib,json,math
from pathlib import Path,PurePosixPath
from netlist_verify import checked,load
SEED=20261107
LIMIT=0.01
CORE_SHA='f427d6df5f5288624469066c18111fad11ccb143cef6dbe9dc5c338f28983d54'
PAYLOAD_SHA='3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'

class PowerUnavailable(RuntimeError):
    """Completed estimation modes exceed the allowed window sensitivity."""

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ref(path):
    path=Path(path).resolve(strict=True);return dict(path=str(path),sha256=sha(path))
def dump(path,value):Path(path).write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n')
def require(value,reason):
    if not value:raise ValueError(reason)
def _metric_ref(row):return row.get('native_metrics',row.get('metric'))
def _case_ref(row):return row['case_record']

def verify(summary_ref,*,official_measurements,expected_ids,full_result_ref):
    """Recompute checks from actual records, full outputs, bindings and pin audit."""
    document=json.loads(checked(summary_ref).read_text());modes=document['modes']
    require(document.get('format')=='chip-native-P-sensitivity-v1' and len(modes)==3,'complete native P sensitivity document required')
    require([r['fill']for r in modes]==['0','1','random'] and [r['seed']for r in modes]==[None,None,SEED],'official0 plus all1 and fixed random modes required')
    require(document.get('F_result')==full_result_ref,'sensitivity belongs to another complete F')
    ids=list(expected_ids);require(len(ids)==len(set(ids)) and ids,'fixed unique P window IDs required')
    official={r['id']:_metric_ref(r)for r in official_measurements};require(set(official)==set(ids),'official P0 window set differs')
    values={};checks=[]
    for mode in modes:
        fill,seed=mode['fill'],(SEED if mode['fill']=='random'else 0)
        job=json.loads(checked(mode['job']).read_text());cfg=json.loads(checked(job['power_config']).read_text())
        require(job['full_functional_result']==full_result_ref,'P mode belongs to another F receipt')
        core=load(job['power_core'],'_sensitivity_native_core');require(job['power_core']['sha256']==CORE_SHA,'sensitivity native activity observer differs')
        capture=load(cfg['direct_netlist_runtime']['power_capture'],'_sensitivity_capture')
        binder=load(job['binding_validator'],'_sensitivity_f_binder')
        binding,_,state=capture.verify(job['power_binding'],intake_path=checked(job['intake']),functional_binding_ref=job['functional_binding'],
            rule_ref=cfg['direct_netlist_runtime']['power_init'],cell_model=checked(cfg['simulation_model']),binder=binder,fill=fill,seed=seed)
        require(state['fill']==fill and state['seed']==(seed if fill=='random'else None),'mode initial-state receipt differs')
        items={r['id']:r for r in mode['measurements']};require(len(items)==len(mode['measurements']) and set(items)==set(ids),'missing/duplicate sensitivity windows')
        cases={r['id']:r for r in job['power_cases']};require(set(cases)==set(ids),'mode job window set differs')
        input_checker=load(job['input_validator'],'_sensitivity_actual_input')
        for cid in ids:
            row=items[cid];metric_ref=_metric_ref(row);metric_path=checked(metric_ref);metric=json.loads(metric_path.read_text())
            if fill=='0':require(metric_ref==official[cid],'sensitivity substituted another official0 measurement')
            require(_case_ref(row)==cases[cid]['case_record'],'sensitivity case record differs from actual job')
            case=json.loads(checked(cases[cid]['case_record']).read_text());execution=json.loads(checked(case['execution']).read_text())
            checked(execution['vcd']);proof=input_checker.verify_event_input(case['execution'],job['power_binding'],case['input_provenance'])
            require(proof['qualified'] and proof['functional_case_id']==case['functional_case_id'],'mode complete input/gold comparison differs')
            require(metric.get('status')=='ok' and metric.get('core_sha256')==CORE_SHA and metric.get('power_case_id')==cid
                and metric.get('power_initial_state')==state and metric.get('full_functional_result_sha256')==full_result_ref['sha256']
                and metric.get('power_binding_sha256')==job['power_binding']['sha256']
                and metric.get('power_simulation_model_sha256')==binding['compiled_model']['sha256']
                and metric['bindings']['vcd']==execution['vcd']['sha256'],'native mode metric/binding differs')
            native=metric_path.parent/'analysis/native';artifacts=metric['activity_consumption']['artifacts'];paths={}
            for key in ['independent_vcd_activity','physical_pin_inventory','annotation_snapshot','consumed_activity']:
                value=artifacts[key];relative=PurePosixPath(value['path']);require(not relative.is_absolute() and '..'not in relative.parts,'unsafe native activity artifact path')
                paths[key]=checked(dict(path=str(native/relative),sha256=value['sha256']))
            audit=core.verify_activity_consumption_result(metric,activity_path=paths['independent_vcd_activity'],pins_path=paths['physical_pin_inventory'],
                annotation_path=paths['annotation_snapshot'],consumed_path=paths['consumed_activity'],expected_payload_sha256=PAYLOAD_SHA)
            require(audit['qualified'] and metric['coverage']['fraction']==1 and not metric['coverage']['unknown_pins'] and not metric['coverage']['missing_pins'],'incomplete physical-pin mode activity')
            number=metric['power']['total_w'];require(type(number)in(int,float) and math.isfinite(number) and number>=0,'invalid measured sensitivity power')
            values[(fill,cid)]=number
    for fill in ['1','random']:
        for cid in ids:
            base,value=values[('0',cid)],values[(fill,cid)]
            relative=abs(value-base)/base if base else (0.0 if value==base else None)
            passed=relative is not None and relative<=LIMIT
            checks.append(dict(id=cid,fill=fill,seed=SEED if fill=='random'else None,official_P0=base,sensitivity_power=value,relative_difference=relative,passed=passed))
    require(document.get('checks')==checks,'sensitivity arithmetic receipt does not reproduce')
    if not all(r['passed']for r in checks):raise PowerUnavailable('native initial-state sensitivity exceeds1percent in a complete power window')
    return dict(status='passed',window_count=len(ids),actual_modes=3,relative_limit=LIMIT,checks=checks,checker_sha256=sha(__file__))

def produce(config,full_path,official_job,official_measurements,work,*,run_manager):
    """Measure1/random on every complete power case;0 is already measured."""
    work=Path(work);work.mkdir(parents=True,exist_ok=False);builder=load(config['job_builder'],'_sensitivity_job_builder')
    modes=[dict(fill='0',seed=None,job=ref(official_job),measurements=official_measurements)]
    for fill,seed in [('1',0),('random',SEED)]:
        root=work/('mode-'+fill);root.mkdir()
        job_ref=builder.build(checked(config['job_inputs']),full_path,root/'inputs',run_manager=run_manager,initialization_fill=fill,initialization_seed=seed)
        job=json.loads(checked(job_ref).read_text());power=load(job['power_adapter'],'_sensitivity_measure_'+fill);rows=[]
        for ordinal,item in enumerate(job['power_cases']):
            directory=root/('window-'+str(ordinal));directory.mkdir();metric=directory/'native-power.json'
            result=power.measure_case(checked(job['power_config']),checked(job['intake']),checked(job['functional_binding']),checked(item['case_record']),full_path,
                job['expected_functional_case_ids'],directory/'analysis',metric,power_plan_path=checked(job['power_plan']),run_manager=run_manager,
                power_binding_path=checked(job['power_binding']),initialization_fill=fill,initialization_seed=seed)
            if result.get('status')!='ok':
                reason=str(result.get('reason'))
                if 'with known values'in reason:raise PowerUnavailable('native P sensitivity activity unavailable: '+reason)
                raise RuntimeError('native P sensitivity tool failure: '+reason)
            rows.append(dict(id=item['id'],native_metrics=ref(metric),case_record=item['case_record']))
        modes.append(dict(fill=fill,seed=seed if fill=='random'else None,job=job_ref,measurements=rows))
    ids=[r['id']for r in modes[0]['measurements']];values={(m['fill'],r['id']):json.loads(checked(_metric_ref(r)).read_text())['power']['total_w']for m in modes for r in m['measurements']}
    checks=[]
    for fill in ['1','random']:
        for cid in ids:
            a,b=values[('0',cid)],values[(fill,cid)];delta=abs(b-a)/a if a else (0.0 if a==b else None)
            checks.append(dict(id=cid,fill=fill,seed=SEED if fill=='random'else None,official_P0=a,sensitivity_power=b,relative_difference=delta,passed=delta is not None and delta<=LIMIT))
    path=work/'sensitivity.json';dump(path,dict(format='chip-native-P-sensitivity-v1',F_result=ref(full_path),modes=modes,checks=checks))
    verify(ref(path),official_measurements=official_measurements,expected_ids=ids,full_result_ref=ref(full_path))
    return ref(path)
