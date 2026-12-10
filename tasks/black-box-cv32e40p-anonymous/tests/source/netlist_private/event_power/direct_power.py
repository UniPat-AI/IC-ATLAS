"""Private direct-submitted-netlist own-VCD power adapter.

No synthesis, mapping, netlist rendering, pin renaming, or activity algorithm
is implemented here. The pinned native core and its consumed-activity audit
execute unchanged after the pinned direct-STA header generator. The waveform it
consumes comes from the public power-only INIT x->0 view of the accepted netlist
(the F compilation itself when that rule changes nothing); F keeps raw native unknown startup until actual pin activity.
"""
import argparse
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from types import SimpleNamespace

CORE_SHA = '90d18e4b9fc1b439dd850d31f15cac477da111cb891a63a33f0852a076c88821'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
BINDING_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
POWER_INIT_RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
POWER_BINDING_FORMAT = 'chip-submitted-netlist-power-binding-v2'
POWER_STIMULUS_FORMAT = 'chip-power-stimulus-storage-response-determinization-v1'
STORAGE_RESPONSE_MODEL = 'boundary_replayed_responses_x_to_0'
POWER_STATE_KEYS = ('format', 'rule', 'functional_view_sha256', 'power_view_sha256',
                    'determinized_state_instances', 'determinized_via_INIT_Q',
                    'udp_initial_values', 'notifier_assignments', 'private_catalog_sha256',
                    'helper_sha256', 'official_model_sha256', 'power_cells_sha256',
                    'functional_profile', 'external_storage_determinized_bits')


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


def validate_rendered_state_instances(rule, functional_view, cell_model, catalog_path):
    """The pinned native helper validates the entire canonical hierarchy."""
    _, _, receipt = rule.derive(functional_view, cell_model, catalog_path=catalog_path)
    return receipt['determinized_state_instances']


