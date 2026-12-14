#!/usr/bin/env python3
"""Freeze submitted cells, replay every complete case, then measure that same graph."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
import multiprocessing
import argparse,gzip,hashlib,importlib.util,itertools,json,math,os,signal,sys,traceback

P=Path('/opt/chip/netlist-private')
Q=Path('/opt/chip/ppa_private')
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(Q))
import current_gold
from native_failures import diagnosed_frontend_rejection
H=Path('/opt/grader/hidden')
LOG=Path('/logs/verifier')
COMPARISON_POOL=None

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def sha(path):
    with Path(path).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ref(path):return {'path':str(Path(path).resolve()),'sha256':sha(path)}
def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.tmp');tmp.write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n');tmp.replace(path)
def checked(item):
    p=Path(item['path'])
    if sha(p)!=item['sha256']:raise RuntimeError('trusted artifact changed: '+str(p))
    return p
class PowerUnavailable(RuntimeError):
    """Candidate-attributable power unavailability after a complete functional pass: F kept, no final reward."""
POWER_STATE_KEYS=('format','rule','fill','seed','scoring_rule_view','functional_view_sha256','power_view_sha256',
    'official_model_sha256','power_cells_sha256','private_catalog_sha256','helper_sha256',
    'determinized_state_instances','udp_initial_values','determinized_via_INIT_Q','notifier_assignments','external_storage_determinized_bits')
def power_view(intake,work,*,fill='0',seed=0):
    """Separate UDP-initial-value clones; original vendor source and F stay unchanged."""
    rule=load(Q/'power_init.py','official_measurement_initial_state_rule')
    functional=checked(intake['artifacts']['functional.v']);work.mkdir(exist_ok=False)
    view=work/'power-functional.v';clones=work/'private-power-cells.v';state=work/'power-init.json'
    receipt=rule.write(functional,'/opt/chip/netlist/cells.v',view,clones,state,fill=fill,seed=seed)
    if (receipt['rule']!=rule.RULE or receipt['fill']!=fill or receipt['scoring_rule_view']is not (fill=='0')
            or receipt['determinized_via_INIT_Q']!=0 or receipt['notifier_assignments']!=0
            or receipt['external_storage_determinized_bits']!=0
            or receipt['functional_view_sha256']!=intake['functional_netlist_sha256']
            or receipt['official_model_sha256']!=sha('/opt/chip/netlist/cells.v')
            or receipt['power_view_sha256']!=sha(view)or receipt['power_cells_sha256']!=sha(clones)):
        raise RuntimeError('official measurement-only UDP estimate differs from fixed rule')
    view.chmod(0o444);clones.chmod(0o444);state.chmod(0o444)
    summary={k:receipt[k]for k in POWER_STATE_KEYS}
    return ref(view),summary,{'power_rule_module':ref(Q/'power_init.py'),'power_private_catalog':ref(Q/'private-catalog.json'),'power_view_file':ref(view),'power_clone_cells':ref(clones),'power_initial_state_receipt':ref(state)}
def power_context():
    def normalize(x):
        if isinstance(x,dict):
            if set(x)=={'path','sha256'}:return {'sha256':x['sha256']}
            return {k:normalize(v)for k,v in x.items()}
        if isinstance(x,list):return[normalize(v)for v in x]
        return x
    context={'configuration':normalize(json.loads((Q/'power-config.json').read_text())),'power_engine_sha256':sha(Q/'power_core.py'),'observer_sha256':sha(Q/'observer.py'),'fixed_model_sha256':sha('/opt/chip/netlist/cells.v'),'driver_sha256':sha(HERE/'driver.v'),'power_init_sha256':sha(Q/'power_init.py'),'power_stimulus_sha256':sha(Q/'power_stimulus.py'),'power_stimulus_roles_sha256':sha(Q/'power-stimulus-storage.json'),'output_qualification_sha256':sha(HERE/'output_qualification.py'),'power_preparation_manifest_sha256':sha(Q/'power-preparation.json'),'private_catalog_sha256':sha(Q/'private-catalog.json'),'functional_profile_sha256':sha(Q/'simulation.json')}
    return hashlib.sha256(json.dumps(context,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def decompress(src,dst):
    with gzip.open(src,'rb')as a,Path(dst).open('xb')as b:
        while chunk:=a.read(1<<20):b.write(chunk)

INTERFACE=json.loads((HERE/'interface.json').read_text())
OUTS=list(INTERFACE['outputs']);WIDTHS=list(INTERFACE['outputs'].values())
def compare(expected,actual,count,offset=0):
    first=None;cycles=0;defined=0;cache={}
    value_table=bytes.maketrans(b'xz',b'00')
    known_table=bytes.maketrans(b'01xz',b'1100')
    whitespace=b' \t\r\n'
    with gzip.open(expected,'rb')as e,Path(actual).open('rb')as a:
        for cycle,(x,y)in enumerate(itertools.zip_longest(e,itertools.islice(a,offset,None))):
            cycles+=1
            if x is None or y is None:
                first=first or {'cycle':cycle,'reason':'sample count differs'};continue
            defined+=x.count(b'0')+x.count(b'1')
            if x==y:continue
            # Integer bit masks perform the same complete known-bit comparison
            # in native code; an X-only difference no longer walks every bit
            # in Python. Every actual sample is still read and compared.
            if x not in cache:
                if len(cache)>=4096:cache.clear()
                cache[x]=(int(x.translate(value_table,whitespace),2),int(x.translate(known_table,whitespace),2))
            expected_value,known=cache[x]
            actual_value=int(y.translate(value_table,whitespace),2)
            actual_known=int(y.translate(known_table,whitespace),2)
            if ((actual_value^expected_value)&known)==0 and (actual_known&known)==known:continue
            if first is not None:continue
            xs,ys=x.split(),y.split()
            if len(xs)!=len(OUTS)or len(ys)!=len(OUTS)or any(len(v)!=w or set(v)-set(b'01xz')for v,w in zip(ys,WIDTHS)):
                raise RuntimeError('trusted simulator emitted malformed output sample')
            for name,width,s,t in zip(OUTS,WIDTHS,xs,ys):
                if len(s)!=width or set(s)-set(b'01x'):raise RuntimeError('hidden netlist gold is corrupt')
                for bit,(u,v)in enumerate(zip(s,t)):
                    if u in(48,49) and u!=v:first=first or {'cycle':cycle,'port':name,'bit_from_msb':bit,'expected':chr(u),'actual':chr(v)}
    if cycles!=count:raise RuntimeError('hidden case sample count differs from fixed denominator manifest')
    return {'passed':first is None,'cycles':cycles,'defined_bits_compared':defined,'first_mismatch':first}

def run_checked(manager,argv,cwd,timeout,stem):
    actual=manager.run_process(list(map(str,argv)),cwd,timeout,stem=stem)
    if actual.get('exit_code')!=0 or actual.get('timed_out')is not False or actual.get('cleanup_errors')!=[]or actual.get('owned_process_tree_reaped')is not True:
        raise RuntimeError('trusted native tool failed or cleanup is incomplete: '+stem)
    return actual

def compile_model(manager,intake,work,observer=None,netlist=None,power_cells=None):
    work.mkdir(exist_ok=False)
    inputs=[checked(intake['artifacts']['functional.v'] if netlist is None else netlist),Path('/opt/chip/netlist/cells.v'),HERE/'driver.v']
    if observer:inputs.append(observer)
    if power_cells is not None:inputs.append(checked(power_cells))
    before={str(p):sha(p)for p in inputs}
    model=work/'model.vvp'
    argv=[Path('/opt/ppa-cad/bin/iverilog'),'-g2012','-gno-strict-declaration','-gno-specify','-DTETRAMAX','-s','tb']
    if observer:argv+=['-s','chip_own_wave_observer']
    argv+=['-o',model,*inputs]
    actual=run_checked(manager,argv,work,300,'compile')
    receipt={'format':'chip-direct-netlist-functional-compile-v1','argv':list(map(str,argv)),'cwd':str(work),'compiler_uid':os.geteuid(),'exit_code':actual['exit_code'],'timed_out':actual['timed_out'],'cleanup_errors':actual['cleanup_errors'],'inputs_unchanged':all(sha(p)==v for p,v in before.items()),'inputs':[{'path':str(p),'argv_path':str(p),'sha256_before':before[str(p)],'sha256_after':sha(p)}for p in inputs],'tools':[ref('/opt/ppa-cad/bin/iverilog'),ref('/opt/ppa-cad/bin/vvp')],'runtime_dependencies':[],'model':dict(ref(model),argv_path=str(model)),'execution':actual,'functional_profile':{'original_model_sha256':sha('/opt/chip/netlist/cells.v'),'public_profile_sha256':sha(Q/'simulation.json'),'defines':['TETRAMAX'],'undefined':['NTC','RECREM'],'specify_enabled':False,'sdf_annotation':False},'power_clone_cells':power_cells}
    if not receipt['inputs_unchanged']:raise RuntimeError('functional compiler input changed')
    save(work/'compile-receipt.json',receipt)
    return model,work/'compile-receipt.json'

def replay_one(manager,model,case,work):
    work.mkdir(exist_ok=False)
    stimulus=H/case['stimulus']['file'];gold=H/case['expected']['file']
    if sha(stimulus)!=case['stimulus']['sha256']or sha(gold)!=case['expected']['sha256']:raise RuntimeError('hidden input/gold changed')
    raw=work/'stimulus.txt';decompress(stimulus,raw)
    if sha(raw)!=case['raw_stimulus_sha256']:raise RuntimeError('hidden stimulus bytes changed')
    actual=work/'actual.txt'
    if case.get('stimulus_format')=='public-raw-events-v1':
        compiled=json.loads((Path(model).parent/'compile-receipt.json').read_text())
        if not compiled['inputs_unchanged']or sha(model)!=compiled['model']['sha256']:
            raise RuntimeError('event case functional model source binding changed')
        netlist=compiled['inputs'][0]['path'];cells=compiled['inputs'][1]['path']
        if sha(netlist)!=compiled['inputs'][0]['sha256_after']or sha(cells)!=compiled['inputs'][1]['sha256_after']:
            raise RuntimeError('event case must use exactly the accepted F source and official model')
        argv=[sys.executable,'-I','-B',str(HERE/'event_case.py'),'--stimulus',str(raw),'--netlist',netlist,'--cells',cells,'--output',str(actual),'--receipt',str(work/'event-receipt.json')]
    elif case.get('stimulus_format','native-batch')=='native-batch':
        argv=['/opt/ppa-cad/bin/vvp','-n',str(model),'+input='+str(raw),'+output='+str(actual)]
    else:raise RuntimeError('unsupported trusted functional stimulus format')
    execution=manager.run_process(argv,work,900,stem='replay')
    if execution.get('cleanup_errors')!=[] or execution.get('owned_process_tree_reaped')is not True:
        raise RuntimeError('native replay ownership cleanup is incomplete')
    if execution.get('timed_out')is True:
        # A declared candidate resource limit is a failed whole case. Do not
        # pretend a partial output was a complete functional comparison.
        rows=0
        if actual.exists():
            with actual.open('rb')as stream:
                for line in stream:rows+=int(line.endswith(b'\n'))
        result={'name':case['name'],'passed':False,'evaluated':True,'resource_excess':'replay_wall_timeout','replay_wall_limit_seconds':900,'expected_samples':case['cycles'],'samples':rows,'cycles':rows,'defined_bits':0,'defined_bits_compared':0,'full_case_completed':False,'current_reference':ref(gold),'execution':execution,'actual_output_sha256':sha(actual)if actual.exists()else None}
        save(work/'result.json',result)
        if actual.exists():
            with actual.open('rb')as a,gzip.open(work/'actual.txt.gz','wb')as b:
                while chunk:=a.read(1<<20):b.write(chunk)
            actual.unlink()
        raw.unlink();return result
    if execution.get('timed_out')is not False or execution.get('exit_code')!=0:
        raise RuntimeError('unexplained trusted simulator termination: '+str(execution.get('exit_code')))
    if COMPARISON_POOL is not None:
        return COMPARISON_POOL.submit(finish_replay,case,work,execution).result()
    return finish_replay(case,work,execution)

def finish_replay(case,work,execution):
    work=Path(work);stimulus=H/case['stimulus']['file'];gold=H/case['expected']['file'];actual=work/'actual.txt';raw=work/'stimulus.txt'
    compared=compare(gold,actual,case['cycles'])
    result={'name':case['name'],**compared,'samples':compared['cycles'],'defined_bits':compared['defined_bits_compared'],'current_reference':ref(gold),'actual_output_sha256':sha(actual),'stimulus':ref(stimulus),'gold':ref(gold),'execution':execution}
    if case.get('stimulus_format')=='public-raw-events-v1':
        event_receipt=json.loads((work/'event-receipt.json').read_text())
        if not event_receipt['completed']or event_receipt['sample_count']!=case['cycles']or not event_receipt['native_model_reaped']:
            raise RuntimeError('event case incomplete or native model not reaped')
        result.update(stimulus_format=case['stimulus_format'],explicit_sample_times_fs=case['sample_times_fs'],event_execution_receipt=ref(work/'event-receipt.json'),functional_model_family='same accepted F view and official cells; separate original-public event driver')
    save(work/'result.json',result)
    with actual.open('rb')as a,gzip.open(work/'actual.txt.gz','wb')as b:
        while chunk:=a.read(1<<20):b.write(chunk)
    actual.unlink();raw.unlink()
    return result

def measure(manager,intake_path,intake,manifest,binding,work,*,power_fill='0',power_seed=0):
    ad=load(P/'direct_ad.py','submitted_graph_ad')
    trusted=ad.intake.trusted
    def managed(config):
        core=trusted(config)
        def launch(argv,cwd,log,limits):
            manager.run(argv,cwd,log,limits);return Path(log).read_text(errors='replace')
        core.launch=launch;return core
    ad.intake.trusted=managed
    ad_path=work/'ad-result.json'
    if ad.measure_direct(P/'ad-config.json',intake_path,work/'ad',ad_path):raise RuntimeError('same-graph native area/timing failed')
    area_delay=json.loads(ad_path.read_text())
    plan=json.loads((Q/'replay-power-plan.json').read_text())
    if plan['functional_manifest_sha256']!=sha(H/'cases.json'):
        from functional_extension import verify_legacy_manifest
        verify_legacy_manifest(manifest,plan['functional_manifest_sha256'])
    selected={c['name']:c for c in manifest['cases']};measurements=[]
    preparation=json.loads((Q/'power-preparation.json').read_text())
    if plan['preparation_manifest_sha256']!=sha(Q/'power-preparation.json')or preparation['functional_manifest_sha256']!=plan['functional_manifest_sha256']:
        raise RuntimeError('real-input power preparation changed')
    prepared={c['functional_case_id']:c for c in preparation['cases']}
    observer=load(Q/'observer.py','passive_power_observer')
    power_netlist,power_state,power_refs=power_view(intake,work/'power-view',fill=power_fill,seed=power_seed)
    for ordinal,power_case in enumerate(plan['cases']):
        case=selected[power_case['functional_case_id']]
        if case['normalized_stimulus_sha256']!=power_case['normalized_stimulus_sha256']:raise RuntimeError('power stimulus differs from functional case')
        w=work/('power-'+str(ordinal));w.mkdir(exist_ok=False)
        ob=w/'observer.v';observer.write('tb/u',ob,1000)
        model,compilation=compile_model(manager,intake,w/'compile',ob,netlist=power_netlist,power_cells=power_refs['power_clone_cells'])
        prep=prepared[case['name']]
        if power_case['preparation']!=prep:raise RuntimeError('prepared workload differs from fixed replay plan')
        raw=w/'stimulus.txt';stimulus=checked(prep['stimulus']);target=checked(prep['expected'])
        decompress(stimulus,raw)
        if sha(raw)!=prep['raw_stimulus_sha256']:raise RuntimeError('prepared stimulus bytes changed')
        stimulus_rule=load(Q/'power_stimulus.py','real_public_input_stimulus_rule')
        praw=w/'power-stimulus.txt';pstim=stimulus_rule.derive(raw,Q/'power-stimulus-storage.json',praw,fill=power_fill,seed=power_seed)
        if (pstim['rule']!=stimulus_rule.RULE or pstim['prepared_stimulus_sha256']!=prep['raw_stimulus_sha256']
                or pstim['power_stimulus_sha256']!=sha(praw)or pstim['external_storage_override']is not True
                or pstim['fill']!=power_fill or pstim['scoring_rule_view']is not (power_fill=='0')):
            raise RuntimeError('power stimulus must use the fixed declared-storage estimate')
        save(w/'power-stimulus.json',pstim);case_state=dict(power_state,external_storage_estimated_bits=pstim['estimated_bits'])
        actual=w/'actual.txt';wave=w/'own.vcd'
        start,end=power_case['window_ns']
        argv=['/opt/ppa-cad/bin/vvp','-n',str(model),'+input='+str(praw),'+output='+str(actual),'+CHIP_OWN_VCD='+str(wave),'+CHIP_OWN_START_FS='+str(start*1000000),'+CHIP_OWN_END_FS='+str(end*1000000)]
        execution=run_checked(manager,argv,w,300,'own-wave')
        compared=compare(target,actual,prep['samples'])
        parent_compared=compare(H/case['expected']['file'],actual,case['cycles'],offset=prep['prefix_samples'])
        if (not compared['passed']or not parent_compared['passed']or compared['defined_bits_compared']!=prep['defined_bits']
                or parent_compared['defined_bits_compared']!=case['defined_bits']):
            raise PowerUnavailable('complete real-input warmup or parent-case oracle comparison failed')
        source_compared={'passed':compared['passed'],'samples':compared['cycles'],
            'defined_bits_compared':compared['defined_bits_compared'],
            'method':'complete prepared oracle-gate target including every defined prefix bit; original parent suffix checked independently'}
        evidence={'format':'chip-power-test-manifest-v1','case_ids':[case['name']],'netlist_sha256':intake['physical_netlist_sha256'],'vcd_sha256':sha(wave),'scope':'tb/u','window_ns':[start,end],'testcase_manifest_sha256':sha(H/'cases.json'),'preparation':prep,'parent_full_cycle_comparison':parent_compared,'stimulus_sha256':pstim['power_stimulus_sha256'],'functional_stimulus_sha256':case['raw_stimulus_sha256'],'power_stimulus':ref(w/'power-stimulus.json'),'simulation_model_sha256':sha('/opt/chip/netlist/cells.v'),'replay_driver_sha256':sha(HERE/'driver.v'),'submitted_functional_binding':binding,'own_wave_compilation':ref(compilation),'actual_output_sha256':sha(actual),'full_cycle_comparison':compared,'simulation_execution':execution,'functional_view':intake['artifacts']['functional.v'],'power_view':power_netlist,'power_initial_state':case_state,'power_simulation_model_sha256':sha(model),**power_refs}
        save(w/'manifest.json',evidence)
        result=w/'power-result.json'
        argv=[sys.executable,'-I','-B',str(Q/'power_core.py'),'--config',str(Q/'power-config.json'),'--manifest',str(w/'manifest.json'),'--netlist',str(checked(intake['artifacts']['physical.v'])),'--vcd',str(wave),'--scope','tb/u','--work',str(w/'native'),'--output',str(result),'--start-ns',str(start),'--end-ns',str(end)]
        actual_power=manager.run_process(list(map(str,argv)),w,1200,stem='power')
        if actual_power.get('timed_out')is not False or actual_power.get('cleanup_errors')!=[]or actual_power.get('owned_process_tree_reaped')is not True:
            raise RuntimeError('trusted native tool failed or cleanup is incomplete: power')
        measured=json.loads(result.read_text())if result.is_file()else None
        if actual_power.get('exit_code')==2 and type(measured)is dict and measured.get('status')=='unavailable':
            raise PowerUnavailable('native own-wave power is unavailable: '+str(measured.get('reason')))
        if actual_power.get('exit_code')!=0 or type(measured)is not dict:raise RuntimeError('trusted native tool failed: power')
        if measured.get('status')!='ok'or not measured.get('activity_consumption',{}).get('qualified'):raise PowerUnavailable('native measured activity/power is unavailable')
        measurements.append({'result':ref(result),'manifest':ref(w/'manifest.json'),'source_qualification':source_compared,'current_gate_validation':{'passed':True,'samples':compared['cycles'],'defined_bits':compared['defined_bits_compared'],'target_sha256':prep['oracle_gold_sha256'],'actual_output_sha256':sha(actual),'full_case_completed':True,'cycle_exact':True},'current_gate_target_sha256':prep['oracle_gold_sha256'],'parent_validation':parent_compared,'preparation':prep,'actual_output_sha256':sha(actual),'power_w':measured['power']['total_w'],'duration_s':(end-start)*1e-9,'case':case['name'],'power_initial_state':case_state,'power_simulation_model_sha256':sha(model)})
        actual.unlink();raw.unlink();praw.unlink()
    duration=sum(x['duration_s']for x in measurements)
    power=sum(x['power_w']*x['duration_s']for x in measurements)/duration
    metrics={'format':'submitted-same-graph-ppa-v1','status':'measured','area':area_delay['area'],'delay':area_delay['delay'],'power_w':power,'area_unit':'um^2','delay_unit':'ns','power_unit':'W','intake':ref(intake_path),'hardware_graph_sha256':intake['hardware_graph_sha256'],'initial_state_sha256':intake['initial_state_sha256'],'functional_netlist_sha256':intake['functional_netlist_sha256'],'physical_netlist_sha256':intake['physical_netlist_sha256'],'mapping_executed':False,'functional_binding':binding,'area_delay':ref(ad_path),'ad_context_id':area_delay['context_id'],'power_config_sha256':sha(Q/'power-config.json'),'power_context_id':power_context(),'power_plan_sha256':sha(Q/'replay-power-plan.json'),'power_cases':measurements,'duration_s':duration,'power_initial_state_netlist':power_state,'power_estimation':{'fill':power_fill,'seed':power_seed if power_fill=='random'else None,'scoring_rule_view':power_fill=='0'},'power_init_rule':ref(Q/'power_init.py'),'power_stimulus_rule':ref(Q/'power_stimulus.py'),'limitations':['Fixed-library pre-layout estimate; zero wire parasitics. Vendor PHY is outside the submitted DUT; every storage array is inside it.']}
    for k in ['area','delay','power_w']:
        if not isinstance(metrics[k],(int,float))or not math.isfinite(metrics[k])or metrics[k]<=0:raise RuntimeError('nonpositive/nonfinite measured metric: '+k)
    save(work/'ppa-result.json',metrics);return metrics

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--submission',default='/app/submission');ap.add_argument('--output',default='/logs/verifier');ap.add_argument('--workers',type=int,default=64);args=ap.parse_args()
    global LOG,COMPARISON_POOL
    LOG=Path(args.output).resolve();LOG.mkdir(parents=True,exist_ok=True)
    for f in ['reward.txt','reward.json']:(LOG/f).unlink(missing_ok=True)
    manager=load(Q/'bounded_runtime.py','owned_grade_runtime').RunManager()
    manifest=json.loads((H/'cases.json').read_text());cases=manifest['cases'];ids=[c['name']for c in cases]
    if len(ids)!=len(set(ids))or len(ids)!=manifest['expected_cases']or len(ids)<101:raise RuntimeError('fixed complete-case denominator is invalid')
    report={'status':'infrastructure_error','score':None,'reward':None,'cases':[]};code=3
    work=LOG/'work';work.mkdir(exist_ok=False)
    try:
        current_check=current_gold.validate(Q,H,HERE,LOG/'current-gold-check.json')
        snap=load(P/'safe_snapshot.py','safe_submitted_bytes')
        try:package=snap.snapshot_netlist(args.submission,work/'package',reader_uid=1000,limits={'max_bytes':1<<30})
        except snap.CandidateError as e:
            report.update(status='candidate_rejected',score=0.,reward=0.,candidate_reason=str(e),cases=[{'name':i,'passed':False}for i in ids]);code=0;return report,code
        save(work/'snapshot.json',package)
        intake_engine=load(P/'netlist_intake.py','submitted_netlist_intake')
        trusted=intake_engine.trusted
        def managed(config):
            core=trusted(config)
            def launch(argv,cwd,log,limits):
                try:manager.run(argv,cwd,log,limits)
                except RuntimeError:
                    if diagnosed_frontend_rejection(log):raise core.MeasurementError('tool failed (1), diagnosed native frontend rejection; see '+Path(log).name)
                    raise
                return Path(log).read_text(errors='replace')
            core.launch=launch;return core
        intake_engine.trusted=managed
        intake_path=work/'intake.json'
        intake_code=intake_engine.intake(P/'ad-config.json',[f['path']for f in package['files']],work/'intake',intake_path,package['source_root'])
        intake=json.loads(intake_path.read_text())
        if intake_code==2 and intake['status']=='candidate_rejected':
            report.update(status='candidate_rejected',score=0.,reward=0.,candidate_reason=intake['error'],cases=[{'name':i,'passed':False}for i in ids]);code=0;return report,code
        if intake_code or intake['status']!='accepted':raise RuntimeError('trusted direct-netlist intake failed: '+str(intake.get('error')))
        model,compile_receipt=compile_model(manager,intake,work/'compile')
        binding_module=load(Q/'functional_binding.py','actual_functional_binding')
        binding=binding_module.bind(intake_path,compile_receipt,work/'hardware-simulation-binding.json')
        (work/'cases').mkdir()
        results={}
        workers=min(64,args.workers)
        # At most `workers` complete cases are active: each thread owns either
        # its native model run or its pure comparison/compression process.
        # Spawn avoids forking a multi-threaded manager or simulator state.
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn'))as comparison_pool:
            COMPARISON_POOL=comparison_pool
            try:
                with ThreadPoolExecutor(max_workers=workers)as pool:
                    futures={pool.submit(replay_one,manager,model,c,work/'cases'/c['name']):c['name']for c in sorted(cases,key=lambda x:-x['cycles'])}
                    try:
                        for f in as_completed(futures):results[futures[f]]=f.result()
                    except BaseException:
                        manager.cancel_owned(wait=False);raise
            finally:COMPARISON_POOL=None
        passed=sum(results[i]['passed']for i in ids);fraction=passed/len(ids)
        report.update(status='completed',score=fraction,functional_score=fraction,passed=passed,total=len(ids),cases=[results[i]for i in ids],intake=ref(intake_path),functional_binding=binding,**binding['ppa_fields'])
        report['ppa_functional_workload_evidence_sha256']=sha(Q/'functional-workload-evidence.json')
        if all(not row.get('resource_excess')for row in report['cases']):
            report=current_gold.validate_report_targets(report,current_check)
        else:
            # Current targets were checked before candidate execution. Verify
            # complete comparisons normally and retain honest partial counts
            # for resource failures; these cases cannot enter P measurement.
            facts={row['case_id']:row for row in current_check['cases']}
            for row in report['cases']:
                fact=facts[row['name']]
                if row['current_reference']['sha256']!=fact['gold']['sha256']:raise RuntimeError('resource verdict selected another current gate target')
                if row.get('resource_excess'):
                    if row['passed']is not False or row['execution']['timed_out']is not True or row['samples']>fact['samples']:raise RuntimeError('invalid candidate replay resource verdict')
                elif row['samples']!=fact['samples']or row['defined_bits']!=fact['defined_bits']:raise RuntimeError('incomplete current-gate functional comparison')
            report['current_gold_origin']='verified_oracle_netlist'
            report['incomplete_resource_case_ids']=[row['name']for row in report['cases']if row.get('resource_excess')]
        report['current_gold_production']=ref(LOG/'current-gold-check.json')
        save(LOG/'report.json',report)
        if passed==len(ids):
            try:
                measure(manager,intake_path,intake,manifest,binding,work)
                report['ppa_stage_result']=ref(work/'ppa-result.json')
            except Exception as e:
                # A measurement failure after a complete functional pass keeps F and emits no P/A/D
                # result; the PPA stage then fails, so no final reward is produced (never a fake score).
                (work/'ppa-result.json').unlink(missing_ok=True)
                report['ppa_unavailable']={'error_type':type(e).__name__,'error':str(e),
                    'candidate_attributable':isinstance(e,PowerUnavailable),'traceback':traceback.format_exc()[-4000:]}
        code=0;return report,code
    except BaseException as e:
        report.update(status='infrastructure_error',reward=None,error=type(e).__name__+': '+str(e),traceback=traceback.format_exc());code=3;return report,code
    finally:
        for sig in [signal.SIGINT,signal.SIGTERM]:signal.signal(sig,signal.SIG_IGN)
        cleanup=manager.cancel_owned(wait=True);report['cleanup']=cleanup
        if cleanup.get('supervisors_remaining'):
            report.update(status='infrastructure_error',reward=None,error='owned supervisors remain after cleanup');code=3
        save(LOG/'report.json',report)

if __name__=='__main__':
    result,code=main()
    if result['status']=='infrastructure_error':code=3
    print(json.dumps({'status':result['status'],'functional_score':result.get('score'),'reward':result.get('reward'),'error':result.get('error')}));raise SystemExit(code)
