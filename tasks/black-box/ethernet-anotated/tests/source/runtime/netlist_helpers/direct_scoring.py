"""Read-only typed receipt composer for the unchanged product-v5 formula.

Native F model, P-only scalar-state estimate, declared storage-X transformation,
actual compiler closure, full-case comparisons and activity are independently
validated. The native cell model itself is never patched.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile

SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
BINDER_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
CORE_SHA = '90d18e4b9fc1b439dd850d31f15cac477da111cb891a63a33f0852a076c88821'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
INPUT_SHA = 'a56384abc6b3ba09e0de1a89fd5a2a690e7af4e20ee4cd93c06d0de6066d397d'
CYCLE_SHA = '8b2734354e677b49cd502d6b8d8c1830272dd7f7056a2a9b40b26018b8d35833'
POWER_SHA = '31d2f380c823467ae728f03f0af979625fcb207afd0fb1335550fab3de4a7d07'
POWER_INIT_SHA = 'f5f65c99740bef6400f9bce7e9e5de16cb8d918b6ee58ad1daff6cf1d988378f'
POWER_INIT_RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
POWER_STIMULUS_SHA = 'cd66bb442b09f04258c740af50418d2d450d779eb028e3519f4644256793ea6e'
POWER_STIMULUS_RULE = 'chip-power-only-boundary-storage-x-to-0-v1'
POWER_BINDING_ROLE = 'power_only_initial_state_view'
METHOD = 'native-direct-submitted-netlist-own-vcd-consumed-activity-v1'


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


class Reader:
    def __init__(self):
        self.identities = {}

    def path(self, ref):
        require(type(ref) is dict and isinstance(ref.get('path'), str), 'missing trusted artifact')
        path = Path(ref['path'])
        require(path.is_absolute(), 'trusted artifacts need absolute paths')
        path = path.resolve(strict=True)
        identity = ref.get('sha256')
        require(isinstance(identity, str) and len(identity) == 64
                and set(identity) <= set('0123456789abcdef'), 'invalid trusted artifact hash')
        if path not in self.identities:
            require(sha(path) == identity, 'trusted artifact changed: ' + str(path))
            self.identities[path] = identity
        require(self.identities[path] == identity, 'conflicting artifact identities: ' + str(path))
        return path

    def doc(self, ref):
        result = json.loads(self.path(ref).read_text())
        require(type(result) is dict, 'trusted receipt must be an object')
        return result

    def module(self, ref, name, expected=None):
        path = self.path(ref)
        if expected is not None:
            require(ref['sha256'] == expected, 'unsupported shared implementation: ' + name)
        spec = importlib.util.spec_from_file_location(name, path)
        result = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(result)
        return result

    def unchanged(self):
        for path, identity in self.identities.items():
            require(sha(path) == identity, 'artifact changed while composing: ' + str(path))


def _full_functional(reader, manifest, binding, binding_ref, score):
    original_ref = manifest['full_functional_result']
    original = reader.doc(original_ref)
    registered_ref = manifest.get('registered_functional_result', original_ref)
    registered = reader.doc(registered_ref)
    if registered_ref['sha256'] != original_ref['sha256']:
        require(reader.path(registered['source_full_functional_result']) == reader.path(original_ref),
                'registered F report must retain the actual original result')
        for key in ('case_results', 'binding_sha256', 'format'):
            require(registered.get(key) == original.get(key), 'registry attachment changed original F: ' + key)
        if 'cases' in original:
            require(registered.get('cases') == original['cases'], 'registry attachment changed original F cases')
    require(original.get('format') == 'chip-direct-netlist-full-functional-v1'
            and original.get('binding_sha256') == binding_ref['sha256'],
            'full functional result belongs to another actual compiled netlist')
    ids = manifest['expected_functional_case_ids']
    registry = reader.doc(manifest['functional_workload_evidence'])
    score.functional_workload_evidence_from_report(registered, registry, ids,
            manifest['functional_workload_evidence']['sha256'])
    require(set(original.get('case_results', {})) == set(ids), 'full F case result denominator differs')
    cases = {row['name']: row for row in registered['cases']}
    registry_cases = {row['functional_case_id']: row for row in registry['cases']}
    for name in ids:
        raw = original['case_results'][name]
        require(all(cases[name].get(k) == v for k, v in raw.items())
                and raw.get('passed') is True
                and raw.get('samples', raw.get('cycles')) == registry_cases[name]['samples'],
                'partial or inconsistent functional case: ' + name)
    fields = {'format': 'chip-ppa-functional-binding-v2',
              'design_sha256': binding['hardware_graph']['sha256'],
              'hardware_graph_sha256': binding['hardware_graph']['sha256'],
              'hardware_graph_format': 'json',
              'functional_sim_sha256': binding['functional_simulation']['sha256'],
              'hardware_sim_binding_sha256': binding_ref['sha256'],
              'functional_compile_receipt_sha256': binding['compiler_receipt']['sha256'],
              'functional_model_sha256': binding['compiled_model']['sha256']}
    score.validate_functional_binding(fields)
    return original, registered, registry, fields


def _ad_owner(reader, manifest, intake, binding, fields, plan, score):
    raw = reader.doc(manifest['ad_metrics'])
    config = reader.doc(manifest['ad_config'])
    engine_ref = manifest['ad_engine']
    engine_path = reader.path(engine_ref)
    for name, field in (('netlist_intake.py', 'intake_engine_sha256'),
                        ('structural_verilog.py', 'grammar_sha256')):
        reader.path({'path': str(engine_path.parent / name), 'sha256': intake[field]})
    engine = reader.module(engine_ref, '_direct_scoring_ad')
    expected_context = engine.context_document(config)
    require(raw.get('status') == 'measured' and raw.get('mapping_executed') is False
            and raw.get('input_stage') == 'submitted_fixed_library_gate_netlist',
            'successful direct-submitted-netlist AD is required')
    require(raw.get('context_document') == expected_context
            and raw.get('context_id') == score.canonical_sha256(expected_context),
            'AD context differs from its actual engine/configuration')
    require(raw.get('measurement_id') == score.canonical_sha256(
        {k: v for k, v in raw.items() if k != 'measurement_id'}), 'AD receipt identity mismatch')
    for key, expected in {
        'intake_result_sha256': manifest['intake']['sha256'],
        'hardware_graph_sha256': intake['hardware_graph_sha256'],
        'mapped_json_sha256': intake['hardware_graph_sha256'],
        'mapped_netlist_sha256': intake['physical_netlist_sha256'],
        'functional_netlist_sha256': intake['functional_netlist_sha256'],
        'initial_state_sha256': intake['initial_state_sha256'],
        'functional_model_sha256': binding['fixed_cell_model_sha256'],
        'library_sha256': binding['library_sha256'],
    }.items():
        require(raw.get(key) == expected, 'AD graph/model differs from actual F: ' + key)
    require(raw['library_sha256'] == plan['library_sha256'] == config['liberty']['sha256']
            and score.canonical_sha256(config['constraints']) == plan['constraints_sha256']
            and raw.get('constraints') == config['constraints'], 'AD/P technology or constraints differ')
    require(raw.get('stage') == 'post_synthesis' and raw.get('area_unit') == 'um^2'
            and raw.get('delay_unit') == 'ns', 'unexpected actual AD units/stage')
    for ref in raw['artifacts'].values():
        reader.path(ref)
    require(raw['artifacts']['mapped.json']['sha256'] == intake['hardware_graph_sha256']
            and raw['artifacts']['mapped.v']['sha256'] == intake['physical_netlist_sha256'],
            'native AD did not use the actual accepted graph')
    owner = {k: v for k, v in fields.items() if k != 'format'}
    owner.update(mapped_netlist_sha256=raw['mapped_netlist_sha256'],
                 mapped_json_sha256=raw['mapped_json_sha256'],
                 ad_metric_sha256=manifest['ad_metrics']['sha256'],
                 ad_context_id=raw['context_id'], ad_measurement_id=raw['measurement_id'],
                 ad_library_sha256=raw['library_sha256'],
                 ad_constraints_sha256=plan['constraints_sha256'],
                 ad_config_sha256=manifest['ad_config']['sha256'],
                 ad_engine_sha256=engine_ref['sha256'])
    return raw, owner


def verify_typed_case_input(reader, case, provenance, binding_ref, input_validator_ref,
                            input_checker, config, stimulus_ref=None):
    """One exact input-proof path shared by production preflight/composition."""
    require(provenance['cycle_runtime']['sha256'] == CYCLE_SHA,
            'typed case requires the actual frozen typed cycle producer')
    for key in ('interface', 'transport_profile', 'gold', 'cycle_runtime'):
        reader.path(provenance[key])
    require(config['direct_netlist_runtime']['typed_input_validator'] == input_validator_ref
            and config['direct_netlist_runtime']['cycle_runtime'] == provenance['cycle_runtime']
            and config['direct_netlist_runtime']['typed_transport_profile'] == provenance['transport_profile'],
            'typed checker/producer differ from fixed measurement context')
    proof = input_checker.verify_typed_input(case['execution'], binding_ref,
            provenance['interface'], case['original_stimulus'] if stimulus_ref is None else stimulus_ref,
            provenance['transport_profile'],
            provenance['cycle_runtime'])
    return proof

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


def power_binding_ref(case):
    """The compilation binding whose model produced a power case's own waveform."""
    pm = case.get('power_model')
    require(type(pm) is dict and type(pm.get('power_binding')) is dict,
            'power-only initial-state provenance required')
    return pm['power_binding']


