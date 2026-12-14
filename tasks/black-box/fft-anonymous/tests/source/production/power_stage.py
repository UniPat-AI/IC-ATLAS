"""Prepare complete native F/P captures for each fixed private power window."""
from pathlib import Path
import argparse,json,os,signal,sys,resource,shutil
from decimal import Decimal
sys.path[:0]=['/runtime','/p3','/reader','/observer','/case-support','/canonical']
import functional_binding,bounded_runtime,projection,native_case,official_native,native_power_init
from grade import sha,ref,save,check_execution


def run(functional_report, work, output, baseline=False, registered_functional_report=None):
    full_path=Path(functional_report).resolve(strict=True)
    full=json.loads(full_path.read_text());ids=[row['name']for row in full['cases']]
    if full['score']!=1 or not all(r['passed']is True for r in full['case_results'].values()):
        raise RuntimeError('PPA cannot run before all complete functional cases pass')
    work=Path(work).absolute();work.mkdir(mode=0o755)
    manager=bounded_runtime.RunManager()
    def cancel(sig,frame):
        manager.cancel_owned(wait=False)
        raise RuntimeError('owned native P stage cancelled '+str(sig))
    previous={s:signal.signal(s,cancel)for s in [signal.SIGTERM,signal.SIGINT]}
    try:
        resource.setrlimit(resource.RLIMIT_FSIZE,(8*1024**3,)*2)
        cfg=Path('/p3/power-config.json');plan=Path('/p3/power-plan.sealed.json')
        fixed=json.loads(plan.read_text())
        planned=fixed['cases']
        if not planned or len({r['id']for r in planned})!=len(planned):
            raise RuntimeError('complete unique fixed power cases required')
        compilation_path=Path(full['compilation']['path'])
        compilation=json.loads(compilation_path.read_text())
        binding_path=Path(full['functional_binding']['path']);intake_path=Path(full['intake']['path'])
        for item in [full['compilation'],full['functional_binding'],full['intake']]:
            if sha(item['path'])!=item['sha256']:raise RuntimeError('functional artifact changed before P')
        modeldir=Path(compilation['cwd']);pmodel=modeldir/'native-functional-observed.vvp'
        argv=list(compilation['argv']);argv[argv.index('-o')+1]=str(pmodel)
        obs=Path('/observer/wave_observer.v');argv += [str(obs),'-s','chip_own_wave_observer']
        inputs=[dict(r)for r in compilation['inputs']]+[{'path':str(obs),'argv_path':str(obs),'sha256_before':sha(obs)}]
        actual=manager.run_process(argv,modeldir,600,uid=compilation['compiler_uid'],stem='observer-compile',log_dir=work)
        check_execution(actual,'observer-only compile')
        for item in inputs:item['sha256_after']=sha(item['path'])
        actual.update(format='chip-direct-netlist-functional-compile-v1',inputs=inputs,
            inputs_unchanged=all(r['sha256_before']==r['sha256_after']for r in inputs),
            tools=compilation['tools'],runtime_dependencies=compilation['runtime_dependencies'],
            compiler_profile=compilation['compiler_profile'],model={**ref(pmodel),'argv_path':str(pmodel)})
        save(work/'power-compilation.json',actual)
        functional_binding.bind(intake_path,work/'power-compilation.json',work/'power-binding.json')
        projection.verify_compile_projection(ref(compilation_path),ref(work/'power-compilation.json'),ref(obs),
            ref('/observer/observer.py'),'tb/u',ref('/runtime/replay.sv'),ref('/runtime/functional_binding.py'))
        manifest=Path('/private/cases.json');cases={r['id']:r for r in json.loads(manifest.read_text())['cases']}
        parser=native_case.load(ref('/case-support/cycle_replay.py'),'_fixed_external_input_parser',native_case.PARSER_SHA)
        (work/'cases').mkdir(mode=0o755)
        prepared=[]
        for planned_case in planned:
            cid=planned_case['functional_case_id'];window=planned_case['window']
            if cid not in cases or planned_case['id']!=cid:
                raise RuntimeError('power window must identify one complete original case')
            if shutil.disk_usage(work).free<18*1024**3:
                raise RuntimeError('insufficient free disk for next bounded own-wave capture')
            print(json.dumps({'phase':'native-capture','case':cid,'window':window}),flush=True)
            case=cases[cid];source=Path('/private')/case['stimulus'];gold=Path('/private')/case['expected']
            _,rows=parser.parse_stimulus(source.read_text('ascii'))
            directory=work/'cases'/cid;directory.mkdir(mode=0o755)
            folder=directory/'functional';folder.mkdir(mode=0o755);os.chown(folder,1300,1300)
            material=folder/'input.rows';material.write_text('\n'.join(rows)+'\n');material.chmod(0o444)
            observed=folder/'observed.txt';wave=folder/'own.vcd'
            scale=Decimal(str(window['time_unit_s']))*10**15
            start=Decimal(window['start_tick'])*scale;end=Decimal(window['end_tick'])*scale
            if start!=start.to_integral_value()or end!=end.to_integral_value()or start%1000 or end%1000:
                raise RuntimeError('power window cannot be represented at original 1ps precision')
            start_fs,end_fs=int(start),int(end)
            before={str(p):sha(p)for p in [material,pmodel,obs,Path('/runtime/replay.sv')]}
            argv=['/opt/cad/bin/vvp',str(pmodel),'+STIM='+str(material),'+OUT='+str(observed),
                  '+CHIP_OWN_VCD='+str(wave),'+CHIP_OWN_START_FS='+str(start_fs),'+CHIP_OWN_END_FS='+str(end_fs)]
            for literal,cap in [(str(material),511),(str(observed),511),(str(wave),1023)]:
                if len(literal.encode('ascii'))>cap:raise RuntimeError('literal plusarg path exceeds original packed buffer')
            execution=manager.run_process(argv,folder,1800,uid=1300,stem='complete-native-case',log_dir=directory)
            check_execution(execution,'complete original native P case')
            execution.update(format='chip-native-testbench-execution-v1',
                inputs_unchanged=all(sha(p)==h for p,h in before.items()),stimulus=ref(material),output=ref(observed),
                vcd={**ref(wave),'scope':'tb/u'},compile_receipt=ref(work/'power-compilation.json'),compiled_model=ref(pmodel),
                capture_start_fs=start_fs,capture_end_fs=end_fs,actual_end_time_fs=len(rows)*10000000)
            save(directory/'execution.json',execution)
            provenance={'format':'fft-native-original-case-provenance-v1','functional_case_id':cid,
                'case_manifest':ref(manifest),'original_stimulus':ref(source),'oracle_gold':ref(gold),
                'original_testbench':ref('/runtime/replay.sv'),'stimulus_parser':ref('/case-support/cycle_replay.py'),
                'comparator':ref('/case-support/comparator.py'),'functional_compilation':ref(compilation_path),
                'runtime':ref('/opt/cad/bin/vvp'),'native_tb_profile':ref('/reader/profile.json'),
                'canonical_input_api':ref('/canonical/canonical_input.py'),'canonical_configuration':ref('/canonical/configuration.private.json'),
                'functional_registry':ref('/canonical/functional-workload-evidence.json')}
            proof=native_case.verify_native_case(ref(directory/'execution.json'),provenance)
            save(directory/'native-input-proof.json',proof)
            save(directory/'alignment.json',{'functional_case_id':cid,'case_result':proof['case_result'],
                'observed':ref(observed),'samples':proof['original_complete_sample_count'],'original_function_executed_unmodified':True})
            descriptor={'format':'chip-direct-netlist-native-tb-power-case-v1','power_case_id':cid,'functional_case_id':cid,
                'scope':'tb/u','window_exact':window,'original_stimulus':ref(source),'testcase_manifest_sha256':sha(plan),
                'replay_driver_sha256':sha('/runtime/replay.sv'),'execution':ref(directory/'execution.json'),
                'alignment':ref(directory/'alignment.json'),'power_binding':ref(work/'power-binding.json'),
                'observer_source':ref(obs),'original_testbench':ref('/runtime/replay.sv'),'input_provenance':provenance}
            save(directory/'functional-case.json',descriptor)
            descriptor=native_power_init.capture(directory/'functional-case.json',directory/'power-only',cfg,manager)
            save(directory/'case-power.json',descriptor)
            prepared.append({'id':cid,'case_record':ref(directory/'case-power.json'),'input_provenance':provenance})
        job={'policy':{'cost_metrics': ['power', 'area', 'delay'], 'cost_normalization': 'product', 'format': 'chip-ppa-policy-v4', 'functional_weight': 0.5, 'optimization_mapping': 'unbounded_reciprocal_cost', 'optimization_weight': 0.5},'format':'chip-native-tb-netlist-production-ppa-job-v1','composer':ref('/p3/native_scoring.py'),
            'baseline_helpers':ref('/p3/event_scoring.py'),'power_adapter':ref('/p3/direct_power.py'),
            'scorer':ref('/p3/current_scoring.py'),'binding_validator':ref('/runtime/functional_binding.py'),
            'power_core':ref('/p3/power_core.py'),'input_validator':ref('/reader/native_case.py'),'intake':ref(intake_path),
            'functional_binding':ref(binding_path),'full_functional_result':ref(full_path),
            'functional_workload_evidence':ref('/canonical/functional-workload-evidence.json'),
            'expected_functional_case_ids':ids,'ad_config':ref('/runtime/config.json'),'ad_engine':ref('/runtime/direct_ad.py'),
            'power_config':ref(cfg),'power_plan':ref(plan),'power_cases':prepared}
        if registered_functional_report is not None:
            # The unchanged composer verifies this attachment against every
            # original case and its source report; no HDL verdict is replaced.
            job['registered_functional_result']=ref(registered_functional_report)
        if baseline:job.update(plan_sealer=ref('/p3/direct_plan.py'),source_power_plan=ref('/p3/source-power-plan.json'))
        save(work/'job.json',job)
        wave_sizes=[]
        for item in prepared:
            record=json.loads(Path(item['case_record']['path']).read_text())
            execution=json.loads(Path(record['execution']['path']).read_text())
            wave_sizes.append(Path(execution['vcd']['path']).stat().st_size)
        largest=max(wave_sizes)
        if shutil.disk_usage(work).free<largest+2*1024**3:raise RuntimeError('insufficient disk for independent native activity copy')
        return official_native.run(work/'job.json',work/'measurement',output,baseline=baseline,run_manager=manager)
    finally:
        cleanup=manager.cancel_owned(wait=True);save(work/'preparation-cleanup.json',cleanup)
        for sig,handler in previous.items():signal.signal(sig,handler)
        if cleanup['supervisors_remaining']:raise RuntimeError('native stage supervisor remains')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--functional-report',required=True)
    parser.add_argument('--work',required=True);parser.add_argument('--output',required=True)
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--registered-functional-report');args=parser.parse_args()
    run(args.functional_report,args.work,args.output,args.baseline,args.registered_functional_report)
