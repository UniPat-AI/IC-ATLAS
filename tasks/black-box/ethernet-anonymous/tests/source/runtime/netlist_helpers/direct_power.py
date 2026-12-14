"""Private direct-submitted-netlist own-VCD native power adapter.

The accepted F view and unchanged raw native cells define the graph. A separate
P-only scalar-state estimate and declared storage-X input derivation must be
reproduced exactly. F/probe/gold retain natural unspecified storage.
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
POWER_INIT_SHA = '0941a2a38ce7291ab1aea2225940ae279657210633ccacb474e59e743df3a8a8'
POWER_INIT_RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
POWER_STIMULUS_SHA = 'cd66bb442b09f04258c740af50418d2d450d779eb028e3519f4644256793ea6e'
POWER_STIMULUS_RULE = 'chip-power-only-boundary-storage-x-to-0-v1'
POWER_BINDING_ROLE = 'power_only_initial_state_view'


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

def verify_compile_relation(functional_receipt, power_receipt, functional_view, power_view, validator, power_cells):
    def fail(message):
        raise ValueError('power compilation relation: ' + message)

    if functional_receipt.get('format') != power_receipt.get('format'):
        fail('receipt format changed')
    f_steps = [validator.check_step(s, i) for i, s in enumerate(functional_receipt.get('steps', [functional_receipt]))]
    p_steps = [validator.check_step(s, i) for i, s in enumerate(power_receipt.get('steps', [power_receipt]))]
    if len(f_steps) != 1 or len(p_steps) != 1:
        fail('this adapter requires one native compile step; observer/multi-step adapters need their own proof')
    f, p = f_steps[0], p_steps[0]
    for key in ('tools', 'runtime_dependencies', 'compiler_uid'):
        if f.get(key) != p.get(key):
            fail(key + ' changed')
    fi, pi = f['inputs'], p['inputs']
    if len(pi) != len(fi) + 1:
        fail('exactly one private official clone source must be added')
    extra = pi[-1]
    if extra['sha256'] != power_cells['sha256'] or Path(extra['path']).resolve() != Path(power_cells['path']).resolve():
        fail('extra source is not the exact derived private official clone')
    found = 0
    for a, b in zip(fi, pi[:-1]):
        # check_step has authenticated the actual source bytes. Native F runners
        # may compile a frozen copy of intake/functional.v in compile-input/;
        # exactly one matching content hash proves the same accepted F view.
        source_is_f = a['sha256'] == functional_view['sha256']
        if source_is_f:
            found += 1
            if b['sha256'] != power_view['sha256'] or Path(b['path']).resolve() != Path(power_view['path']).resolve():
                fail('accepted F view was not replaced by the exact power view')
        elif a['sha256'] != b['sha256']:
            fail('non-netlist input changed')
    if found != 1:
        fail('accepted F view must occur exactly once')

    def canonical_argv(step, inputs):
        argv = list(step['argv'])
        if argv.count('-o') != 1:
            fail('exactly one native output option required')
        output_index = argv.index('-o') + 1
        if output_index >= len(argv):
            fail('missing native output path')
        normalized = {}
        for i, item in enumerate(inputs):
            path = item['argv_path']
            if path in normalized or argv.count(path) != 1:
                fail('input argv identity missing or duplicated')
            normalized[path] = '<input:%d>' % i
        argv = [normalized.get(a, a) for a in argv]
        argv[output_index] = '<compiled-model-output>'
        return argv

    p_argv = canonical_argv(p, pi)
    clone_token = '<input:%d>' % len(fi)
    if p_argv[-1:] != [clone_token] or p_argv.count(clone_token) != 1:
        fail('private clone must be the single final source argument')
    if canonical_argv(f, fi) != p_argv[:-1]:
        fail('compiler options or source order changed')
    for key in ('input_formats', 'clock_port', 'interface', 'top', 'timebase', 'official_functional_profile_sha256', 'official_functional_flags'):
        if functional_receipt.get(key) != power_receipt.get(key):
            fail('native compile metadata changed: ' + key)
    return {'qualified': True, 'compile_steps': 1, 'replaced_functional_views': found,
            'same_tools_runtime_uid_options_and_other_input_bytes': True,
            'one_exact_private_official_clone_added': True,
            'authenticated_functional_view_content_aliases_allowed': True}


def verify_power_model(case, binding, binding_path, cfg, validator):
    """Power capture provenance under the public power-only initial-state rules.

    The waveform must come from the pinned INIT rule's determinization of this accepted F view
    (the same F compilation when that rule changes nothing, otherwise a separate actual
    compilation of exactly that view with the same fixed cells), replayed on the pinned
    boundary-storage rule's power stimulus derived from the fixed functional stimulus (the F
    run itself only when both rules change nothing). F grading never uses these."""
    pm, stim = case.get('power_model'), case.get('power_stimulus')
    if type(pm) is not dict or type(stim) is not dict:
        raise ValueError('power-only initial-state provenance required')
    support = cfg['direct_netlist_runtime']
    rule_ref, stim_ref = support.get('power_init'), support.get('power_stimulus')
    if (type(rule_ref) is not dict or rule_ref.get('sha256') != POWER_INIT_SHA or pm.get('rule_module') != rule_ref
            or type(stim_ref) is not dict or stim_ref.get('sha256') != POWER_STIMULUS_SHA
            or stim.get('rule_module') != stim_ref):
        raise ValueError('pinned power-only initial-state rule modules required')
    rule = load(rule_ref, '_chip_direct_power_init_rule')
    srule = load(stim_ref, '_chip_direct_power_stimulus_rule')
    if getattr(rule, 'RULE', None) != POWER_INIT_RULE or getattr(srule, 'RULE', None) != POWER_STIMULUS_RULE:
        raise ValueError('unexpected power-only initial-state rule')
    view = checked(pm['power_view'])
    clone = checked(pm['power_cells'])
    expected = rule.verify(checked(binding['functional_simulation']), checked(cfg['simulation_model']),
            view, clone, checked(pm['power_initial_state']), fill='0', catalog_path=checked(cfg['model_contract']))
    state = document(pm['power_initial_state'])
    if (state != expected
            or expected.get('scoring_rule_view') is not True or expected.get('fill') != '0'
            or expected.get('functional_view_sha256') != binding['functional_simulation']['sha256']
            or expected.get('power_view_sha256') != pm['power_view']['sha256']
            or expected.get('official_model_sha256') != binding['fixed_cell_model_sha256']
            or expected.get('external_storage_determinized_bits') != 0):
        raise ValueError('power view is not the public x->0 determinization of the accepted F view')
    profile = document(support['typed_transport_profile'])
    warm_ref = support['power_warmup']
    warm = load(warm_ref, '_chip_complete_pin_warmup')
    wm = case['power_warmup']
    if wm['rule_module'] != warm_ref:
        raise ValueError('power warmup rule differs from fixed configuration')
    wreceipt = document(wm['receipt'])
    fcase = document(case['functional_power_case'])
    falign = document(fcase['alignment'])
    if fcase['original_stimulus'] != case['original_stimulus'] or wreceipt['target_gold']['sha256'] != falign['reference_sha256']:
        raise ValueError('power warmup target differs from complete F case')
    power_bytes, sreceipt, gold_bytes, expected_warmup = warm.prepare(cfg, profile, srule,
            case['original_stimulus'], wreceipt['target_gold'], falign['samples'], falign['oracle_defined_bits'])
    if wreceipt != expected_warmup:
        raise ValueError('power warmup receipt differs from its fixed complete pin sequence')
    if (checked(stim['stimulus']).read_bytes() != power_bytes or document(stim['receipt']) != sreceipt
            or sreceipt.get('functional_stimulus_sha256') != wreceipt['combined_original_sha256']
            or sreceipt.get('power_stimulus_sha256') != stim['stimulus']['sha256']):
        raise ValueError('power stimulus is not the public boundary-storage x->0 derivation of the fixed stimulus')
    reused = pm.get('reused_functional_compilation')
    if type(reused) is not bool or reused != (expected['determinized_state_instances'] == 0):
        raise ValueError('power compilation reuse must match a no-op determinization')
    reused_capture = stim.get('reused_functional_capture')
    if type(reused_capture) is not bool or reused_capture != (reused and sreceipt['external_storage_determinized_bits'] == 0 and wreceipt['prefix_rows'] == 0):
        raise ValueError('F capture reuse requires both power-only rules to be no-ops')
    consumed = stim['stimulus'] if not reused_capture else case['original_stimulus']
    if stim.get('consumed_stimulus') != consumed:
        raise ValueError('power execution consumed another stimulus')
    binding_ref = {'path': str(Path(binding_path).resolve()), 'sha256': sha(binding_path)}
    if reused:
        if pm.get('power_binding') != binding_ref:
            raise ValueError('no-op determinization must reuse the verified F compilation')
        power_binding = binding
    else:
        power_binding = document(pm['power_binding'])
        if (power_binding.get('format') != 'chip-submitted-netlist-functional-binding-v1'
                or power_binding.get('mapping_executed') is not False
                or power_binding.get('role') != POWER_BINDING_ROLE
                or power_binding.get('power_initial_state_rule') != POWER_INIT_RULE
                or power_binding.get('functional_binding') != binding_ref
                or power_binding.get('functional_view') != binding['functional_simulation']
                or power_binding.get('functional_simulation') != pm['power_view']
                or power_binding.get('power_initial_state') != pm['power_initial_state']
                or power_binding.get('power_cells') != pm['power_cells']
                or any(power_binding.get(key) != binding.get(key) for key in (
                    'intake_receipt', 'hardware_graph', 'physical_netlist', 'initial_state',
                    'library_sha256', 'fixed_cell_model_sha256', 'submitted_netlist_sha256'))):
            raise ValueError('power binding is not the power-only view of this accepted F compilation')
        compilation = document(power_binding['compiler_receipt'])
        if compilation.get('format') != 'chip-direct-netlist-functional-compile-v1':
            raise ValueError('actual power-only compilation receipt required')
        verify_compile_relation(document(binding['compiler_receipt']), compilation,
                                binding['functional_simulation'], pm['power_view'], validator, pm['power_cells'])
        steps = [validator.check_step(step, ordinal)
                 for ordinal, step in enumerate(compilation.get('steps', [compilation]))]
        consumed_inputs = {item['sha256'] for step in steps for item in step['inputs']}
        if (pm['power_cells']['sha256'] not in consumed_inputs or pm['power_view']['sha256'] not in consumed_inputs
                or binding['fixed_cell_model_sha256'] not in consumed_inputs
                or binding['functional_simulation']['sha256'] in consumed_inputs):
            raise ValueError('power-only compilation must consume exactly the power view and fixed cells')
        model = checked(power_binding['compiled_model'])
        out = power_binding['compiled_model'].get('argv_path')
        if (type(compilation.get('model')) is not dict
                or compilation['model'].get('sha256') != power_binding['compiled_model']['sha256']
                or Path(compilation['model']['path']).resolve() != model
                or not any(step['argv'][i] == '-o' and i + 1 < len(step['argv']) and step['argv'][i + 1] == out
                           for step in steps for i in range(len(step['argv'])))):
            raise ValueError('power-only compiled model is not the actual compiler output')
        if (model == checked(binding['compiled_model'])
                or power_binding['compiled_model']['sha256'] == binding['compiled_model']['sha256']
                or checked(power_binding['compiler_receipt']) == checked(binding['compiler_receipt'])):
            raise ValueError('power-only model must be a separate actual compilation')
    summary = {key: expected[key] for key in (
        'format', 'rule', 'functional_view_sha256', 'power_view_sha256',
        'determinized_state_instances', 'determinized_via_INIT_Q',
        'udp_initial_values', 'notifier_assignments', 'official_model_sha256', 'power_cells_sha256', 'private_catalog_sha256', 'helper_sha256')}
    summary.update(external_storage_model=sreceipt['external_storage_model'],
                   external_storage_determinized_bits=sreceipt['external_storage_determinized_bits'],
                   reused_functional_compilation=reused)
    stimulus_summary = {key: sreceipt[key] for key in ('format', 'rule', 'functional_stimulus_sha256',
                        'power_stimulus_sha256', 'storage_fields', 'rows_changed', 'external_storage_determinized_bits')}
    stimulus_summary['reused_functional_capture'] = reused_capture
    return power_binding, summary, stimulus_summary, reused_capture, consumed, (warm, wreceipt, gold_bytes)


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
    if case.get('format') != 'chip-direct-netlist-power-case-v1' or case['functional_case_id'] not in expected_case_ids:
        raise ValueError('fixed P case does not identify an original functional case')
    if not any(ref['sha256'] == case['replay_driver_sha256'] for ref in cfg['pinned_files']):
        raise ValueError('actual cycle driver source absent from sealed context')
    planned = planned_cases[case['power_case_id']]
    if planned['functional_case_id'] != case['functional_case_id'] or planned['window'] != case['window_exact']:
        raise ValueError('actual analysis does not use the independent fixed plan case/window')
    original_stimulus = checked(case['original_stimulus'])
    if sha(original_stimulus) != planned['stimulus_sha256'] or case['testcase_manifest_sha256'] != sha(power_plan_path):
        raise ValueError('actual case does not bind the unchanged fixed plan stimulus')
    power_binding, power_state, power_stimulus, reused_capture, consumed, warm_info = verify_power_model(
        case, binding, binding_path, cfg, validator)
    execution = document(case['execution'])
    alignment = document(case['alignment'])
    if (execution.get('format') != 'chip-direct-netlist-cycle-execution-v1'
            or execution.get('exit_code') != 0 or execution.get('timed_out') is not False
            or execution.get('cleanup_errors') != [] or execution.get('no_state_initialization') is not True):
        raise ValueError('actual complete own-case execution is required')
    if checked(execution['compiled_model']) != checked(power_binding['compiled_model']):
        raise ValueError('own waveform was not produced by the power-capture compiled model')
    if checked(execution['compile_receipt']) != checked(power_binding['compiler_receipt']):
        raise ValueError('own case references another actual compilation')
    if (execution['stimulus'].get('original_sha256') != consumed['sha256']
            or Path(execution['stimulus'].get('original_path', '')).resolve() != checked(consumed)):
        raise ValueError('power execution consumed another stimulus')
    if reused_capture:
        source = document(case['functional_power_case'])
        if source.get('execution') != case['execution'] or source.get('alignment') != case['alignment']:
            raise ValueError('F capture reuse must keep the exact F execution and alignment')
    else:
        comparison = alignment.get('power_replay_comparison')
        if (type(comparison) is not dict or comparison.get('passed') is not True
                or comparison.get('output_sha256') != execution['output']['sha256']
                or comparison.get('samples') != execution['original_complete_input_rows']):
            raise ValueError('power-only replay was not checked against the oracle-defined gold')
        if (execution['stimulus'].get('original_sha256') != consumed['sha256']
                or Path(execution['stimulus'].get('original_path', '')).resolve() != checked(consumed)):
            raise ValueError('power execution consumed another stimulus')
    if (alignment.get('functional_case_id') != case['functional_case_id']
            or checked(alignment['observed']) != checked(execution['output'])
            or alignment.get('case_result') != f['case_results'][case['functional_case_id']]
            or alignment.get('original_function_executed_unmodified') is not True):
        raise ValueError('own case is not bound to its original complete F comparison')
    warm, wreceipt, warm_gold = warm_info
    warm_proof = warm.replay_comparison(cfg, wreceipt, warm_gold, execution, alignment)
    if alignment['samples'] != execution['original_complete_input_rows']:
        raise ValueError('partial trace cannot supply a power case')
    vcd = checked(execution['vcd'])
    scope = case['scope']
    if scope != execution['vcd']['scope'] or not scope or '.' in scope:
        raise ValueError('direct-cycle scope must be the exact slash-delimited producer scope')
    target_window = case['window_exact']
    window = warm.actual_window(target_window, wreceipt)
    start, end = window['start_tick'], window['end_tick']
    if type(start) is not int or type(end) is not int or start < 0 or end <= start:
        raise ValueError('fixed power window requires increasing exact integer ticks')
    unit = Decimal(str(window['time_unit_s']))
    if not unit.is_finite() or unit <= 0:
        raise ValueError('invalid exact tick unit')
    if execution.get('capture_start_fs') is None:
        raise ValueError('functional case did not capture its own waveform')
    if end*unit > Decimal(execution['original_complete_input_rows'])*Decimal('1e-8'):
        raise ValueError('power window exceeds complete actual case duration')
    if start*unit < Decimal(execution['capture_start_fs'])*Decimal('1e-15'):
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
                'target_window_exact': target_window, 'power_warmup': wreceipt, 'power_warmup_validation': warm_proof,
                'testcase_manifest_sha256': case['testcase_manifest_sha256'],
                'stimulus_sha256': planned['stimulus_sha256'],
                'actual_transport_stimulus_sha256': execution['stimulus']['sha256'],
                'simulation_model_sha256': cfg['simulation_model']['sha256'],
                'replay_driver_sha256': case['replay_driver_sha256'],
                'mapping_executed': False, 'functional_binding_sha256': sha(binding_path),
                'compiled_simulation_model_sha256': power_binding['compiled_model']['sha256'],
                'power_simulation_model_sha256': power_binding['compiled_model']['sha256'],
                'functional_compiled_model_sha256': binding['compiled_model']['sha256'],
                'power_initial_state': power_state, 'power_stimulus': power_stimulus,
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
            direct_power_adapter_sha256=sha(__file__), core_sha256=CORE_SHA,
            executed_header_sha256=header['header_tcl']['sha256'],
            power_simulation_model_sha256=power_binding['compiled_model']['sha256'],
            power_initial_state=power_state, power_stimulus=power_stimulus,
            power_warmup=wreceipt, power_warmup_validation=warm_proof, target_window_exact=target_window)
    result['measurement_id'] = hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    dump(output, result)
    return result
