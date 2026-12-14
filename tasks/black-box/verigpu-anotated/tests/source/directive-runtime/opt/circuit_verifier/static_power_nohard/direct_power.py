"""Private direct-submitted-netlist own-VCD power adapter.

No synthesis, mapping, netlist rendering, pin renaming, or activity algorithm
is implemented here. The pinned native core and its consumed-activity audit
execute unchanged after the pinned direct-STA header generator. The waveform comes
from the separately authenticated native P state-estimate compilation and actual
pin reset/write/warm-up; F/native cells and response values are not modified.
"""
import argparse
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from types import SimpleNamespace

BOUNDED_RUNTIME_SHA='bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'

CORE_SHA = 'f427d6df5f5288624469066c18111fad11ccb143cef6dbe9dc5c338f28983d54'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
BINDING_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'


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


COMPOSITION_SHA='f7f1a44b353469d4e2edfae5fa922eaac48d33b5e5018d9e32483828655adf68'
HEADROOM_SHA='001f5b7af6ff0ca59029b18e6779c02aee159cc8f008026b03a39f8263b94416'


def install_run_manager(manager, support, common):
    """Exact bounded source or isolated sequential headroom composition only."""
    runtime = support['bounded_runtime']
    if runtime['sha256'] != BOUNDED_RUNTIME_SHA:
        raise ValueError('native P requires qualified inherited event runtime r5')
    runtime_path = checked(runtime)
    if type(manager).__name__ != 'RunManager':
        raise ValueError('caller must supply one qualified RunManager per grade')
    mixed = 'runtime_composition' in support or 'headroom_runtime' in support
    expected = {name: runtime_path for name in ('run', 'run_process', 'cancel_owned')}
    if mixed:
        composition = support['runtime_composition']
        headroom = support['headroom_runtime']
        if composition['sha256'] != COMPOSITION_SHA or headroom['sha256'] != HEADROOM_SHA:
            raise ValueError('unsupported explicit headroom/event composition')
        composition_path = checked(composition)
        checked(headroom)
        refs = getattr(manager, '_composition_sources', None)
        if not isinstance(refs, dict):
            raise ValueError('missing factory runtime source binding')
        for key, ref in [('bounded_runtime',runtime), ('headroom_runtime',headroom)]:
            if refs.get(key) != ref:
                raise ValueError('factory differs from sealed runtime sources')
        expected['run'] = composition_path
    for name, path in expected.items():
        method = getattr(manager, name, None)
        function = getattr(method, '__func__', None)
        if (getattr(method, '__self__', None) is not manager
                or function is not getattr(type(manager), name, None)
                or Path(function.__code__.co_filename).resolve() != path):
            raise ValueError('runtime method is not from the pinned shared manager composition')
    common.run = manager.run
    return runtime



def generate_power_header(config_path,intake_path,work,*,timing):
    """Activity-only root/IO header; no derived periodic-latch claim or D.

    The accepted physical pair is checked again. This only extracts the
    already pinned native timing-generator Tcl prefix; it executes no tool.
    """
    cfg=json.loads(Path(config_path).read_text())
    if cfg.get('power_header_policy')!={'name':'explicit_root_io_activity_only_v1','ad_qualification':False}:
        raise ValueError('explicit power-only activity header policy required')
    accepted=timing.verify_intake(intake_path)
    core=timing.intake.trusted(cfg);core.validate(cfg)
    work=Path(work)
    if work.exists():raise ValueError('fresh independent power header directory required')
    work.mkdir(parents=True,mode=0o700)
    # Inference of clock periods for sequential data enables is an AD-only
    # operation. All explicit root/virtual/IO relationships remain bytevalues
    # from the sealed config; every actual sequential G/CK consumes own VCD.
    timing.sta_generator(core)(cfg,work,checked(accepted['artifacts']['hardware.json']))
    text=(work/'measure.tcl').read_text();old='read_verilog mapped.v'
    if text.count(old)!=1:raise ValueError('unrecognized fixed native physical-reader header')
    physical=checked(accepted['artifacts']['physical.v']);text=text.replace(old,'read_verilog '+core.tquote(str(physical)),1)
    marker='set f [open sta.tsv w]'
    if text.count(marker)!=1:raise ValueError('unrecognized native header/AD boundary')
    header=text.split(marker,1)[0];opening='if {[catch {\n'
    if not header.startswith(opening):raise ValueError('unrecognized native Tcl envelope')
    header=header[len(opening):]
    if any(token in header for token in ('check_setup','find_timing_paths','report_checks','set_false_path','set_max_delay')):
        raise ValueError('power-only header unexpectedly contains an AD query/cut')
    (work/'header.tcl').write_text(header)
    result=dict(format='chip-direct-netlist-power-only-header-v1',header_tcl=dict(path=str((work/'header.tcl').resolve()),sha256=sha(work/'header.tcl')),physical_json=accepted['artifacts']['hardware.json'],physical_verilog=accepted['artifacts']['physical.v'],intake_result_sha256=sha(intake_path),resolved_constraints=cfg['constraints'],explicit_generated_clocks=cfg['constraints'].get('generated_clocks',[]),automatic_AD_divider_inference_executed=False,AD_qualification=False,activity_source='Only actual own VCD every physical pin including G/CK; no default activity or invented enable period.',header_generator_sha256=sha(__file__),timing_core_sha256=cfg['timing_core']['sha256'],mapping_executed=False,tools_executed=[])
    dump(work/'header-result.json',result);return result

