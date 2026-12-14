"""Actual full registered native-TB F, reusing the completed source-epoch map."""
from pathlib import Path
import concurrent.futures, hashlib, importlib.util, json, os, shutil, signal, threading, time, traceback

ROOT = Path('/logs/verifier')
ROLE = Path('/opt/chip')

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n')

def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    started = time.monotonic()
    bounded = load(ROLE/'bounded_runtime.py', 'full_job_bounded_runtime')
    manager = bounded.RunManager()
    monitor_stop = threading.Event()
    disk_failure = threading.Event()
    observations = {'max_vvp_VmHWM_KiB':0, 'max_vvp_VmRSS_KiB':0,
                    'sampling_interval_seconds':1, 'cgroup_memory_peak_bytes':None}
    model_path = str(ROOT/'build/model.vvp')
    def monitor():
        while not monitor_stop.wait(1):
            usage = os.statvfs(ROOT)
            if usage.f_bavail*usage.f_frsize < 6*1024**3:
                disk_failure.set()
                manager.cancel_owned(wait=False)
            for entry in Path('/proc').iterdir():
                if not entry.name.isdigit():
                    continue
                try:
                    command = (entry/'cmdline').read_bytes()
                    if model_path.encode() not in command or b'/vvp' not in command:
                        continue
                    for line in (entry/'status').read_text().splitlines():
                        if line.startswith(('VmHWM:','VmRSS:')):
                            key='max_vvp_'+line.split(':',1)[0]+'_KiB'
                            observations[key]=max(observations[key],int(line.split()[1]))
                except (OSError,ValueError):
                    pass
            save(ROOT/'performance-observations.json', observations)
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    def interrupted(number, frame):
        manager.cancel_owned(wait=False)
        raise RuntimeError('owned complete F interrupted '+str(number))
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        config = ROLE/'netlist-config.json'
        runtime=json.loads((ROLE/'netlist-runtime.json').read_text())
        if runtime.get('performance_budget_established') is not True:
            raise RuntimeError('new-boundary mapped performance qualification pending')
        snapshot=load(ROLE/'netlist_engine/safe_snapshot.py','r4_safe_snapshot')
        try:
            copied=snapshot.snapshot_netlist(Path(os.environ.get('SUBMISSION','/app/submission')),
                  ROOT/'snapshot',reader_uid=1000,timeout_sec=120,limits={'max_bytes':None})
        except snapshot.CandidateError as error:
            save(ROOT/'report.json',{'status':'candidate_rejected','score':0,'reason':str(error),'PPA_executed':False})
            return
        save(ROOT/'snapshot-receipt.json',copied)
        intake=load(ROLE/'netlist_engine/netlist_intake.py','r4_fixedlib_intake')
        original_trusted=intake.trusted
        def trusted(cfg):
            core=original_trusted(cfg)
            core.launch=manager.run
            return core
        intake.trusted=trusted
        try:
            code=intake.intake(config,[Path(r['path'])for r in copied['files']],
                         ROOT/'intake',ROOT/'intake.json',source_root=Path(copied['source_root']))
            accepted=json.loads((ROOT/'intake.json').read_text())
            if code==2 and accepted['status']=='candidate_rejected':
                save(ROOT/'report.json',{'status':'candidate_rejected','score':0,'reason':accepted['error'],'PPA_executed':False})
                return
            if code or accepted['status']!='accepted':
                raise RuntimeError('trusted fixed-library intake infrastructure failure')
        finally:
            intake.trusted=original_trusted
        functional=load(ROLE/'native_functional.py','full_native_functional')
        model,compilation=functional.compile_model(ROOT/'intake.json',config,ROOT/'build',manager)
        current_replay=load(ROLE/'current_replay.py','current_gate_target_replay')
        binder=load(ROLE/'netlist_binding/functional_binding.py','r2_functional_binding')
        binding=binder.bind(ROOT/'intake.json',compilation,ROOT/'hardware-sim-binding.json')
        registry_path=ROLE/'functional_registry/functional-workload-evidence.json'
        registry=json.loads(registry_path.read_text())
        facts={row['functional_case_id']:row for row in registry['cases']}
        source=Path('/opt/grader/boundary')
        gold_engine=load(ROLE/'current_gold.py','current_actual_netlist_gold')
        current_gold,current_facts=gold_engine.load(source)
        # This identifies the independent oracle producer, never the candidate
        # graph: equivalent submissions may have any accepted structure.
        assert current_gold['hardware_graph_sha256'] == '6e5ad1d33ed894dbab15da1e0dfa15439fc5816496e1a52bb113c9bde180ce87'
        assert current_gold['functional_netlist_sha256'] == 'e961b61fd7ba038504c3686c62f9e71da7750eabc7b6705a4d99d48ad3aa2d58'
        assert current_gold['initial_state_sha256'] == '801dcada0461fb32423482497ee401eb1de782dd856d2dc6b961c01160f7f317'
        expected=registry['expected_case_ids']
        suite=current_gold['cases']
        assert [row['name']for row in suite]==expected and len(set(expected))==len(expected)==168
        for case in suite:
            fact=facts[case['name']]
            assert case['input']['sha256']==fact['raw_stimulus_sha256']
            assert case['gold']['sha256']==fact['oracle_gold_sha256'] and case['defined_bits']==fact['oracle_defined_bits']
            assert case['samples']==fact['samples']
        (ROOT/'cases').mkdir()
        results={}
        def one(case):
            work=ROOT/'cases'/hashlib.sha256(case['name'].encode()).hexdigest()[:16]
            result=current_replay.replay_case(case,source,model,compilation,work,manager,timeout=7200)
            fact=facts[case['name']]
            current=current_facts[case['name']]
            assert result['samples']==fact['samples'] and result['defined_bits']==current['defined_bits']
            result.update(configuration_id='default',canonical_stimulus_sha256=fact['canonical_stimulus_sha256'],
                          oracle_gold_sha256=fact['oracle_gold_sha256'],
                          current_netlist_gold_sha256=current['gold']['sha256'])
            save(work/'case-result.json',result)
            return result
        pool=concurrent.futures.ThreadPoolExecutor(max_workers=32)
        try:
            pending={pool.submit(one,c):c['name']for c in sorted(suite,key=lambda c:-c['cycles'])}
            for future in concurrent.futures.as_completed(pending):
                results[pending[future]]=future.result()
                save(ROOT/'progress.json',{'completed':len(results),'passed':sum(r['passed']for r in results.values()),'total':168})
        except BaseException:
            manager.cancel_owned(wait=False)
            pool.shutdown(wait=True,cancel_futures=True)
            raise
        else:
            pool.shutdown(wait=True)
        assert not disk_failure.is_set()
        accepted=json.loads((ROOT/'intake.json').read_text())
        ordered=[results[name]for name in expected]
        report={'format':'chip-direct-netlist-full-functional-v1','status':'graded',
                'total':168,'passed':sum(r['passed']for r in ordered),
                'score':sum(r['passed']for r in ordered)/168,
                'cases':ordered,'case_results':{r['name']:r for r in ordered},
                'binding_sha256':binding['binding_sha256'],
                'submitted_netlist_sha256':accepted['submitted_netlist_sha256'],
                'netlist_intake_path':str(ROOT/'intake.json'),'netlist_intake_sha256':sha(ROOT/'intake.json'),
                'hardware_graph_sha256':accepted['hardware_graph_sha256'],
                'ppa_functional_workload_evidence_sha256':sha(registry_path),
                'ppa_hardware_sim_binding_path':binding['binding_path'],
                'quantity_policy':'report_only','mapped_cell_count':accepted['cell_count'],
                'synthesis_optimization_or_mapping_executed':False,'PPA_executed':False,
                'workers':32,'wall_seconds':time.monotonic()-started,
                'current_gold_producer':{'path':str(source/'release-gold.json'),'sha256':sha(source/'release-gold.json')},
                'current_gold_origin':'verified_oracle_netlist_with_output_qualification',
                **binding['ppa_fields']}
        save(ROOT/'full-functional-result.json',report)
        save(ROOT/'report.json',report)
        if report['score']==1 and runtime.get('PPA_enabled') is not True:
            save(ROOT/'functional-only-qualification.json', {'status':'official_functional_comparison_completed_P_pending', 'score':report['score'], 'PPA_executed':False})
            return
        # The common PPA entry starts native_cost.py only after this F process
        # exits and its workers are reaped. That P process has its own single
        # qualified manager and a separate documented PPA deadline.

    except BaseException as error:
        save(ROOT/'report.json',{'status':'harness_error','score':None,'error':type(error).__name__+': '+str(error),'PPA_executed':False})
        save(ROOT/'infrastructure-error.json',{'error':type(error).__name__+': '+str(error),
             'traceback':traceback.format_exc(),'PPA_executed':False})
        raise
    finally:
        monitor_stop.set()
        thread.join(timeout=5)
        manager.cancel_owned(wait=True)
        memory=Path('/sys/fs/cgroup/memory.peak')
        if memory.is_file():
            observations['cgroup_memory_peak_bytes']=int(memory.read_text())
        save(ROOT/'performance-observations.json',observations)
        save(ROOT/'owned-lifecycle.json',{'same_shared_manager_for_all_native_calls':True,
             'manager_cancel_owned_called':True,'bounded_runtime_sha256':sha(ROLE/'bounded_runtime.py')})

if __name__=='__main__':
    main()