def consumed_stimulus_ref(case):
    """The exact stimulus rowfile the power execution consumed (power stimulus unless F reused)."""
    stim = case.get('power_stimulus')
    require(type(stim) is dict and type(stim.get('consumed_stimulus')) is dict,
            'power-only stimulus provenance required')
    return stim['consumed_stimulus']


def _power_model(reader, case, binding, binding_ref, config, binder):
    """Re-derive both public power-only determinizations with the pinned rule modules."""
    pm, stim = case.get('power_model'), case.get('power_stimulus')
    require(type(pm) is dict and type(stim) is dict, 'power-only initial-state provenance required')
    support = config['direct_netlist_runtime']
    rule_ref, stim_ref = support.get('power_init'), support.get('power_stimulus')
    require(type(rule_ref) is dict and rule_ref.get('sha256') == POWER_INIT_SHA and pm.get('rule_module') == rule_ref
            and type(stim_ref) is dict and stim_ref.get('sha256') == POWER_STIMULUS_SHA
            and stim.get('rule_module') == stim_ref, 'pinned power-only initial-state rule modules required')
    rule = reader.module(rule_ref, '_direct_scoring_power_init', POWER_INIT_SHA)
    srule = reader.module(stim_ref, '_direct_scoring_power_stimulus', POWER_STIMULUS_SHA)
    require(getattr(rule, 'RULE', None) == POWER_INIT_RULE and getattr(srule, 'RULE', None) == POWER_STIMULUS_RULE,
            'unexpected power-only initial-state rule')
    expected = rule.verify(reader.path(binding['functional_simulation']), reader.path(config['simulation_model']),
            reader.path(pm['power_view']), reader.path(pm['power_cells']), reader.path(pm['power_initial_state']),
            fill='0', catalog_path=reader.path(config['model_contract']))
    state = reader.doc(pm['power_initial_state'])
    require(state == expected
            and expected.get('scoring_rule_view') is True and expected.get('fill') == '0'
            and expected.get('functional_view_sha256') == binding['functional_simulation']['sha256']
            and expected.get('power_view_sha256') == pm['power_view']['sha256']
            and expected.get('official_model_sha256') == binding['fixed_cell_model_sha256']
            and expected.get('external_storage_determinized_bits') == 0,
            'power view is not the public x->0 determinization of the accepted F view')
    profile = reader.doc(support['typed_transport_profile'])
    warm_ref = support['power_warmup']
    warm = reader.module(warm_ref, '_scoring_complete_pin_warmup', warm_ref['sha256'])
    wm = case['power_warmup']
    require(wm['rule_module'] == warm_ref, 'power warmup rule differs from fixed configuration')
    wreceipt = reader.doc(wm['receipt'])
    fcase = reader.doc(case['functional_power_case'])
    falign = reader.doc(fcase['alignment'])
    require(fcase['original_stimulus'] == case['original_stimulus']
            and wreceipt['target_gold']['sha256'] == falign['reference_sha256'],
            'power warmup target differs from complete F case')
    power_bytes, sreceipt, gold_bytes, expected_warmup = warm.prepare(config, profile, srule,
            case['original_stimulus'], wreceipt['target_gold'], falign['samples'], falign['oracle_defined_bits'])
    require(wreceipt == expected_warmup, 'power warmup receipt differs from its fixed complete pin sequence')
    require(reader.path(stim['stimulus']).read_bytes() == power_bytes and reader.doc(stim['receipt']) == sreceipt
            and sreceipt.get('functional_stimulus_sha256') == wreceipt['combined_original_sha256']
            and sreceipt.get('power_stimulus_sha256') == stim['stimulus']['sha256'],
            'power stimulus is not the public boundary-storage x->0 derivation of the fixed stimulus')
    reused = pm.get('reused_functional_compilation')
    require(type(reused) is bool and reused == (expected['determinized_state_instances'] == 0),
            'power compilation reuse must match a no-op determinization')
    reused_capture = stim.get('reused_functional_capture')
    require(type(reused_capture) is bool
            and reused_capture == (reused and sreceipt['external_storage_determinized_bits'] == 0 and wreceipt['prefix_rows'] == 0),
            'F capture reuse requires both power-only rules to be no-ops')
    consumed = stim['stimulus'] if not reused_capture else case['original_stimulus']
    require(stim.get('consumed_stimulus') == consumed, 'power execution consumed another stimulus')
    if reused:
        require(pm.get('power_binding') == binding_ref, 'no-op determinization must reuse the verified F compilation')
        power_binding = binding
    else:
        power_binding = reader.doc(pm['power_binding'])
        require(power_binding.get('format') == 'chip-submitted-netlist-functional-binding-v1'
                and power_binding.get('mapping_executed') is False
                and power_binding.get('role') == POWER_BINDING_ROLE
                and power_binding.get('power_initial_state_rule') == POWER_INIT_RULE
                and power_binding.get('functional_binding') == binding_ref
                and power_binding.get('functional_view') == binding['functional_simulation']
                and power_binding.get('functional_simulation') == pm['power_view']
                and power_binding.get('power_initial_state') == pm['power_initial_state']
                and power_binding.get('power_cells') == pm['power_cells']
                and all(power_binding.get(key) == binding.get(key) for key in (
                    'intake_receipt', 'hardware_graph', 'physical_netlist', 'initial_state',
                    'library_sha256', 'fixed_cell_model_sha256', 'submitted_netlist_sha256')),
                'power binding is not the power-only view of this accepted F compilation')
        compilation = reader.doc(power_binding['compiler_receipt'])
        require(compilation.get('format') == 'chip-direct-netlist-functional-compile-v1',
                'actual power-only compilation receipt required')
        verify_compile_relation(reader.doc(binding['compiler_receipt']), compilation,
                                binding['functional_simulation'], pm['power_view'], binder, pm['power_cells'])
        steps = [binder.check_step(step, ordinal)
                 for ordinal, step in enumerate(compilation.get('steps', [compilation]))]
        consumed_inputs = {item['sha256'] for step in steps for item in step['inputs']}
        require(pm['power_cells']['sha256'] in consumed_inputs and pm['power_view']['sha256'] in consumed_inputs and binding['fixed_cell_model_sha256'] in consumed_inputs
                and binding['functional_simulation']['sha256'] not in consumed_inputs,
                'power-only compilation must consume exactly the power view and fixed cells')
        model = reader.path(power_binding['compiled_model'])
        out = power_binding['compiled_model'].get('argv_path')
        require(type(compilation.get('model')) is dict
                and compilation['model'].get('sha256') == power_binding['compiled_model']['sha256']
                and Path(compilation['model']['path']).resolve() == model
                and any(step['argv'][i] == '-o' and i + 1 < len(step['argv']) and step['argv'][i + 1] == out
                        for step in steps for i in range(len(step['argv']))),
                'power-only compiled model is not the actual compiler output')
        require(model != reader.path(binding['compiled_model'])
                and power_binding['compiled_model']['sha256'] != binding['compiled_model']['sha256']
                and reader.path(power_binding['compiler_receipt']) != reader.path(binding['compiler_receipt']),
                'power-only model must be a separate actual compilation')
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
    return power_binding, summary, stimulus_summary, reused_capture, pm['power_binding'], consumed, (warm, wreceipt, gold_bytes)


