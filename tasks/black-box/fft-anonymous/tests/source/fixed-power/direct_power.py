"""Private direct-submitted-netlist own-VCD power adapter.

No synthesis, mapping, netlist rendering, pin renaming, or activity algorithm
is implemented here. The pinned native core and its consumed-activity audit
execute unchanged after the pinned direct-STA header generator.
"""
import argparse
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from types import SimpleNamespace
import tempfile

CORE_SHA = 'f427d6df5f5288624469066c18111fad11ccb143cef6dbe9dc5c338f28983d54'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
BINDING_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
BOUNDED_RUNTIME_SHA = 'a8b2ffc134d04db97428f42933adb7795054e7ff0b61ab1a1823905ba20fd34f'


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n')


def checked(ref):
    path = Path(ref['path']).resolve(strict=True)
    if sha(path) != ref['sha256']:
        raise ValueError('trusted artifact changed: '+str(path))
    return path


def load(ref, name):
    path = checked(ref)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def document(ref):
    return json.loads(checked(ref).read_text())


def install_run_manager(manager, support, common):
    """Install a single caller-owned qualified manager on this fresh common module."""
    runtime = support['bounded_runtime']
    if runtime['sha256'] != BOUNDED_RUNTIME_SHA:
        raise ValueError('native P requires qualified bounded runtime r5')
    runtime_path = checked(runtime)
    if type(manager).__name__ != 'RunManager':
        raise ValueError('caller must supply one qualified RunManager per grade')
    for name in ('run', 'run_process', 'cancel_owned'):
        method = getattr(manager, name, None)
        function = getattr(method, '__func__', None)
        if (getattr(method, '__self__', None) is not manager
                or function is not getattr(type(manager), name, None)
                or Path(function.__code__.co_filename).resolve() != runtime_path):
            raise ValueError('runtime method is not from the pinned shared manager')
    common.run = manager.run
    return runtime



def isolate_output_roles(execution,binding,power_binding,accepted,cfg,case,input_proof):
    """Reject output/wave artifacts aliased to any trusted source/model role."""
    outputs=[checked(execution['output']),checked(execution['vcd'])]
    sources=[binding['compiled_model'],binding['compiler_receipt'],power_binding['compiled_model'],
             power_binding['compiler_receipt'],cfg['simulation_model'],case['original_testbench'],
             case['observer_source'],case['original_stimulus'],execution['stimulus'],
             input_proof['reference_gold'],input_proof['comparator']]
    sources.extend(accepted['artifacts'][name]for name in ('hardware.json','physical.v','functional.v','initial-state.json'))
    source_paths=[checked(item)for item in sources]
    def identity(path):
        stat=path.stat();return (stat.st_dev,stat.st_ino)
    if outputs[0]==outputs[1] or identity(outputs[0])==identity(outputs[1]):
        raise ValueError('observed output and waveform roles may not alias')
    source_ids={identity(path)for path in source_paths}
    if any(path in source_paths or identity(path)in source_ids for path in outputs):
        raise ValueError('observed output/waveform aliases original gold/input/TB/model/compilation/source')

