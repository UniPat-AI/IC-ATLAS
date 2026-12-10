"""Private direct-submitted-netlist own-VCD power adapter.

The exact accepted F view has a separately authenticated official UDP P initial
estimate and its own compilation. Original reset/writes and later X remain. The
pinned native core and strict consumed-activity audit preserve unknown pins.
"""
import argparse
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from types import SimpleNamespace

CORE_SHA = 'f427d6df5f5288624469066c18111fad11ccb143cef6dbe9dc5c338f28983d54'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
BINDING_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
POWER_INIT_RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
POWER_BINDING_FORMAT = 'chip-submitted-netlist-power-binding-v1'
POWER_STIMULUS_FORMAT = 'chip-power-stimulus-storage-response-determinization-v1'
STORAGE_RESPONSE_MODEL = 'boundary_replayed_responses_unchanged'
POWER_STATE_KEYS = ('format', 'rule', 'fill', 'seed', 'scoring_rule_view',
    'functional_view_sha256', 'power_view_sha256', 'official_model_sha256',
    'power_cells_sha256', 'private_catalog_sha256', 'helper_sha256', 'functional_profile',
    'determinized_state_instances', 'udp_initial_values', 'determinized_via_INIT_Q',
    'notifier_assignments', 'external_storage_determinized_bits')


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