def verify_power_capture(cfg, support, accepted, intake_path, binding, binding_path, case, execution,
                         alignment, proof, input_checker, provenance, validator):
    """Power capture under the public power-only INIT x->0 rule (functional grading unchanged).

    The power view is re-derived here with the pinned rule module from the accepted F view; it must
    equal the recorded view and receipt byte for byte. A no-op determinization reuses the verified F
    compilation and capture. Otherwise the separate power-only compilation (same compiler, fixed cell
    model, testbench, plugin and UID; only the netlist view differs) and its complete replay of the
    original case are verified like F, and the replay must reproduce every oracle-defined output bit.
    Returns (summary, binding_ref, binding, execution_ref, execution, strict_input_proof)."""
    pb_ref = case.get('power_binding')
    if type(pb_ref) is not dict:
        raise ValueError('power-only INIT rule binding required')
    pb = document(pb_ref)
    if pb.get('format') != POWER_BINDING_FORMAT or pb.get('mapping_executed') is not False:
        raise ValueError('power-only INIT binding format required')
    if (checked(pb['intake_receipt']) != Path(intake_path).resolve()
            or checked(pb['functional_binding']) != Path(binding_path).resolve()):
        raise ValueError('power-only INIT binding belongs to another accepted F view')
    rule_ref = support['power_init']
    if pb.get('rule_module') != rule_ref:
        raise ValueError('power view was not derived by the pinned public rule module')
    rule = load(rule_ref, '_chip_direct_power_init_rule')
    catalog_ref = cfg['model_contract']
    checked(catalog_ref)
    if pb.get('private_catalog') != catalog_ref:
        raise ValueError('power initialization catalog differs from the accepted native model')
    validate_rendered_state_instances(rule, accepted['artifacts']['functional.v']['path'],
                                      cfg['simulation_model']['path'], catalog_ref['path'])
    view_bytes, clone_bytes, expected = rule.derive(accepted['artifacts']['functional.v']['path'],
                                            cfg['simulation_model']['path'], fill='0',
                                            catalog_path=catalog_ref['path'])
    if (checked(pb['power_view']).read_bytes() != view_bytes
            or checked(pb['power_cells']).read_bytes() != clone_bytes
            or document(pb['power_initial_state']) != expected
            or rule.RULE != POWER_INIT_RULE or expected.get('rule') != POWER_INIT_RULE
            or expected.get('scoring_rule_view') is not True or expected.get('fill') != '0'
            or expected.get('functional_view_sha256') != accepted['functional_netlist_sha256']
            or expected.get('power_view_sha256') != pb['power_view']['sha256']
            or expected.get('official_model_sha256') != cfg['simulation_model']['sha256']
            or expected.get('power_cells_sha256') != pb['power_cells']['sha256']
            or expected.get('private_catalog_sha256') != catalog_ref['sha256']
            or expected.get('helper_sha256') != rule_ref['sha256']
            or expected.get('determinized_via_INIT_Q') != 0
            or expected.get('notifier_assignments') != 0
            or expected.get('udp_initial_values') != expected.get('determinized_state_instances')
            or expected.get('external_storage_determinized_bits') != 0):
        raise ValueError('power view is not the public x->0 determinization of the accepted F view')
    reused = pb.get('reused_functional_compilation')
    initial = document(accepted['artifacts']['initial-state.json'])
    if expected['determinized_state_instances'] != len(initial) or any(
            row.get('INIT_Q') != 'x' or row.get('parameter_supported') is not False for row in initial.values()):
        raise ValueError('power estimate does not exactly cover the accepted unknown sequential inventory')
    profile = document(cfg['functional_library_profile'])
    if (profile['model_sha256'] != cfg['simulation_model']['sha256']
            or profile['icarus_flags'] != ['-g2012', '-gno-specify', '-DTETRAMAX']
            or expected['functional_profile'] != {'defines': ['TETRAMAX'], 'undefined': ['NTC', 'RECREM'],
                                                   'specify': False, 'sdf': False}):
        raise ValueError('power initial estimate belongs to another official functional profile')
    if reused is not False:
        raise ValueError('P external declaration startup requires a separate compilation')
    if (pb.get('fixed_cell_model_sha256') != binding['fixed_cell_model_sha256']
            or pb.get('library_sha256') != binding['library_sha256']):
        raise ValueError('power binding library/cell model differ from F')
    summary = {key: expected[key] for key in POWER_STATE_KEYS}
    summary['reused_functional_compilation'] = reused
    # Boundary-replayed external storage responses: x -> 0 in the power stimulus only. This event
    # transport replays recorded binary D events (x is not representable), so the power stimulus is the
    # functional stimulus and every case determinizes 0 bits; recorded per case in the binding.
    stim = pb.get('power_stimulus')
    row = stim.get('cases', {}).get(case['functional_case_id']) if type(stim) is dict else None
    if (type(stim) is not dict or stim.get('format') != POWER_STIMULUS_FORMAT
            or stim.get('external_storage_model') != STORAGE_RESPONSE_MODEL
            or type(row) is not dict or type(row.get('external_storage_determinized_bits')) is not int
            or row['external_storage_determinized_bits'] != 0
            or row.get('power_stimulus_equals_functional_stimulus') is not True
            or row.get('functional_stimulus_sha256') != execution['stimulus']['sha256']):
        raise ValueError('power stimulus is not the public storage-response x->0 derivation of the F stimulus')
    summary['external_storage_model'] = stim['external_storage_model']
    summary['external_storage_determinized_bits'] = row['external_storage_determinized_bits']
    if reused:
        if (view_bytes != checked(accepted['artifacts']['functional.v']).read_bytes() or clone_bytes
                or pb.get('compiled_model') != binding['compiled_model']
                or pb.get('compiler_receipt') != binding['compiler_receipt']
                or case.get('power_execution') != case['execution']
                or case.get('power_alignment') != case['alignment']):
            raise ValueError('no-op determinization must reuse the verified F compilation and capture')
        return summary, pb_ref, pb, case['execution'], execution, proof
    compilation = document(pb['compiler_receipt'])
    steps = compilation.get('steps', [compilation])
    fcompile = document(binding['compiler_receipt'])
    fsteps = fcompile.get('steps', [fcompile])
    if (compilation.get('format') != 'chip-direct-netlist-functional-compile-v1' or len(steps) != 1
            or len(fsteps) != 1):
        raise ValueError('actual single-step power-only compilation receipt required')
    step, fstep = validator.check_step(steps[0], 0), fsteps[0]
    ins = [row['sha256_before'] for row in steps[0]['inputs']]
    fins = [row['sha256_before'] for row in fstep['inputs']]
    if pb.get('startup_transform') != support['startup_transform'] or pb.get('startup_policy') != support['startup_policy']:
        raise ValueError('P startup sources differ from sealed context')
    startup = load(support['startup_transform'], '_independent_P_external_startup')
    startup_receipt = document(pb['power_startup'])
    startup_proof = startup.verify(checked(startup_receipt['event_source']), checked(startup_receipt['interface']),
        checked(support['startup_policy']), steps[0]['inputs'][2]['path'], checked(pb['power_startup']))
    if startup_proof['original_testbench_sha256'] != fins[2] or startup_proof['generated_driver']['sha256'] != ins[2]:
        raise ValueError('P startup does not derive from the exact compiled F testbench')
    summary['external_driver_startup'] = startup_proof
    def command_roles(row, model):
        roles = {item['argv_path']: '<input%d>' % index for index, item in enumerate(row['inputs'])}
        roles[model.get('argv_path', model['path'])] = '<model>'
        return [roles.get(arg, arg) for arg in row['argv']]
    pcommand = command_roles(step, compilation['model'])
    fcommand = command_roles(fstep, fcompile['model'])
    if (len(ins) != 4 or len(fins) != 3 or ins[0] != expected['power_view_sha256']
            or fins[0] != accepted['functional_netlist_sha256'] or ins[1] != fins[1]
            or ins[1] != cfg['simulation_model']['sha256']
            or ins[3] != expected['power_cells_sha256']
            or pcommand[:-1] != fcommand or pcommand[-1] != '<input3>'
            or steps[0].get('tools') != fstep.get('tools')
            or [r['sha256'] for r in steps[0].get('runtime_dependencies', [])]
                != [r['sha256'] for r in fstep.get('runtime_dependencies', [])]
            or steps[0].get('compiler_uid') != fstep.get('compiler_uid')
            or compilation.get('model') is None
            or {k: compilation['model'][k] for k in ('path', 'sha256')} != {k: pb['compiled_model'][k] for k in ('path', 'sha256')}
            or checked(pb['compiled_model']) == checked(binding['compiled_model'])):
        raise ValueError('power-only compilation differs from F beyond its exact P view, clone source and output paths')
    pexec_ref, palign_ref = case.get('power_execution'), case.get('power_alignment')
    if type(pexec_ref) is not dict or type(palign_ref) is not dict:
        raise ValueError('power-only replay receipts required')
    pexecution, palignment = document(pexec_ref), document(palign_ref)
    summary['external_driver_first_event'] = startup.verify_first_event(
        checked(startup_receipt['interface']), pexecution)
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
    pproof = input_checker.verify_event_input(pexec_ref, pb_ref, provenance,
        power_startup=dict(transform=support['startup_transform'], policy=support['startup_policy']))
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
    if result.get('status') == 'ok':
        logic_reader = load(support['logic_audit'], '_chip_native_window_logic_audit')
        logic_path = work/'logic-audit.json'
        logic = logic_reader.audit(accepted['artifacts']['hardware.json']['path'],
            cfg['liberty']['path'], work/'native/window.vcd', scope, logic_path,
            timing.intake.trusted(cfg))
        if not logic['qualified']:
            raise ValueError('actual power VCD failed the complete combinational settled-logic audit')
        result['cell_logic_audit'] = {'path': str(logic_path), 'sha256': sha(logic_path)}
        result['cell_logic_audit_qualified'] = True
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
