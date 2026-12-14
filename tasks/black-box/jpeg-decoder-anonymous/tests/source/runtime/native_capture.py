"""Private original-TB own-wave producer; all verdicts use the admitted reader.

No numerical power, synthesis or mapping is implemented here. The supplied
manager is also used by the functional grader and the shared PPA stage.
"""
from pathlib import Path
import concurrent.futures
import copy
from decimal import Decimal
import hashlib
import importlib.util
import json
import os


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return {'path': str(Path(path).resolve(strict=True)), 'sha256': sha(path)}


def document(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    with Path(path).open('x') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n')


def load(item, name):
    assert sha(item['path']) == item['sha256'], ('changed source', item['path'])
    spec = importlib.util.spec_from_file_location(name, item['path'])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def capture(config_path, intake_path, binding_path, full_f_path, source_plan_path,
            output_dir, run_manager):
    cfg = document(config_path)
    support = cfg['direct_netlist_runtime']
    contract = cfg['native_capture_inputs']
    full = document(full_f_path)
    binding = document(binding_path)
    registry = document(contract['functional_registry']['path'])
    plan = document(source_plan_path)
    expected = registry['expected_case_ids']
    assert set(full['case_results']) == set(expected)
    assert all(row['passed'] is True for row in full['case_results'].values())
    assert full['binding_sha256'] == sha(binding_path)
    assert full['ppa_functional_workload_evidence_sha256'] == contract['functional_registry']['sha256']
    assert sha(intake_path) == binding['intake_receipt']['sha256']
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=False)
    build = root/'build'
    build.mkdir()
    os.chown(build, 1000, 1000)
    original = document(binding['compiler_receipt']['path'])
    assert len(original['inputs']) == 3
    view_helper=load(support['power_view'], 'native_power_view')
    stimulus_helper=load(support['power_stimulus'], 'native_power_stimulus')
    startup_helper=load(support['power_startup'], 'native_power_startup')
    power_tb_path=build/'power-tb.sv'
    startup=startup_helper.write(contract['original_testbench']['path'],power_tb_path)
    power_tb_ref=ref(power_tb_path)
    view_path=build/'power-functional.v'
    power_cells_path=build/'power-cells.v'
    initial_receipt_path=build/'power-initial-state.json'
    initial_state=view_helper.build(original['inputs'][0]['path'], original['inputs'][1]['path'], view_path, power_cells_path, initial_receipt_path)
    power_cells_ref=ref(power_cells_path)
    initial_receipt_ref=ref(initial_receipt_path)
    view_ref=ref(view_path)
    renderer = load(support['observer_renderer'], 'jpeg_native_observer_renderer')
    scope = 'jpeg_ext_tb/dut_inst'
    observer = renderer.write(scope, build/'observer.sv', precision_fs=1000)
    inputs = copy.deepcopy(original['inputs'])
    for item in inputs:
        assert sha(item['path']) == item['sha256_before'] == item['sha256_after']
    model = build/'model.vvp'
    inputs[0]={'path':view_ref['path'],'argv_path':view_ref['path'],'sha256_before':view_ref['sha256'],'sha256_after':view_ref['sha256']}
    inputs[2]={'path':power_tb_ref['path'],'argv_path':power_tb_ref['path'],'sha256_before':power_tb_ref['sha256'],'sha256_after':power_tb_ref['sha256']}
    argv = [view_ref['path'] if x==original['inputs'][0]['argv_path'] else x for x in original['argv']]
    argv = [power_tb_ref['path'] if x==original['inputs'][2]['argv_path'] else x for x in argv]
    position = argv.index('-o')
    argv[position+1] = str(model)
    argv[1:1] = ['-s', 'chip_own_wave_observer']
    argv.extend([observer['path'], power_cells_ref['path']])
    actual = run_manager.run_process(argv, Path(original['cwd']), 600,
        uid=original['compiler_uid'], stem='compile', log_dir=build)
    assert actual['exit_code'] == 0 and actual['timed_out'] is False and actual['cleanup_errors'] == []
    for item in inputs:
        assert sha(item['path']) == item['sha256_before'] == item['sha256_after']
    assert sha(observer['path']) == observer['sha256']
    assert sha(power_cells_ref['path']) == power_cells_ref['sha256']
    assert sha(initial_receipt_ref['path']) == initial_receipt_ref['sha256']
    compiled = dict(actual, format='chip-direct-netlist-functional-compile-v1', inputs_unchanged=True,
        inputs=inputs+[{'path': observer['path'], 'argv_path': observer['path'],
                        'sha256_before': observer['sha256'], 'sha256_after': observer['sha256']},
                       {'path':power_cells_ref['path'], 'argv_path':power_cells_ref['path'],
                        'sha256_before':power_cells_ref['sha256'], 'sha256_after':power_cells_ref['sha256']}],
        tools=original['tools'], runtime_dependencies=original['runtime_dependencies'],
        model=dict(ref(model), argv_path=str(model)), power_view=view_ref,
        power_cells=power_cells_ref, power_initial_state_receipt=initial_receipt_ref,
        power_initial_state=initial_state,power_view_helper=support['power_view'],power_init_rule=support['power_init'],
        power_startup=startup,power_startup_testbench=power_tb_ref,power_startup_helper=support['power_startup'])
    receipt = build/'compile-receipt.json'
    save(receipt, compiled)
    binder = load(support['functional_binding'], 'jpeg_native_capture_binding')
    view_helper.bind(ref(binding_path),ref(receipt),observer,support['observer_renderer'],scope,
                     contract['original_testbench'],support['functional_binding'],root/'power-binding.json')
    projection = load(support['observer_projection'], 'jpeg_native_capture_projection')
    save(root/'observer-projection.json', projection.verify_compile_projection(
        binding['compiler_receipt'], ref(receipt), observer, support['observer_renderer'], scope,
        contract['original_testbench'], support['functional_binding']))
    reader = load(support['native_case_validator'], 'jpeg_native_capture_reader')
    facts = {row['functional_case_id']: row for row in registry['cases']}
    (root/'cases').mkdir()

    def one(selected):
        name = selected['functional_case_id']
        fact = facts[name]
        fcase = full['case_results'][name]
        stimulus, gold = Path(fcase['input']['path']), Path(fcase['reference']['path'])
        assert sha(stimulus) == selected['stimulus_sha256'] == fact['raw_stimulus_sha256']
        assert sha(gold) == selected['oracle_gold_sha256'] == fact['oracle_gold_sha256']
        work = root/'cases'/hashlib.sha256(name.encode()).hexdigest()[:16]
        work.mkdir()
        os.chown(work, 1000, 1000)
        ticks = Decimal(str(selected['window']['start_tick']))*Decimal(str(selected['window']['time_unit_s']))*Decimal(10**15)
        assert ticks == ticks.to_integral_value()
        start = int(ticks)
        vcd = work/'own.vcd'
        before = {str(p): sha(p) for p in (model, receipt, stimulus, gold)}
        power_stimulus=work/'power.cycles'
        stimulus_view=stimulus_helper.write(stimulus,power_stimulus)
        argv = ['/opt/ppa-cad/bin/vvp', '-n', str(model), '+INPUT='+str(power_stimulus),
                '+CHIP_OWN_VCD='+str(vcd), '+CHIP_OWN_START_FS='+str(start)]
        actual = run_manager.run_process(argv, work, 2400, uid=1000, stem='native')
        assert actual['exit_code'] == 0 and actual['timed_out'] is False and actual['cleanup_errors'] == []
        assert all(sha(path) == digest for path, digest in before.items())
        execution = dict(actual, format='chip-native-testbench-execution-v1', inputs_unchanged=True,
            stimulus=ref(power_stimulus), source_stimulus=ref(stimulus), power_stimulus=stimulus_view,
            output=ref(work/'native.stdout'), vcd=dict(ref(vcd), scope=scope),
            compiled_model=ref(model), compile_receipt=ref(receipt), capture_start_fs=start,
            capture_end_fs=None, original_complete_input_rows=fact['samples']//2,
            original_complete_sample_count=fact['samples'], original_complete_sample_events=fact['samples'],
            actual_end_time_fs=fact['samples']//2*10000000,
            original_runner_receipt=ref(work/'native-execution.json'))
        execution_path = work/'complete-execution.json'
        save(execution_path, execution)
        provenance = dict(contract, functional_case_id=name, power_case_id=selected['id'],
            stimulus=ref(stimulus), gold=ref(gold), power_plan=ref(source_plan_path),
            functional_compile_receipt=binding['compiler_receipt'], power_compile_receipt=ref(receipt),
            power_compiled_model=ref(model), observer_source=observer,
            functional_binding=ref(binding_path), power_binding=ref(root/'power-binding.json'), runner_uid=1000,
            power_cells=power_cells_ref,power_initial_state_receipt=initial_receipt_ref,
            power_view_helper=support['power_view'],power_init_rule=support['power_init'],power_stimulus_helper=support['power_stimulus'],
            power_startup=support['power_startup'],power_startup_inventory=support['power_startup_inventory'],power_startup_policy=support['power_startup_policy'])
        proof = reader.verify_native_case(ref(execution_path), provenance)
        save(work/'complete-native-proof.json', proof)
        save(work/'alignment.json', {'functional_case_id': name, 'case_result': proof['case_result'],
            'observed': proof['observed'], 'power_view_matches_functional_graph': True,
            'samples': proof['original_complete_sample_count']})
        record = {'format': 'chip-direct-netlist-native-tb-power-case-v1',
            'power_case_id': selected['id'], 'functional_case_id': name, 'scope': scope,
            'window_exact': selected['window'], 'original_stimulus': ref(stimulus),
            'testcase_manifest_sha256': sha(source_plan_path), 'replay_driver_sha256': sha(__file__),
            'execution': ref(execution_path), 'alignment': ref(work/'alignment.json'),
            'power_binding': ref(root/'power-binding.json'), 'observer_source': observer,
            'original_testbench': contract['original_testbench'], 'input_provenance': provenance}
        save(work/'case-record.json', record)
        return {'id': selected['id'], 'case_record': ref(work/'case-record.json'), 'input_provenance': provenance}

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    try:
        cases = list(pool.map(one, plan['cases']))
    except BaseException:
        run_manager.cancel_owned(wait=False)
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)
    save(root/'capture-result.json', {'status': 'captured_and_all_qualified_gold_aligned',
        'cases': cases, 'power_binding': ref(root/'power-binding.json'), 'numeric_PPA_executed': False})
    return cases