def verify_power_capture(cfg, support, accepted, intake_path, binding, binding_path, case, execution,
                         alignment, proof, input_checker, provenance, validator):
    """Re-derive the official P view and clones and authenticate the F/P compile relation."""
    pb_ref = case.get('power_binding')
    if type(pb_ref) is not dict:
        raise ValueError('official UDP P binding required')
    pb = document(pb_ref)
    if pb.get('format') != POWER_BINDING_FORMAT or pb.get('mapping_executed') is not False:
        raise ValueError('official UDP P binding format differs')
    if (checked(pb['intake_receipt']) != Path(intake_path).resolve()
            or checked(pb['functional_binding']) != Path(binding_path).resolve()):
        raise ValueError('P binding belongs to another accepted F view')
    rule_ref = support['power_init']
    if pb.get('rule_module') != rule_ref or pb.get('private_catalog') != cfg['power_catalog']:
        raise ValueError('official P helper/catalog identity differs')
    rule = load(rule_ref, '_chip_direct_official_power_rule')
    fill = cfg.get('power_initial_state_estimate_fill', '0')
    if fill not in ('0', '1', 'random') or (fill != '0' and cfg.get('author_sensitivity_only') is not True):
        raise ValueError('official P uses fill0; other fills require a private author sensitivity config')
    expected = rule.verify(accepted['artifacts']['functional.v']['path'], cfg['simulation_model']['path'],
        checked(pb['power_view']), checked(pb['power_cells']), checked(pb['power_initial_state']),
        fill=fill, seed=20261107, catalog_path=checked(cfg['power_catalog']))
    if (rule.RULE != POWER_INIT_RULE or expected.get('rule') != POWER_INIT_RULE
            or expected.get('fill') != fill or expected.get('scoring_rule_view') is not (fill == '0')
            or expected.get('functional_view_sha256') != accepted['functional_netlist_sha256']
            or expected.get('power_view_sha256') != pb['power_view']['sha256']
            or expected.get('power_cells_sha256') != pb['power_cells']['sha256']
            or expected.get('official_model_sha256') != cfg['simulation_model']['sha256']
            or expected.get('private_catalog_sha256') != cfg['power_catalog']['sha256']
            or expected.get('helper_sha256') != rule_ref['sha256']
            or expected.get('external_storage_determinized_bits') != 0
            or expected.get('notifier_assignments') != 0 or expected.get('determinized_via_INIT_Q') != 0):
        raise ValueError('official P source, state plan, clone or rule binding differs')
    if pb.get('reused_functional_compilation') is not False:
        raise ValueError('official P must retain its own exact clone-source compilation')
    if (pb.get('fixed_cell_model_sha256') != binding['fixed_cell_model_sha256']
            or pb.get('library_sha256') != binding['library_sha256']):
        raise ValueError('official P original library/model differ from F')
    summary = {key: expected[key] for key in POWER_STATE_KEYS}
    summary['reused_functional_compilation'] = False
    stim = pb.get('power_stimulus')
    row = stim.get('cases', {}).get(case['functional_case_id']) if type(stim) is dict else None
    if (type(stim) is not dict or stim.get('format') != POWER_STIMULUS_FORMAT
            or stim.get('external_storage_model') != STORAGE_RESPONSE_MODEL
            or type(row) is not dict or type(row.get('external_storage_determinized_bits')) is not int
            or row['external_storage_determinized_bits'] != 0
            or row.get('power_stimulus_equals_functional_stimulus') is not True
            or row.get('functional_stimulus_sha256') != execution['stimulus']['sha256']):
        raise ValueError('P must retain the complete recorded binary F input')
    summary['external_storage_model'] = stim['external_storage_model']
    summary['external_storage_determinized_bits'] = 0
    compilation = document(pb['compiler_receipt'])
    startup = document(pb['power_startup'])
    if (pb['power_startup_transform'] != support['power_startup']
            or startup['transform'] != support['power_startup']
            or startup['inventory'] != cfg['power_startup_inventory']
            or startup['policy'] != cfg['power_startup_policy']
            or startup['event_runtime'] != provenance['event_runtime']
            or startup['format'] != 'chip-power-event-declaration-startup-v1'
            or startup['procedural_bytes_preserved'] is not True
            or startup['all_original_events_and_absolute_times_preserved'] is not True
            or startup['initial_first_D_tick_fs'] != 0 or startup['added_clock_cycles'] != 0
            or startup['internal_state_touched'] is not False
            or compilation.get('power_startup') != pb['power_startup']):
        raise ValueError('P startup must bind the original time-zero D and unchanged event behavior')
    for key in ('transform','inventory','policy','power_driver'):checked(startup[key])
    summary['input_startup'] = dict(rule=startup['format'],profile_id=startup['profile_id'],
        source_testbench_sha256=startup['source_testbench_sha256'],
        **{key+'_sha256':startup[key]['sha256'] for key in ('transform','inventory','policy','power_driver')})
    steps = compilation.get('steps', [compilation])
    fcompile = document(binding['compiler_receipt'])
    relation = load(support['power_compile_relation'], '_chip_power_compile_relation')
    relation.verify_compile_relation(fcompile, compilation,
        accepted['artifacts']['functional.v'], pb['power_view'], validator, power_cells=pb['power_cells'],
        power_driver=startup['power_driver'])
    fsteps = fcompile.get('steps', [fcompile])
    if (compilation.get('format') != 'chip-direct-netlist-functional-compile-v1' or len(steps) != 1
            or len(fsteps) != 1):
        raise ValueError('actual single-step power-only compilation receipt required')
    step, fstep = validator.check_step(steps[0], 0), fsteps[0]
    ins = [row['sha256_before'] for row in steps[0]['inputs']]
    fins = [row['sha256_before'] for row in fstep['inputs']]
    if (len(ins) != 4 or len(fins) != 3 or ins[0] != expected['power_view_sha256']
            or fins[0] != accepted['functional_netlist_sha256'] or ins[1] != fins[1]
            or ins[2] != startup['power_driver']['sha256']
            or ins[3] != expected['power_cells_sha256']
            or ins[1] != cfg['simulation_model']['sha256']
            or steps[0]['argv'][:5] != fstep['argv'][:5] or len(steps[0]['argv']) != len(fstep['argv']) + 1
            or steps[0].get('tools') != fstep.get('tools')
            or [r['sha256'] for r in steps[0].get('runtime_dependencies', [])]
                != [r['sha256'] for r in fstep.get('runtime_dependencies', [])]
            or steps[0].get('compiler_uid') != fstep.get('compiler_uid')
            or compilation.get('model') is None
            or {k: compilation['model'][k] for k in ('path', 'sha256')} != {k: pb['compiled_model'][k] for k in ('path', 'sha256')}
            or checked(pb['compiled_model']) == checked(binding['compiled_model'])):
        raise ValueError('power-only compilation differs from F beyond the netlist view and startup driver')
    pexec_ref, palign_ref = case.get('power_execution'), case.get('power_alignment')
    if type(pexec_ref) is not dict or type(palign_ref) is not dict:
        raise ValueError('power-only replay receipts required')
    pexecution, palignment = document(pexec_ref), document(palign_ref)
    if (pexecution.get('format') != 'chip-direct-netlist-event-execution-v1'
            or pexecution.get('exit_code') != 0 or pexecution.get('timed_out') is not False
            or pexecution.get('cleanup_errors') != [] or pexecution.get('inputs_unchanged') is not True
            or pexecution.get('completed_original_events') is not True
            or checked(pexecution['compiled_model']) != checked(pb['compiled_model'])
            or checked(pexecution['compile_receipt']) != checked(pb['compiler_receipt'])
            or pexecution.get('capture_start_fs') != execution.get('capture_start_fs')
            or pexecution['normalized_source_events']['sha256'] != execution['normalized_source_events']['sha256']
            or pexecution['stimulus']['sha256'] != execution['stimulus']['sha256']
            or 'vcd' not in pexecution):
        raise ValueError('power waveform is not a complete power-only replay of the original case')
    if (palignment.get('functional_case_id') != case['functional_case_id']
            or checked(palignment['observed']) != checked(pexecution['output'])
            or palignment.get('original_function_executed_unmodified') is not True
            or palignment.get('case_result', {}).get('passed') is not True
            or palignment.get('samples') != alignment['samples']
            or palignment['samples'] != pexecution['original_complete_sample_count']):
        raise ValueError('power-only replay differs from the oracle-defined gold')
    pproof = input_checker.verify_event_input(pexec_ref, pb_ref, provenance,power_startup=pb['power_startup'])
    if (not pproof['qualified'] or pproof['functional_case_id'] != case['functional_case_id']
            or pproof['samples'] != alignment['samples'] or pproof['events'] != proof['events']):
        raise ValueError('power-only replay does not reproduce the complete original comparison')
    return summary, pb_ref, pb, pexec_ref, pexecution, pproof