def measure_case(config_path, intake_path, binding_path, case_record_path,
                 full_f_path, expected_case_ids, work, output, *, power_plan_path, preflight_only=False, run_manager=None):
    """Analyze one actual complete case after trusted full-F all-pass.

    expected_case_ids comes from the private unchanged functional registry,
    never from the candidate or its recorded results. case_record format is
    chip-direct-netlist-native-tb-power-case-v1; it references the actual native execution
    and unchanged original-comparator alignment, plus the fixed integer window.
    """
    if type(preflight_only) is not bool:
        raise ValueError('preflight_only must be Boolean')
    config_path = Path(config_path).resolve(strict=True)
    cfg = json.loads(config_path.read_text())
    support = cfg['direct_netlist_runtime']
    if support['power_core']['sha256'] != CORE_SHA:
        raise ValueError('direct P requires the qualified native consumed-activity core')
    if support['functional_binding']['sha256'] != BINDING_SHA:
        raise ValueError('direct P requires the path-identity binding validator r2')
    if cfg['sta_payload']['sha256'] != PAYLOAD_SHA:
        raise ValueError('direct P requires the actual qualified activity payload')
    if support.get('bounded_runtime', {}).get('sha256') != BOUNDED_RUNTIME_SHA:
        raise ValueError('qualified bounded runtime must be bound in the sealed context')
    for item in cfg.get('pinned_files', []):
        checked(item)
    if not any(Path(ref['path']).resolve() == Path(__file__).resolve() and ref['sha256'] == sha(__file__) for ref in cfg.get('pinned_files', [])):
        raise ValueError('direct power adapter missing from sealed dependency context')
    for item in support.values():
        checked(item)
        if not any(Path(ref['path']).resolve() == Path(item['path']).resolve()
                   and ref['sha256'] == item['sha256'] for ref in cfg['pinned_files']):
            raise ValueError('direct adapter dependency missing from sealed configuration')
    timing = load(support['direct_ad'], '_chip_direct_power_timing')
    core = load(support['power_core'], '_chip_direct_power_core')
    common = load(support['common'], '_chip_direct_power_process')
    validator = load(support['functional_binding'], '_chip_direct_power_binding')
    accepted = timing.verify_intake(intake_path)
    for filename, field in [('netlist_intake.py', 'intake_engine_sha256'), ('structural_verilog.py', 'grammar_sha256')]:
        sibling = Path(support['direct_ad']['path']).resolve().parent/filename
        if sha(sibling) != accepted[field] or not any(Path(ref['path']).resolve() == sibling and ref['sha256'] == accepted[field] for ref in cfg['pinned_files']):
            raise ValueError('direct timing/intake helper is not the actual accepted pinned source')
    binding_path = Path(binding_path).resolve(strict=True)
    binding = json.loads(binding_path.read_text())
    if binding.get('format') != 'chip-submitted-netlist-functional-binding-v1' or binding.get('mapping_executed') is not False:
        raise ValueError('direct P requires the actual submitted-netlist compilation binding')
    if checked(binding['intake_receipt']) != Path(intake_path).resolve():
        raise ValueError('functional compilation belongs to another accepted intake')
    for name, field in [('hardware.json', 'hardware_graph'), ('physical.v', 'physical_netlist'),
                        ('functional.v', 'functional_simulation'), ('initial-state.json', 'initial_state')]:
        if checked(binding[field]) != checked(accepted['artifacts'][name]):
            raise ValueError('functional/P graph or declared initialization changed')
    if binding['fixed_cell_model_sha256'] != cfg['simulation_model']['sha256'] or binding['library_sha256'] != cfg['liberty']['sha256']:
        raise ValueError('submitted compilation and power library/cell model differ')
    compilation = document(binding['compiler_receipt'])
    for ordinal, step in enumerate(compilation.get('steps', [compilation])):
        validator.check_step(step, ordinal)
    checked(binding['compiled_model'])
    f = json.loads(Path(full_f_path).read_text())
    if f.get('format') != 'chip-direct-netlist-full-functional-v1' or f.get('binding_sha256') != sha(binding_path):
        raise ValueError('complete F does not belong to this actual compiled submission')
    if (not expected_case_ids or len(expected_case_ids) != len(set(expected_case_ids))
            or set(f.get('case_results', {})) != set(expected_case_ids)
            or any(row.get('passed') is not True for row in f['case_results'].values())):
        raise ValueError('native P is unavailable unless every original functional case passed')
    plan = json.loads(Path(power_plan_path).read_text())
    scoring = load(support['scorer'], '_chip_direct_power_fixed_scorer')
    if support['scorer']['sha256'] not in {'1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529', '97af5589b5eb6dc994219ef02a73158e2cead4d9c3a2a2f716d9fc2246e04f0d'}:
        raise ValueError('direct P requires unchanged product-v5 scorer')
    planned_cases, plan_sha = scoring.validate_power_plan(plan)
    if plan['library_sha256'] != cfg['liberty']['sha256'] or plan['constraints_sha256'] != scoring.canonical_sha256(cfg['constraints']):
        raise ValueError('fixed power plan library/constraints differ from this analysis')
    case = json.loads(Path(case_record_path).read_text())
    if case.get('format') != 'chip-direct-netlist-native-tb-power-case-v1' or case['functional_case_id'] not in expected_case_ids:
        raise ValueError('fixed P case does not identify an original functional case')
    if not any(ref['sha256'] == case['replay_driver_sha256'] for ref in cfg['pinned_files']):
        raise ValueError('actual cycle driver source absent from sealed context')
    planned = planned_cases[case['power_case_id']]
    if planned['functional_case_id'] != case['functional_case_id'] or planned['window'] != case['window_exact']:
        raise ValueError('actual analysis does not use the independent fixed plan case/window')
    original_stimulus = checked(case['original_stimulus'])
    if sha(original_stimulus) != planned['stimulus_sha256'] or case['testcase_manifest_sha256'] != sha(power_plan_path):
        raise ValueError('actual case does not bind the unchanged fixed plan stimulus')
    execution = document(case['execution'])
    if (execution.get('format') != 'chip-native-testbench-execution-v1'
            or type(execution.get('exit_code')) is not int or execution['exit_code'] != 0
            or execution.get('timed_out') is not False or execution.get('cleanup_errors') != []
            or execution.get('inputs_unchanged') is not True):
        raise ValueError('actual original-native-testbench complete execution required')
    if 'functional_capture' not in case or 'power_initialization' not in case:
        raise ValueError('native P requires the explicit power-only initialization capture')
    source_case = document(case['functional_capture'])
    for key in ('functional_case_id','power_case_id','scope','window_exact','original_stimulus',
                'original_testbench','observer_source','input_provenance'):
        if source_case.get(key) != case.get(key):
            raise ValueError('power-only capture changed original case ' + key)
    source_execution = document(source_case['execution'])
    source_binding = document(source_case['power_binding'])
    power_binding = document(case['power_binding'])
    for field in ['submitted_netlist_sha256','intake_receipt','hardware_graph','functional_simulation',
                  'physical_netlist','initial_state','library_sha256','fixed_cell_model_sha256']:
        if power_binding[field] != binding[field]:
            raise ValueError('observer compilation changed submitted graph/INIT/library/model')
    if power_binding.get('format') != binding['format'] or power_binding.get('mapping_executed') is not False:
        raise ValueError('observer compilation needs its own actual no-remap binding')
    for label, bound in [('functional', binding), ('observer', source_binding)]:
        with tempfile.TemporaryDirectory(prefix='chip-native-observer-binding-') as temporary:
            rebound = Path(temporary)/'binding.json'
            validator.bind(intake_path, checked(bound['compiler_receipt']), rebound)
            if json.loads(rebound.read_text()) != bound:
                raise ValueError(label+' actual compile binding does not reproduce from its inputs')
    projection = load(support['observer_projection'], '_chip_native_observer_projection')
    if support['observer_projection']['sha256'] != '887f2514bbc94dc9d41a73b9327cf3cca5a6923a40ce70fb4c687a51319d36cd':
        raise ValueError('qualified exact observer-only compile projection required')
    compile_projection = projection.verify_compile_projection(
        binding['compiler_receipt'], source_binding['compiler_receipt'], case['observer_source'],
        support['observer_renderer'], case['scope'], case['original_testbench'], support['functional_binding'])
    if any(compile_projection.get(field) != 1000 for field in (
            'actual_global_precision_fs', 'functional_global_precision_fs', 'power_global_precision_fs')):
        raise ValueError('first native P3 release only qualifies precision-preserving 1ps originals')
    if checked(execution['compiled_model']) != checked(power_binding['compiled_model']):
        raise ValueError('waveform was not made by the actual observer-compiled model')
    if checked(execution['compile_receipt']) != checked(power_binding['compiler_receipt']):
        raise ValueError('waveform refers to another actual observer compilation')
    if support['native_case_validator']['sha256'] not in {
            '78b168d1025a8a0c7ab9397b391153ed1b95870f5055b898ab6c26471af34fb5',
            '81d4e1af4cf6e1538636e7b83524f017846c790fec9fb2a5cc1772972c0825db',
            'bfa5ecbbe62f6a4a7bb0c2089a66660af5d3b61609d4b89dc6b70ea9b4477986',
            '785582377ad7fb9613ba8882d12b440191914d8b0b3ab0db5189a49773530148',
            '33cb717aa8669eec1078b30f0e2dcf5f9a10ae0d919d02ce5370378341d08cd8',
            '291fad669dc320488c0dfb158b24b50208884801ff12168e041b34e518cefb3e'}:
        raise ValueError('native original-case source profile is not independently admitted')
    input_checker = load(support['native_case_validator'], '_chip_native_original_case_checker')
    input_proof = input_checker.verify_native_case(source_case['execution'], source_case['input_provenance'])
    if (input_proof.get('qualified') is not True
            or input_proof.get('original_function_executed_unmodified') is not True
            or input_proof.get('full_case_completed') is not True
            or input_proof.get('cycle_exact') is not True
            or input_proof.get('case_result', {}).get('passed') is not True
            or checked(input_proof['observed']) != checked(source_execution['output'])
            or input_proof['functional_case_id'] != case['functional_case_id']):
        raise ValueError('complete native P case must pass its original unchanged comparator')
    if checked(input_proof['original_stimulus']) != original_stimulus:
        raise ValueError('native complete input proof belongs to another original planned stimulus')
    if input_proof['original_testbench'] != case['original_testbench']:
        raise ValueError('original-case checker and compile projection use different native TBs')
    initializer = load(support['native_power_initialization'], '_chip_native_power_initialization')
    power_initialization = initializer.verify(case, source_case, binding, cfg, input_proof)
    compile_projection = {
        'format': 'chip-native-three-compile-projection-v1', 'qualified': True,
        'compilation_relation': initializer.RELATION,
        'functional_compilation': binding['compiler_receipt'],
        'observer_functional_projection': compile_projection,
        'power_compilation': power_binding['compiler_receipt'],
        'power_initialization': power_initialization,
        'actual_global_precision_fs': 1000, 'functional_global_precision_fs': 1000,
        'power_global_precision_fs': 1000,
        'scope_of_proof': 'Unchanged F capture plus exact power-only INIT and storage-response transformation; complete P outputs compared separately.'}
    isolate_output_roles(execution,binding,power_binding,accepted,cfg,case,input_proof)
    alignment = document(source_case['alignment'])
    if (alignment.get('functional_case_id') != case['functional_case_id']
            or alignment.get('case_result') != input_proof['case_result']
            or checked(alignment['observed']) != checked(source_execution['output'])
            or alignment.get('original_function_executed_unmodified') is not True
            or alignment.get('samples') != input_proof['original_complete_sample_count']):
        raise ValueError('native own-wave alignment does not match exact original fullcase proof')
    for name in ('original_complete_input_rows', 'original_complete_sample_count',
                 'oracle_defined_bits', 'defined_bits_compared'):
        if type(input_proof.get(name)) is not int or input_proof[name] < 1:
            raise ValueError('original native complete case counts must be positive integers')
    if input_proof['oracle_defined_bits'] != input_proof['defined_bits_compared']:
        raise ValueError('all original defined bits must be compared')
    for name in ('reference_gold', 'comparator'):
        checked(input_proof[name])
    for name in ('canonical_stimulus_sha256', 'canonical_stimulus_policy_sha256'):
        if not isinstance(input_proof.get(name), str) or not re.fullmatch('[0-9a-f]{64}', input_proof[name]):
            raise ValueError('original full-input canonical identity is required')
    vcd = checked(execution['vcd'])
    scope = case['scope']
    if scope != execution['vcd']['scope'] or not scope or '.' in scope:
        raise ValueError('direct-cycle scope must be the exact slash-delimited producer scope')
    window = case['window_exact']
    start, end = window['start_tick'], window['end_tick']
    if type(start) is not int or type(end) is not int or start < 0 or end <= start:
        raise ValueError('fixed power window requires increasing exact integer ticks')
    unit = Decimal(str(window['time_unit_s']))
    if not unit.is_finite() or unit <= 0:
        raise ValueError('invalid exact tick unit')
    if type(execution.get('capture_start_fs')) is not int or not 0 <= execution['capture_start_fs'] < 2**64:
        raise ValueError('actual native uint64 capture start required')
    if execution.get('capture_end_fs') is not None and (type(execution['capture_end_fs']) is not int or not execution['capture_start_fs'] < execution['capture_end_fs'] < 2**64):
        raise ValueError('actual native uint64 capture end required')
    if type(input_proof['actual_end_time_fs']) is not int or input_proof['actual_end_time_fs'] < 0:
        raise ValueError('original source-validated case end required')
    if end*unit > Decimal(input_proof['actual_end_time_fs'])*Decimal('1e-15'):
        raise ValueError('power window exceeds complete actual case duration')
    if execution.get('capture_end_fs') is not None and end*unit > Decimal(execution['capture_end_fs'])*Decimal('1e-15'):
        raise ValueError('passive observer stopped before fixed window end')
    if start*unit < Decimal(execution['capture_start_fs'])*Decimal('1e-15'):
        raise ValueError('own waveform began after the fixed measurement window')
    if preflight_only:
        return {'format':'chip-native-tb-case-admission-v1','qualified':True,
                'numeric_power_executed':False,'hardware_graph_sha256':accepted['hardware_graph_sha256'],
                'initial_state_sha256':accepted['initial_state_sha256'],
                'functional_binding_sha256':sha(binding_path),
                'power_compilation_binding_sha256':case['power_binding']['sha256'],
                'functional_model_sha256':binding['compiled_model']['sha256'],
                'waveform_compiled_model_sha256':power_binding['compiled_model']['sha256'],
                'observer_compile_projection':compile_projection,'native_input_binding':input_proof,
                'actual_producer_format':execution['format'],'fixed_window':window,
                'actual_vcd':execution['vcd'],'actual_case_record_sha256':sha(case_record_path),
                'fixed_power_plan_sha256':sha(power_plan_path),'checker_sha256':sha(__file__)}
    install_run_manager(run_manager, support, common)
    work = Path(work).resolve()
    if work.exists():
        raise ValueError('fresh independent native analysis directory required')
    work.mkdir(parents=True)
    header = timing.generate_sta_header(config_path, accepted['artifacts']['hardware.json']['path'],
                                       accepted['artifacts']['physical.v']['path'], work/'header')
    core.sta_header = lambda config, netlist: Path(header['header_tcl']['path']).read_text()
    def launch(sta, script, root, stem, timeout):
        path = root/(stem+'.tcl');path.write_text(script)
        limits = dict(cfg['limits']);limits['timeout_sec'] = min(timeout, limits['timeout_sec'])
        common.run([sta, '-no_init', '-exit', str(path)], root, root/(stem+'.log'), limits)
        text = (root/(stem+'.log')).read_text(errors='replace')
        if re.search(r'(?m)^\s*(?:Error(?:\s+\d+|:)|POWER_ERROR:)', text):
            raise core.Unavailable('OpenSTA error; see original '+stem+'.log')
        return text
    core.run = launch
    start_ns, end_ns = (float(Decimal(value)*unit*Decimal('1e9')) for value in (start, end))
    manifest = {'format': 'chip-power-test-manifest-v1', 'case_ids': [case['power_case_id']],
                'netlist_sha256': accepted['physical_netlist_sha256'], 'vcd_sha256': sha(vcd),
                'scope': scope, 'window_ns': [start_ns, end_ns], 'window_exact': window,
                'testcase_manifest_sha256': case['testcase_manifest_sha256'],
                'stimulus_sha256': planned['stimulus_sha256'],
                'actual_transport_stimulus_sha256': execution['stimulus']['sha256'],
                'simulation_model_sha256': cfg['simulation_model']['sha256'],
                'replay_driver_sha256': case['replay_driver_sha256'],
                'mapping_executed': False, 'functional_binding_sha256': sha(binding_path),
                'compiled_simulation_model_sha256': power_binding['compiled_model']['sha256'],
                'functional_compiled_model_sha256': binding['compiled_model']['sha256'],
                'observer_compile_projection': compile_projection,
                'initial_state_sha256': accepted['initial_state_sha256']}
    dump(work/'manifest.json', manifest)
    result = core.measure(SimpleNamespace(config=str(config_path), manifest=str(work/'manifest.json'),
            netlist=accepted['artifacts']['physical.v']['path'], vcd=str(vcd), scope=scope,
            start_ns=start_ns, end_ns=end_ns, work=str(work/'native'), output=str(output)))
    result.update(method='native-direct-submitted-netlist-own-vcd-consumed-activity-v1',
            mapping_executed=False, intake_result_sha256=sha(intake_path),
            fixed_power_plan_sha256=sha(power_plan_path), power_case_id=case['power_case_id'],
            functional_case_id=case['functional_case_id'],
            hardware_graph_sha256=accepted['hardware_graph_sha256'],
            initial_state_sha256=accepted['initial_state_sha256'],
            functional_binding_sha256=sha(binding_path), full_functional_result_sha256=sha(full_f_path),
            actual_case_record_sha256=sha(case_record_path),
            fixed_cell_model_sha256=cfg['simulation_model']['sha256'],
            functional_model_sha256=binding['compiled_model']['sha256'],
            waveform_compiled_model_sha256=power_binding['compiled_model']['sha256'],
            power_compilation_binding_sha256=case['power_binding']['sha256'],
            observer_compile_projection=compile_projection, native_input_binding=input_proof,
            actual_producer_format=execution['format'],
            direct_power_adapter_sha256=sha(__file__), core_sha256=CORE_SHA,
            bounded_runtime_sha256=BOUNDED_RUNTIME_SHA,
            executed_header_sha256=header['header_tcl']['sha256'])
    result['measurement_id'] = hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    dump(output, result)
    return result


def verify_case(config_path,intake_path,binding_path,case_record_path,full_f_path,
                expected_case_ids,*,power_plan_path):
    """Read-only source/graph/native protocol admission; never executes native P."""
    return measure_case(config_path,intake_path,binding_path,case_record_path,
        full_f_path,expected_case_ids,None,None,power_plan_path=power_plan_path,
        preflight_only=True)