def _power_case(reader, item, planned, fcase, full_f, registry, binding, manifest,
                intake, owner, config, score, core, input_checker, measured_plan_ref,
                registered_cases, binder):
    native = reader.doc(item['native_metrics'])
    case = reader.doc(item['case_record'])
    cid, fid = planned['id'], planned['functional_case_id']
    require(case.get('format') == 'chip-direct-netlist-power-case-v1'
            and case.get('power_case_id') == cid and case.get('functional_case_id') == fid,
            'actual power case identity differs from fixed plan')
    execution = reader.doc(case['execution'])
    alignment = reader.doc(case['alignment'])
    power_binding, power_state, power_stimulus, reused_capture, power_ref, consumed, warm_info = _power_model(
            reader, case, binding, manifest['functional_binding'], config, binder)
    require(execution.get('format') == 'chip-direct-netlist-cycle-execution-v1'
            and execution.get('exit_code') == 0 and execution.get('timed_out') is False
            and execution.get('cleanup_errors') == []
            and execution.get('no_state_initialization') is True, 'incomplete or invalid own-case execution')
    for key in ('compiled_model', 'compile_receipt'):
        target = 'compiler_receipt' if key == 'compile_receipt' else key
        require(reader.path(execution[key]) == reader.path(power_binding[target]),
                'own power waveform belongs to another actual compilation')
    warm, wreceipt, warm_gold = warm_info
    actual_window = warm.actual_window(planned['window'], wreceipt)
    warm_proof = warm.replay_comparison(config, wreceipt, warm_gold, execution, alignment)
    record = full_f['case_results'][fid]
    require(alignment.get('functional_case_id') == fid
            and alignment.get('case_result') == record
            and alignment.get('original_function_executed_unmodified') is True
            and reader.path(alignment['observed']) == reader.path(execution['output']),
            'own power output differs from actual full F comparison')
    require(execution['stimulus'].get('original_sha256') == consumed['sha256']
            and Path(execution['stimulus'].get('original_path', '')).resolve() == reader.path(consumed),
            'power execution consumed another stimulus')
    if reused_capture:
        source = reader.doc(case['functional_power_case'])
        require(source.get('execution') == case['execution'] and source.get('alignment') == case['alignment'],
                'F capture reuse must keep the exact F execution and alignment')
    else:
        comparison = alignment.get('power_replay_comparison')
        require(type(comparison) is dict and comparison.get('passed') is True
                and comparison.get('output_sha256') == execution['output']['sha256']
                and comparison.get('samples') == wreceipt['total_rows']
                and comparison.get('oracle_defined_bits') == wreceipt['total_known_bits']
                and comparison.get('comparator_sha256') == registry['oracle_comparator_sha256']
                and comparison.get('reference_sha256') == wreceipt['combined_gold_sha256'],
                'power-only replay was not checked against the complete oracle-defined gold')
        require(execution['stimulus'].get('original_sha256') == consumed['sha256']
                and Path(execution['stimulus'].get('original_path', '')).resolve() == reader.path(consumed),
                'power execution consumed another stimulus')
    details = registered_cases[fid]
    transport = details.get('comparison_transport', alignment)
    for key in ('cycle_exact', 'original_function_executed_unmodified'):
        require(transport.get(key) is True, 'power comparison was not the original cycle-exact comparator')
    gold_sha = details.get('gold_sha256', alignment.get('reference_sha256'))
    complete = details.get('full_case_completed', alignment.get('native_full_case_completed'))
    require(complete is True and gold_sha == fcase['oracle_gold_sha256']
            and transport.get('comparator_sha256') == registry['oracle_comparator_sha256'],
            'actual comparison differs from independent reference gold/comparator')
    require(transport.get('samples') == record.get('samples', record.get('cycles')) == fcase['samples'] == wreceipt['target_rows']
            and alignment.get('samples') == execution.get('original_complete_input_rows') == wreceipt['total_rows']
            and transport.get('oracle_defined_bits') == transport.get('defined_bits_compared')
            == fcase['oracle_defined_bits'] == wreceipt['target_known_bits'], 'power comparison is incomplete')
    provenance = item['input_provenance']
    require(provenance['gold']['sha256'] == fcase['oracle_gold_sha256'],
            'input proof did not decode the independently graded reference trace')
    proof = verify_typed_case_input(reader, case, provenance, power_ref,
            manifest['input_validator'], input_checker, config, stimulus_ref=consumed)
    reader.path(execution['stimulus'])
    require(proof.get('qualified') is True and proof.get('rows') == wreceipt['total_rows']
            and proof.get('four_state_input_preserved') is True
            and proof.get('original_stimulus') == consumed,
            'actual complete typed four-state input proof is missing')
    reader.path(case['original_stimulus'])
    require(case['original_stimulus']['sha256'] == planned['stimulus_sha256']
            and case['window_exact'] == planned['window']
            and case['testcase_manifest_sha256'] == measured_plan_ref['sha256'],
            'actual case uses another fixed power workload')
    if execution.get('capture_end_fs') is not None:
        from decimal import Decimal
        require(Decimal(actual_window['end_tick']) * Decimal(str(actual_window['time_unit_s']))
                <= Decimal(execution['capture_end_fs']) * Decimal('1e-15'),
                'fixed window exceeds actual dump-only observer end')
    vcd = reader.path(execution['vcd'])
    require(case['scope'] == execution['vcd']['scope'] == native.get('scope'),
            'power scope differs from the actual producer')
    for key, expected in {
        'format': 'chip-power-metrics-v1', 'status': 'ok', 'method': METHOD,
        'mapping_executed': False, 'power_case_id': cid, 'functional_case_id': fid,
        'fixed_power_plan_sha256': measured_plan_ref['sha256'],
        'testcase_manifest_sha256': measured_plan_ref['sha256'],
        'functional_binding_sha256': manifest['functional_binding']['sha256'],
        'full_functional_result_sha256': manifest['full_functional_result']['sha256'],
        'actual_case_record_sha256': item['case_record']['sha256'],
        'intake_result_sha256': manifest['intake']['sha256'],
        'hardware_graph_sha256': intake['hardware_graph_sha256'],
        'initial_state_sha256': intake['initial_state_sha256'],
        'fixed_cell_model_sha256': binding['fixed_cell_model_sha256'],
        'simulation_model_sha256': binding['fixed_cell_model_sha256'],
        'functional_model_sha256': binding['compiled_model']['sha256'],
        'power_simulation_model_sha256': power_binding['compiled_model']['sha256'],
        'power_initial_state': power_state, 'power_stimulus': power_stimulus,
        'core_sha256': CORE_SHA, 'measurement_code_sha256': CORE_SHA,
        'sta_payload_sha256': PAYLOAD_SHA, 'window_exact': actual_window,
        'target_window_exact': planned['window'], 'power_warmup': wreceipt, 'power_warmup_validation': warm_proof,
        'stimulus_sha256': planned['stimulus_sha256'],
        'replay_driver_sha256': case['replay_driver_sha256'],
        'direct_power_adapter_sha256': POWER_SHA,
    }.items():
        require(native.get(key) == expected, 'native P receipt differs: ' + key)
    require(native.get('measurement_id') == score.canonical_sha256(
        {k: v for k, v in native.items() if k != 'measurement_id'}), 'native P identity mismatch')
    require(native['bindings']['config'] == manifest['power_config']['sha256']
            and native['bindings']['netlist'] == owner['mapped_netlist_sha256']
            and native['bindings']['vcd'] == execution['vcd']['sha256'],
            'native P consumed a different configuration, graph, or waveform')
    native_manifest = reader.doc(item['native_manifest'])
    reader.path(item['sta_header'])
    require(native['bindings']['manifest'] == item['native_manifest']['sha256']
            and native['executed_header_sha256'] == item['sta_header']['sha256'],
            'actual native measurement manifest/header changed')
    for key, expected in {
        'format': 'chip-power-test-manifest-v1', 'case_ids': [cid],
        'netlist_sha256': owner['mapped_netlist_sha256'],
        'vcd_sha256': execution['vcd']['sha256'],
        'testcase_manifest_sha256': measured_plan_ref['sha256'],
        'actual_transport_stimulus_sha256': execution['stimulus']['sha256'],
        'stimulus_sha256': planned['stimulus_sha256'], 'window_exact': actual_window,
        'target_window_exact': planned['window'], 'power_warmup': wreceipt, 'power_warmup_validation': warm_proof,
        'compiled_simulation_model_sha256': power_binding['compiled_model']['sha256'],
        'power_simulation_model_sha256': power_binding['compiled_model']['sha256'],
        'functional_compiled_model_sha256': binding['compiled_model']['sha256'],
        'power_initial_state': power_state, 'power_stimulus': power_stimulus,
        'initial_state_sha256': intake['initial_state_sha256'],
        'functional_binding_sha256': manifest['functional_binding']['sha256'],
        'mapping_executed': False,
    }.items():
        require(native_manifest.get(key) == expected, 'actual native manifest differs: ' + key)
    require(any(ref['sha256'] == native['direct_power_adapter_sha256']
                for ref in config['pinned_files']), 'executed power adapter absent from fixed context')
    artifacts = item['activity_artifacts']
    audit = core.verify_activity_consumption_result(native,
            activity_path=reader.path(artifacts['independent_vcd_activity']),
            pins_path=reader.path(artifacts['physical_pin_inventory']),
            annotation_path=reader.path(artifacts['annotation_snapshot']),
            consumed_path=reader.path(artifacts['consumed_activity']),
            expected_payload_sha256=PAYLOAD_SHA)
    require(audit['qualified'] is True, 'unqualified physical-pin activity')
    window_sha, duration = score.window_identity(planned['window'])
    score._close(native['vcd']['duration_ns'] * 1e-9, duration, 'actual native P window duration')
    for key in ('internal_w', 'switching_w', 'leakage_w', 'total_w'):
        score._number(native['power'][key], 'actual native ' + key)
    validation = dict(format='chip-ppa-power-oracle-validation-v1', kind='oracle_reference_defined',
        full_case_completed=complete, passed=record['passed'],
        cycle_exact=transport['cycle_exact'], functional_case_id=fid,
        canonical_stimulus_sha256=fcase['canonical_stimulus_sha256'],
        canonical_stimulus_policy_sha256=registry['canonical_stimulus_policy_sha256'],
        reference_sha256=gold_sha, samples=transport['samples'],
        oracle_defined_bits=transport['oracle_defined_bits'],
        comparator_sha256=transport['comparator_sha256'],
        output_trace_sha256=execution['output']['sha256'],
        driver_request_sha256=item['case_record']['sha256'], replay_sha256=case['execution']['sha256'],
        vcd_sha256=execution['vcd']['sha256'], mapped_netlist_sha256=owner['mapped_netlist_sha256'])
    return dict(id=cid, energy_j=native['power']['total_w'] * duration, duration_s=duration,
        vcd_sha256=execution['vcd']['sha256'], measurement_id=native['measurement_id'],
        stimulus_sha256=planned['stimulus_sha256'], window_sha256=window_sha,
        mapped_netlist_sha256=owner['mapped_netlist_sha256'], ad_metric_sha256=owner['ad_metric_sha256'],
        native_metric_sha256=item['native_metrics']['sha256'], oracle_output_validation=validation,
        actual_complete_input_proof=proof, power_initial_state=power_state,
        power_stimulus=power_stimulus,
        power_simulation_model_sha256=power_binding['compiled_model']['sha256'])