def measure_case(config_path, intake_path, binding_path, case_record_path,
                 full_f_path, expected_case_ids, work, output, *, power_plan_path, preflight_only=False, run_manager=None,
                 power_binding_path=None, initialization_fill='0', initialization_seed=0):
    """Analyze one actual complete case after trusted full-F all-pass.

    expected_case_ids comes from the private unchanged functional registry,
    never from the candidate or its recorded results. case_record format is
    chip-direct-netlist-power-case-v1; it references the actual cycle execution
    and unchanged original-comparator alignment, plus the fixed integer window.
    """
    config_path = Path(config_path).resolve(strict=True)
    cfg = json.loads(config_path.read_text())
    support = cfg['direct_netlist_runtime']
    if support['power_core']['sha256'] != CORE_SHA:
        raise ValueError('direct P requires the qualified native consumed-activity core')
    if support['functional_binding']['sha256'] != BINDING_SHA:
        raise ValueError('direct P requires the path-identity binding validator r2')
    if cfg['sta_payload']['sha256'] != PAYLOAD_SHA:
        raise ValueError('direct P requires the actual qualified activity payload')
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
    install_run_manager(run_manager,support,common)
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
    capture = load(support['power_capture'], '_chip_direct_power_init_capture')
    functional_binding_ref = {'path': str(binding_path), 'sha256': sha(binding_path)}
    power_binding_ref = (functional_binding_ref if power_binding_path is None else
                         {'path': str(Path(power_binding_path).resolve(strict=True)), 'sha256': sha(power_binding_path)})
    power_binding, power_profile_ref, power_state = capture.verify(
        power_binding_ref, intake_path=intake_path, functional_binding_ref=functional_binding_ref,
        rule_ref=support['power_init'], cell_model=checked(cfg['simulation_model']), binder=validator, fill=initialization_fill, seed=initialization_seed)
    f = json.loads(Path(full_f_path).read_text())
    if f.get('format') != 'chip-direct-netlist-full-functional-v1' or f.get('binding_sha256') != sha(binding_path):
        raise ValueError('complete F does not belong to this actual compiled submission')
    if (not expected_case_ids or len(expected_case_ids) != len(set(expected_case_ids))
            or set(f.get('case_results', {})) != set(expected_case_ids)
            or any(row.get('passed') is not True for row in f['case_results'].values())):
        raise ValueError('native P is unavailable unless every original functional case passed')
    plan = json.loads(Path(power_plan_path).read_text())
    scoring = load(support['scorer'], '_chip_direct_power_fixed_scorer')
    if support['scorer']['sha256'] != '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529':
        raise ValueError('direct P requires unchanged product-v5 scorer')
    planned_cases, plan_sha = scoring.validate_power_plan(plan)
    if plan['library_sha256'] != cfg['liberty']['sha256'] or plan['constraints_sha256'] != scoring.canonical_sha256(cfg['constraints']):
        raise ValueError('fixed power plan library/constraints differ from this analysis')
    case = json.loads(Path(case_record_path).read_text())
    if case.get('format') != 'chip-direct-netlist-event-power-case-v1' or case['functional_case_id'] not in expected_case_ids:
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
    alignment = document(case['alignment'])
    if (execution.get('format') != 'chip-direct-netlist-event-execution-v1'
            or execution.get('exit_code') != 0 or execution.get('timed_out') is not False
            or execution.get('cleanup_errors') != [] or execution.get('no_state_initialization') is not True):
        raise ValueError('actual complete own-case execution is required')
    if checked(execution['compiled_model']) != checked(power_binding['compiled_model']):
        raise ValueError('own waveform was not produced by the power-capture compiled model')
    if checked(execution['compile_receipt']) != checked(power_binding['compiler_receipt']):
        raise ValueError('own case references another actual power compilation')
    if (alignment.get('functional_case_id') != case['functional_case_id']
            or checked(alignment['observed']) != checked(execution['output'])
            or alignment.get('case_result') != f['case_results'][case['functional_case_id']]
            or alignment.get('original_function_executed_unmodified') is not True):
        raise ValueError('own case is not bound to its original complete F comparison')
    if alignment['samples'] != execution['original_complete_sample_count']:
        raise ValueError('partial trace cannot supply a power case')
    input_checker = load(support['event_input_validator'], '_direct_original_event_input_checker')
    provenance = case['input_provenance']
    if provenance['gold']['sha256'] != planned['oracle_gold_sha256']:
        raise ValueError('actual event input proof uses another reference gold')
    keys=('interface','gold','original_case','event_runtime','comparator')
    if provenance.get('format')=='chip-static-firstD-raw-event-provenance-v1':
        keys+=('model_profile','codec','codec_dependency','original_registry','original_stimulus')
        if provenance['original_registry']['sha256']!=f.get('corpus_sha256') or checked(provenance['original_stimulus'])!=original_stimulus:
            raise ValueError('independent original full-F corpus/stimulus differs')
    else:keys+=('event_alignment',)
    for key in keys:checked(provenance[key])
    if power_profile_ref is not None and provenance.get('model_profile') != power_profile_ref:
        raise ValueError('power case provenance does not bind the power-capture model profile')
    proof = input_checker.verify_event_input(case['execution'], power_binding_ref, provenance)
    if not proof['qualified'] or proof['functional_case_id'] != case['functional_case_id'] or proof['samples'] != alignment['samples']:
        raise ValueError('actual whole original event stream/output comparison differs')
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
    if execution.get('capture_start_fs') is None:
        raise ValueError('functional case did not capture its own waveform')
    if end*unit > Decimal(proof['actual_finish_time_fs'])*Decimal('1e-15'):
        raise ValueError('power window exceeds complete actual case duration')
    if start*unit < Decimal(execution['capture_start_fs'])*Decimal('1e-15'):
        raise ValueError('own waveform began after the fixed measurement window')
    if preflight_only:
        return dict(format='chip-static-event-direct-P-preflight-v1',passed=True,event_input_binding=proof,native_analysis_executed=False,mapping_executed=False,compiled_model_sha256=binding['compiled_model']['sha256'],functional_binding_sha256=sha(binding_path),intake_result_sha256=sha(intake_path),power_binding_sha256=power_binding_ref['sha256'],power_simulation_model_sha256=power_binding['compiled_model']['sha256'],power_initial_state=power_state)
    work = Path(work).resolve()
    if work.exists():
        raise ValueError('fresh independent native analysis directory required')
    work.mkdir(parents=True)
    header = generate_power_header(config_path,intake_path,work/'header',timing=timing)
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
                'initial_state_sha256': accepted['initial_state_sha256'],
                'power_binding_sha256': power_binding_ref['sha256'],
                'power_simulation_model_sha256': power_binding['compiled_model']['sha256'],
                'power_initial_state': power_state}
    dump(work/'manifest.json', manifest)
    result = core.measure(SimpleNamespace(config=str(config_path), manifest=str(work/'manifest.json'),
            netlist=accepted['artifacts']['physical.v']['path'], vcd=str(vcd), scope=scope,
            start_ns=start_ns, end_ns=end_ns, work=str(work/'native'), output=str(output)))
    result.update(method='native-direct-submitted-netlist-own-vcd-consumed-activity-v1',
            mapping_executed=False, intake_result_sha256=sha(intake_path),
            fixed_power_plan_sha256=sha(power_plan_path), power_case_id=case['power_case_id'],
            event_input_binding=proof, actual_producer_format=execution['format'],
            functional_case_id=case['functional_case_id'],
            hardware_graph_sha256=accepted['hardware_graph_sha256'],
            initial_state_sha256=accepted['initial_state_sha256'],
            functional_binding_sha256=sha(binding_path), full_functional_result_sha256=sha(full_f_path),
            actual_case_record_sha256=sha(case_record_path),
            fixed_cell_model_sha256=cfg['simulation_model']['sha256'],
            functional_model_sha256=binding['compiled_model']['sha256'],
            direct_power_adapter_sha256=sha(__file__), core_sha256=CORE_SHA,
            executed_header_sha256=header['header_tcl']['sha256'],
            power_only_header_policy=cfg['power_header_policy'],power_header_AD_qualification=False,
            power_binding_sha256=power_binding_ref['sha256'],
            power_simulation_model_sha256=power_binding['compiled_model']['sha256'],
            power_initial_state=power_state)
    result['measurement_id'] = hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    dump(output, result)
    return result
