"""Private, read-only adapter from actual original-event receipts to product v5.

The manifest is written by the trusted verifier, never read from submission.
No synthesis, mapping, compilation, simulation, STA, or scoring formula lives
here. Missing/partial evidence raises an infrastructure error; it is not zero.
F and each power waveform bind the same accepted physical graph and native
cells. P has a separate, reverified measurement-only initialization compilation.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile

COMPARISON_TRANSPORT_SHA = 'a7171db9db27fecec75c84c068443a0252272f7cebf6331470b2828ba77e16e6'
SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
# Numerical rules remain SCORER_SHA; this adapter also accepts verified netlist provenance.
VALIDATOR_SHA = '89c1e1eb67bcf3ae8c5c73c0ec00ea45a567ba434688f16c0772c189e56e942f'
BINDER_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
CORE_SHA = 'f427d6df5f5288624469066c18111fad11ccb143cef6dbe9dc5c338f28983d54'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
INPUT_SHA = 'c7e415a0ab89f273b71572ed032a26c241122afb352965afa968d30253ee7bde'
EVENT_POWER_SHA = 'ce63ffe693310388b998587a026d08ec52eef2856cae9d3af0ee6e4cd54617ac'
AD_REUSE_SHA = '0ab0076928ff855aa75f831a398f48c4b2dec11a0bc34397e81845dac2ec0156'
SENSITIVITY_SHA = 'af2da2772a68274c22849b25ef0f909be4e301e1dfa61f3e283392f9595172a9'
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
    reused = raw.get('format') == 'chip-direct-netlist-AD-dependency-reuse-v1'
    if reused:
        reuse = reader.module(manifest['ad_reuse_validator'], '_checked_AD_reuse', AD_REUSE_SHA)
        raw = reuse.verify(manifest['ad_metrics'], reader.path(manifest['ad_config']), reader.path(manifest['intake']),
            timing=engine, engine_path=engine_path)
    require(raw.get('status') == ('dependency_reused' if reused else 'measured') and raw.get('mapping_executed') is False
            and raw.get('input_stage') == 'submitted_fixed_library_gate_netlist',
            'successful direct-submitted-netlist AD is required')
    require(raw.get('context_document') == expected_context
            and raw.get('context_id') == score.canonical_sha256(expected_context),
            'AD context differs from its actual engine/configuration')
    if not reused:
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


def _power_case(reader, item, planned, fcase, full_f, registry, binding, manifest,
                intake, owner, config, score, core, input_checker, measured_plan_ref,
                registered_cases, power_binding, power_state):
    native = reader.doc(item['native_metrics'])
    case = reader.doc(item['case_record'])
    cid, fid = planned['id'], planned['functional_case_id']
    require(case.get('format') == 'chip-direct-netlist-event-power-case-v1'
            and case.get('power_case_id') == cid and case.get('functional_case_id') == fid,
            'actual power case identity differs from fixed plan')
    execution = reader.doc(case['execution'])
    alignment = reader.doc(case['alignment'])
    require(execution.get('format') == 'chip-direct-netlist-event-execution-v1'
            and execution.get('exit_code') == 0 and execution.get('timed_out') is False
            and execution.get('cleanup_errors') == []
            and execution.get('no_state_initialization') is True
            and execution.get('inputs_unchanged') is True
            and execution.get('completed_original_events') is True,
            'incomplete or invalid own-case execution')
    for key in ('compiled_model', 'compile_receipt'):
        target = 'compiler_receipt' if key == 'compile_receipt' else key
        require(reader.path(execution[key]) == reader.path(power_binding[target]),
                'own power waveform belongs to another actual power-capture compilation')
    record = full_f['case_results'][fid]
    require(alignment.get('functional_case_id') == fid
            and alignment.get('case_result') == record
            and alignment.get('original_function_executed_unmodified') is True
            and reader.path(alignment['observed']) == reader.path(execution['output']),
            'own power output differs from actual full F comparison')
    provenance = case['input_provenance']
    if 'input_provenance' in item:
        require(item['input_provenance'] == provenance,
                'composition provenance differs from the actual event case')
    details = registered_cases[fid]
    transport = details.get('comparison_transport', alignment)
    for key in ('cycle_exact', 'original_function_executed_unmodified'):
        require(transport.get(key) is True, 'power comparison was not the original cycle-exact comparator')
    gold_sha = details.get('gold_sha256', provenance['gold']['sha256'])
    complete = details.get('full_case_completed', execution.get('completed_original_events'))
    require(complete is True and gold_sha == fcase['oracle_gold_sha256']
            and transport.get('comparator_sha256') == registry['oracle_comparator_sha256'],
            'actual comparison differs from independent reference gold/comparator')
    require(transport.get('samples') == alignment.get('samples') == record.get('samples', record.get('cycles'))
            == execution.get('original_complete_sample_count') == fcase['samples']
            and transport.get('oracle_defined_bits') == transport.get('defined_bits_compared')
            == fcase['oracle_defined_bits'], 'power comparison is incomplete')
    require(provenance['gold']['sha256'] == fcase['oracle_gold_sha256'],
            'input proof did not decode the independently graded reference trace')
    if provenance.get('format')=='chip-static-firstD-raw-event-provenance-v1':
        for key in ('interface','gold','original_case','event_runtime','comparator','codec','codec_dependency','model_profile','original_registry','original_stimulus'):reader.path(provenance[key])
        require(provenance['original_registry']['sha256']==full_f.get('corpus_sha256'),'actual original raw-source corpus differs')
    else:
        for key in ('interface', 'gold', 'original_case', 'event_runtime', 'event_alignment', 'comparator'):
            reader.path(provenance[key])
        for name, identity in provenance['dependency_sha256'].items():
            require(Path(name).name == name, 'invalid original comparator dependency name')
            reader.path({'path': str(Path(provenance['comparator']['path']).parent / name),
                         'sha256': identity})
    proof = input_checker.verify_event_input(case['execution'], manifest['power_binding'], provenance)
    for key in ('stimulus', 'normalized_source_events', 'output', 'plugin'):
        reader.path(execution[key])
    require(proof.get('qualified') is True and proof.get('samples') == fcase['samples']
            and proof.get('functional_case_id') == fid
            and proof.get('oracle_defined_bits') == fcase['oracle_defined_bits']
            and proof.get('events') == execution.get('original_complete_event_count')
            and proof.get('same_tick_order_checked') is True,
            'actual complete original event input/output proof is missing')
    reader.path(case['original_stimulus'])
    require(case['original_stimulus']['sha256'] == planned['stimulus_sha256']
            and case['window_exact'] == planned['window']
            and case['testcase_manifest_sha256'] == measured_plan_ref['sha256'],
            'actual case uses another fixed power workload')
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
        'core_sha256': CORE_SHA, 'measurement_code_sha256': CORE_SHA,
        'sta_payload_sha256': PAYLOAD_SHA, 'window_exact': planned['window'],
        'stimulus_sha256': planned['stimulus_sha256'],
        'replay_driver_sha256': case['replay_driver_sha256'],
        'direct_power_adapter_sha256': EVENT_POWER_SHA,
        'actual_producer_format': 'chip-direct-netlist-event-execution-v1',
        'power_binding_sha256': manifest['power_binding']['sha256'],
        'power_simulation_model_sha256': power_binding['compiled_model']['sha256'],
        'power_initial_state': power_state,
    }.items():
        require(native.get(key) == expected, 'native P receipt differs: ' + key)
    require(native.get('event_input_binding') == proof,
            'native P proof differs from the actual whole original event comparison')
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
        'stimulus_sha256': planned['stimulus_sha256'], 'window_exact': planned['window'],
        'compiled_simulation_model_sha256': power_binding['compiled_model']['sha256'],
        'initial_state_sha256': intake['initial_state_sha256'],
        'functional_binding_sha256': manifest['functional_binding']['sha256'],
        'power_binding_sha256': manifest['power_binding']['sha256'],
        'power_simulation_model_sha256': power_binding['compiled_model']['sha256'],
        'power_initial_state': power_state,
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
        actual_complete_input_proof=proof)


def registered_cases_with_comparison(reader, manifest, registered, items, registry, inputs):
    """Preserve raw rows and derive optional complete-comparison metadata in memory."""
    registered_cases = {row['name']: row for row in registered['cases']}
    comparison_evidence = []
    if 'comparison_transport' in manifest:
        comparison_helper = reader.module(manifest['comparison_transport'],
                '_static_raw_comparison_transport', COMPARISON_TRANSPORT_SHA)
        registry_cases = {row['functional_case_id']: row for row in registry['cases']}
        for item in items:
            case = reader.doc(item['case_record'])
            alignment = reader.doc(case['alignment'])
            fid = case['functional_case_id']
            transport, proof = comparison_helper.derive(reader,
                    case_ref=item['case_record'], binding_ref=manifest['power_binding'],
                    comparison_ref=alignment['capture_comparison'], registry=registry,
                    registry_case=registry_cases[fid], registered_case=registered_cases[fid],
                    input_checker=inputs)
            registered_cases[fid] = dict(registered_cases[fid], comparison_transport=transport)
            comparison_evidence.append(proof)
    return registered_cases, comparison_evidence


def compose(manifest_path, output_path, *, reference=False):
    """Compose all fixed cases, then validate with the unchanged product-v5 scorer."""
    manifest_path, output = Path(manifest_path).resolve(strict=True), Path(output_path).absolute()
    require(not output.exists(), 'do not overwrite original measurements or prior compositions')
    reader = Reader()
    manifest = reader.doc({'path': str(manifest_path), 'sha256': sha(manifest_path)})
    require(manifest.get('format') == 'chip-direct-netlist-scoring-inputs-v1', 'invalid private composition manifest')
    score = reader.module(manifest['scorer'], '_direct_product_v5', VALIDATOR_SHA)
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
    power_config = reader.doc(manifest['power_config'])
    power_runtime = power_config['direct_netlist_runtime']
    capture = reader.module(power_runtime['power_capture'], '_direct_power_only_init_capture')
    power_binding, _, power_state = capture.verify(
        manifest['power_binding'], intake_path=reader.path(manifest['intake']),
        functional_binding_ref=manifest['functional_binding'], rule_ref=power_runtime['power_init'],
        cell_model=reader.path(power_config['simulation_model']), binder=binder)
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
    require(config['direct_netlist_runtime']['event_input_validator']['sha256']
            == manifest['input_validator']['sha256'] == INPUT_SHA,
            'power and composition use different original event validators')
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
    sensitivity_checker = reader.module(manifest['sensitivity_checker'], '_native_P_sensitivity', SENSITIVITY_SHA)
    sensitivity_result = sensitivity_checker.verify(manifest['initial_state_sensitivity'],
        official_measurements=items, expected_ids=list(planned),
        full_result_ref=manifest['full_functional_result'])
    measured_plan_ref = manifest.get('measurement_power_plan', manifest['power_plan'])
    measured_plan = reader.doc(measured_plan_ref)
    if measured_plan_ref['sha256'] != manifest['power_plan']['sha256']:
        require(measured_plan_ref['sha256'] == plan['source_plan']['sha256'],
                'existing measurements must bind the retained source plan')
        require(all(plan.get(k) == v for k, v in measured_plan.items() if k != 'power_context_id'),
                'existing measurement workload differs from the new context')
    registered_cases, comparison_evidence = registered_cases_with_comparison(
        reader, manifest, registered, items, registry, inputs)
    rows = [_power_case(reader, item, planned[item['id']], linked[item['id']], full_f,
            registry, binding, manifest, intake, owner, config, score, core, inputs,
            measured_plan_ref, registered_cases, power_binding, power_state) for item in items]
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
        mapping_executed=False, composition_scope='Read-only original measurements; unchanged product-v5 reducer.',
        power_initial_state=power_state, power_binding=manifest['power_binding'],
        initial_state_sensitivity=manifest['initial_state_sensitivity'],
        initial_state_sensitivity_result=sensitivity_result,
        compilation_relation=('same_actual_compilation_for_F_and_P' if power_state['reused_functional_compilation'] else 'native_F_model_and_separate_P_only_initial_state_estimate'))
    if comparison_evidence:
        result['comparison_transport_evidence'] = comparison_evidence
        result['comparison_transport_helper'] = manifest['comparison_transport']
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