def compose(manifest_path, output_path, *, reference=False):
    """Compose all fixed cases, then validate with the unchanged product-v5 scorer."""
    manifest_path, output = Path(manifest_path).resolve(strict=True), Path(output_path).absolute()
    require(not output.exists(), 'do not overwrite original measurements or prior compositions')
    reader = Reader()
    manifest = reader.doc({'path': str(manifest_path), 'sha256': sha(manifest_path)})
    require(manifest.get('format') == 'chip-direct-netlist-typed-cycle-scoring-inputs-v1', 'invalid private composition manifest')
    score = reader.module(manifest['scorer'], '_direct_product_v5', SCORER_SHA)
    binder = reader.module(manifest['binding_validator'], '_direct_actual_binding', BINDER_SHA)
    core = reader.module(manifest['power_core'], '_direct_native_power_observer', CORE_SHA)
    inputs = reader.module(manifest['input_validator'], '_direct_actual_input', INPUT_SHA)
    intake, binding = reader.doc(manifest['intake']), reader.doc(manifest['functional_binding'])
    require(reader.path(binding['intake_receipt']) == reader.path(manifest['intake']),
            'actual compilation is bound to another accepted submission')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.direct-bind-') as tmp:
        rebound = binder.bind(reader.path(manifest['intake']), reader.path(binding['compiler_receipt']),
                              Path(tmp) / 'binding.json')
        require(rebound['binding_sha256'] == manifest['functional_binding']['sha256'],
                'actual netlist/compiler binding does not reproduce')
    full_f, registered, registry, fields = _full_functional(reader, manifest, binding,
            manifest['functional_binding'], score)
    plan = reader.doc(manifest['power_plan'])
    planned, workload_sha = score.validate_power_plan(plan)
    linked = score.validate_power_functional_plan(plan, registry, manifest['expected_functional_case_ids'])
    config = reader.doc(manifest['power_config'])
    context = plan['direct_measurement_context']
    require(plan['power_context_id'] == score.canonical_sha256(context)
            and context.get('format') == 'chip-direct-netlist-power-context-v1'
            and context.get('method') == METHOD
            and context.get('scorer_sha256') == SCORER_SHA
            and context.get('power_config_sha256') == manifest['power_config']['sha256']
            and context.get('library_sha256') == config['liberty']['sha256'] == plan['library_sha256']
            and context.get('constraints_sha256') == score.canonical_sha256(config['constraints'])
                == plan['constraints_sha256']
            and context.get('fixed_cell_model_sha256') == config['simulation_model']['sha256']
                == binding['fixed_cell_model_sha256']
            and context.get('sta_payload_sha256') == config['sta_payload']['sha256'] == PAYLOAD_SHA
            and context.get('direct_runtime_sha256')
                == {k: v['sha256'] for k, v in config['direct_netlist_runtime'].items()},
            'power context does not bind the actual fixed direct measurement')
    source_plan = reader.doc(plan['source_plan'])
    require(all(plan.get(k) == v for k, v in source_plan.items() if k != 'power_context_id'),
            'new context changed original fixed workloads')
    for ref in config['pinned_files'] + list(config['direct_netlist_runtime'].values()):
        reader.path(ref)
    require(config['direct_netlist_runtime']['direct_ad']['sha256'] == manifest['ad_engine']['sha256'],
            'power and AD use different timing implementations')
    raw_ad, owner = _ad_owner(reader, manifest, intake, binding, fields, plan, score)
    items = manifest['power_cases']
    require(type(items) is list and len(items) == len(planned)
            and len({x['id'] for x in items}) == len(items)
            and {x['id'] for x in items} == set(planned),
            'all fixed power cases are required; no partial aggregation')
    measured_plan_ref = manifest.get('measurement_power_plan', manifest['power_plan'])
    measured_plan = reader.doc(measured_plan_ref)
    if measured_plan_ref['sha256'] != manifest['power_plan']['sha256']:
        require(measured_plan_ref['sha256'] == plan['source_plan']['sha256'],
                'existing measurements must bind the retained source plan')
        require(all(plan.get(k) == v for k, v in measured_plan.items() if k != 'power_context_id'),
                'existing measurement workload differs from the new context')
    registered_cases = {row['name']: row for row in registered['cases']}
    rows = [_power_case(reader, item, planned[item['id']], linked[item['id']], full_f,
            registry, binding, manifest, intake, owner, config, score, core, inputs,
            measured_plan_ref, registered_cases, binder) for item in items]
    evidence = dict(owner, format='chip-ppa-power-evidence-v1', default_activity_used=False, cases=rows)
    score.validate_power_functional_evidence(plan, evidence, registry, manifest['expected_functional_case_ids'])
    summary = score.reduce_power_evidence(plan, evidence, owner)
    result = dict(raw_ad)
    result.update(owner)
    result.update(format='chip-ppa-metrics-v2', status='measured', power_status='measured',
        power_quality='actual_mapped_gate_vcd', power_unit='W', power=summary['power_w'],
        power_context_id=plan['power_context_id'], constraints_sha256=plan['constraints_sha256'],
        library_sha256=plan['library_sha256'], workload_sha256=workload_sha,
        power_evidence=evidence, power_measurement_ids=summary['measurement_ids'],
        power_energy_j=summary['energy_j'], power_duration_s=summary['duration_s'],
        power_case_count=summary['case_count'], configuration_id=plan['configuration_id'],
        functional_workload_evidence_sha256=manifest['functional_workload_evidence']['sha256'],
        functional_workload_sha256=score.canonical_sha256(registry),
        actual_measurement_power_plan=measured_plan_ref,
        context_only_migration=measured_plan_ref['sha256'] != manifest['power_plan']['sha256'],
        composition_manifest_sha256=sha(manifest_path), composition_code_sha256=sha(__file__),
        mapping_executed=False, composition_scope='Read-only original typed-cycle receipts; unchanged product-v5 reducer.')
    result.pop('measurement_id', None)
    result['measurement_id'] = score.canonical_sha256(result)
    score.validate_metrics(result, fields, plan, reference=reference,
            functional_workload_evidence=registry,
            expected_functional_case_ids=manifest['expected_functional_case_ids'])
    reader.unchanged()
    with output.open('x') as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--reference', action='store_true')
    args = parser.parse_args()
    value = compose(args.manifest, args.output, reference=args.reference)
    print(json.dumps({key: value[key] for key in ('status', 'power', 'area', 'delay', 'measurement_id')}))