def measure_case(config_path, intake_path, binding_path, case_record_path,
                 full_f_path, expected_case_ids, work, output, *, power_plan_path):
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
    if checked(execution['compiled_model']) != checked(binding['compiled_model']):
        raise ValueError('own waveform was not produced by the functional compiled model')
    if checked(execution['compile_receipt']) != checked(binding['compiler_receipt']):
        raise ValueError('own case references another actual compilation')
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
    for key in ('interface','gold','original_case','event_runtime','event_alignment','comparator'):
        checked(provenance[key])
    proof = input_checker.verify_event_input(case['execution'], {'path':str(binding_path),'sha256':sha(binding_path)}, provenance)
    if not proof['qualified'] or proof['functional_case_id'] != case['functional_case_id'] or proof['samples'] != alignment['samples']:
        raise ValueError('actual whole original event stream/output comparison differs')
    power_state, pb_ref, pb, pexec_ref, pexecution, pproof = verify_power_capture(
        cfg, support, accepted, intake_path, binding, binding_path, case, execution, alignment, proof,
        input_checker, provenance, validator)
    vcd = checked(pexecution['vcd'])
    scope = case['scope']
    if scope != pexecution['vcd']['scope'] or not scope or '.' in scope:
        raise ValueError('direct-cycle scope must be the exact slash-delimited producer scope')
    window = case['window_exact']
    start, end = window['start_tick'], window['end_tick']
    if type(start) is not int or type(end) is not int or start < 0 or end <= start:
        raise ValueError('fixed power window requires increasing exact integer ticks')
    unit = Decimal(str(window['time_unit_s']))
    if not unit.is_finite() or unit <= 0:
        raise ValueError('invalid exact tick unit')
    if pexecution.get('capture_start_fs') is None:
        raise ValueError('power case did not capture its own waveform')
    if end*unit > Decimal(pproof['actual_finish_time_fs'])*Decimal('1e-15'):
        raise ValueError('power window exceeds complete actual case duration')
    if start*unit < Decimal(pexecution['capture_start_fs'])*Decimal('1e-15'):
        raise ValueError('own waveform began after the fixed measurement window')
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
                'actual_transport_stimulus_sha256': pexecution['stimulus']['sha256'],
                'simulation_model_sha256': cfg['simulation_model']['sha256'],
                'replay_driver_sha256': case['replay_driver_sha256'],
                'mapping_executed': False, 'functional_binding_sha256': sha(binding_path),
                'compiled_simulation_model_sha256': pb['compiled_model']['sha256'],
                'functional_compiled_model_sha256': binding['compiled_model']['sha256'],
                'power_simulation_model_sha256': pb['compiled_model']['sha256'],
                'power_initial_state': power_state,
                'initial_state_sha256': accepted['initial_state_sha256']}
    dump(work/'manifest.json', manifest)
    result = core.measure(SimpleNamespace(config=str(config_path), manifest=str(work/'manifest.json'),
            netlist=accepted['artifacts']['physical.v']['path'], vcd=str(vcd), scope=scope,
            start_ns=start_ns, end_ns=end_ns, work=str(work/'native'), output=str(output)))
    result.update(method='native-direct-submitted-netlist-own-vcd-consumed-activity-v1',
            mapping_executed=False, intake_result_sha256=sha(intake_path),
            fixed_power_plan_sha256=sha(power_plan_path), power_case_id=case['power_case_id'],
            event_input_binding=pproof, functional_event_input_binding=proof,
            actual_producer_format=pexecution['format'],
            functional_case_id=case['functional_case_id'],
            hardware_graph_sha256=accepted['hardware_graph_sha256'],
            initial_state_sha256=accepted['initial_state_sha256'],
            functional_binding_sha256=sha(binding_path), full_functional_result_sha256=sha(full_f_path),
            actual_case_record_sha256=sha(case_record_path),
            fixed_cell_model_sha256=cfg['simulation_model']['sha256'],
            functional_model_sha256=binding['compiled_model']['sha256'],
            power_simulation_model_sha256=pb['compiled_model']['sha256'],
            power_binding_sha256=pb_ref['sha256'], power_initial_state=power_state,
            direct_power_adapter_sha256=sha(__file__), core_sha256=CORE_SHA,
            executed_header_sha256=header['header_tcl']['sha256'])
    result['measurement_id'] = hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    dump(output, result)
    return result
