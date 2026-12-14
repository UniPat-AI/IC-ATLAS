"""Private same-model whole-pin delay25 composition; no numerical algorithms.

The trusted verifier supplies this manifest. Every native admission is rerun
read-only by the pinned power adapter. F uses the submitted INIT_Q model; P uses a separate
compilation of the public power-only INIT x->0 view of the same accepted netlist. Controlled source qualification is not ordinary F1.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile

BASELINE_SHA = '514a4939f65938af3287249132c41c432ce5aa99a8efad1bcba5481617d4f96b'
SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
BINDER_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
CORE_SHA = 'f427d6df5f5288624469066c18111fad11ccb143cef6dbe9dc5c338f28983d54'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
METHOD = 'native-direct-submitted-netlist-own-vcd-consumed-activity-v1'
POWER_INIT_RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
POWER_STIMULUS_RULE = 'chip-power-only-storage-response-x-to-0-v1'  # clx-tpl2-B-v1
POWER_SHA = '4e5258790a51e5ec2e4ccc25df41e23fba882d56a8ef7cea1ccaa2a33b1b0c4c'
RUNTIME_SHA = 'bb70676ec3bf1870a36372154ca07d4fb5b2783c044d2f7d0fab3d1167ae1ecd'


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            digest.update(block)
    return digest.hexdigest()


class Reader:
    """Same immutable artifact reader as the frozen event composer."""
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
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def unchanged(self):
        for path, identity in self.identities.items():
            require(sha(path) == identity, 'artifact changed while composing: ' + str(path))


DIRECT_AD_SHA = '94b29e2d0f95c2e590e3c41650cdcc2a2ae34e36f8588530ae3ce844ecc2eadd'
INPUT_SHA = 'a33c4b5dcbfba0f2d4f645eada306d8e2c5c5fb5ccc1606f1068162493db7614'
REGISTRY_SHA = '9ab9d25f45886c93be70566d288a314bd3588880d6b4de9cd019d73368b45c94'
REFERENCE_QUALIFICATION_SHA = '8b927bdbed23decf5ed7622d10f7fe9ce5ba32ae1fdf679d24c3dc0606ae2bc2'


def _full_functional(helpers, reader, manifest, binding, binding_ref, score, *, reference=False):
    """Validate the real list ABI; never rewrite a portfolio as ordinary F1."""
    require(type(reference) is bool, 'explicit reference role required')
    full_ref = manifest['full_functional_result']
    full = reader.doc(full_ref)
    registry = reader.doc(manifest['functional_workload_evidence'])
    require(manifest['functional_workload_evidence']['sha256'] == REGISTRY_SHA,
            'exact independent current248 registry required')
    ids = manifest['expected_functional_case_ids']
    score.validate_functional_workload_evidence(registry, ids)
    require(type(ids) is list and len(ids) == len(set(ids)) == 125 and
            registry.get('expected_case_ids') == ids,
            'complete current248 functional denominator required')
    if reference:
        require(full_ref['sha256'] == REFERENCE_QUALIFICATION_SHA and
                full.get('format') == 'chip-source-mapped-whole-case-evidence-portfolio-v1' and
                full.get('F') is None and full.get('P') is None and full.get('reward') is None and
                full.get('source_defined_match_cases') == full.get('case_count') == 125 and
                full.get('same_model_binding') == binding_ref and
                full.get('manager_cleanup', {}).get('supervisors_remaining') == [],
                'only exact controlled source qualification may construct a reference baseline')
    else:
        require(full.get('format') == 'chip-direct-netlist-full-functional-v1' and
                full.get('status') == 'graded' and
                type(full.get('total')) is int and full['total'] == 125 and
                type(full.get('passed')) is int and full['passed'] == 125 and
                type(full.get('score')) in (int, float) and full['score'] == 1 and
                full.get('binding_sha256') == binding_ref['sha256'] and
                full.get('current_gold_origin') == 'verified_oracle_netlist' and
                full.get('current_gold_guard_sha256') == manifest['current_gold_guard']['sha256'] and
                full.get('ppa_functional_workload_evidence_sha256') == REGISTRY_SHA,
                'ordinary candidate requires actual current-netlist complete248 F1')
    rows = full.get('cases')
    require(type(rows) is list and [row.get('name') for row in rows] == ids and
            all(row.get('passed') is True and row.get('evaluated') is True for row in rows),
            'complete ordered evaluated Boolean verdicts required')
    facts = {row['functional_case_id']: row for row in registry['cases']}
    for row in rows:
        fact = facts[row['name']]
        require(type(row.get('samples')) is int and row['samples'] == fact['samples'] and
                row.get('canonical_stimulus_sha256') == fact['canonical_stimulus_sha256'] and
                row['stimulus']['sha256'] == fact['raw_stimulus_sha256'] and
                reader.path(row['compiled_model']) == reader.path(binding['compiled_model']) and
                reader.path(row['compile_receipt']) == reader.path(binding['compiler_receipt']),
                'complete row differs from input/sampling/model: ' + row['name'])
        if not reference:
            require(row.get('defined_bits') == fact['oracle_defined_bits'] and
                    row.get('oracle_gold_sha256') == fact['oracle_gold_sha256'],
                    'ordinary case did not compare every current oracle-defined bit: ' + row['name'])
    fields = {'format': 'chip-ppa-functional-binding-v2',
              'design_sha256': binding['hardware_graph']['sha256'],
              'hardware_graph_sha256': binding['hardware_graph']['sha256'],
              'hardware_graph_format': 'json',
              'functional_sim_sha256': binding['functional_simulation']['sha256'],
              'hardware_sim_binding_sha256': binding_ref['sha256'],
              'functional_compile_receipt_sha256': binding['compiler_receipt']['sha256'],
              'functional_model_sha256': binding['compiled_model']['sha256']}
    score.validate_functional_binding(fields)
    if not reference:
        require(score.functional_binding_from_report(full) == fields,
                'ordinary F report does not bind the actual compiled netlist')
    return full, full, registry, fields




def _power_case(reader, item, planned, fcase, registry, binding, manifest,
                intake, owner, config, score, core, adapter, *, reference=False):
    """Validate actual same-model whole-pin proof before original numeric checks."""
    native, request = reader.doc(item['native_metrics']), reader.doc(item['case_record'])
    cid, fid = planned['id'], planned['functional_case_id']
    require(request.get('format') == 'chip-native-case-source-request-v1',
            'original whole-pin source request required')
    provenance = request['provenance']
    role = 'controlled_reference_baseline' if reference else 'fresh_submitted_candidate'
    mode = ('controlled_reference_source_qualification_not_ordinaryFullF' if reference
            else 'ordinary_complete_full_F')
    require(provenance.get('qualification_mode') == mode and
            provenance.get('selected_case_id') == cid == fid and
            provenance.get('functional_binding') == manifest['functional_binding'] and
            provenance.get('functional_registry') == manifest['functional_workload_evidence'] and
            provenance.get('current_gold_guard') == manifest['current_gold_guard'],
            'whole-pin request changed its explicit role/model/registry/current target')
    require(provenance['reference_source_qualification' if reference else 'full_functional'] ==
            manifest['full_functional_result'], 'P did not retain actual functional qualification')
    admission = adapter.verify_case(reader.path(manifest['power_config']), reader.path(manifest['intake']),
        reader.path(manifest['functional_binding']), reader.path(item['case_record']),
        reader.path(manifest['full_functional_result']), manifest['expected_functional_case_ids'],
        power_plan_path=reader.path(manifest['power_plan']), reference=reference)
    require(admission.get('format') == 'chip-whole-pin-delay25-native-case-admission-v1' and
            admission.get('qualified') is True and admission.get('numeric_power_executed') is False and
            admission.get('compilation_role') == role and admission.get('reference_only') is reference,
            'actual installed same-model reader admission required')
    proof = admission['whole_pin_input_binding']
    warmup = proof.get('power_warmup')
    require(type(warmup) is dict and warmup.get('state_writes') is False
            and warmup.get('candidate_feedback') is False and warmup.get('original_target_bytes_unchanged') is True
            and warmup.get('full_comparison', {}).get('passed') is True
            and warmup.get('target_comparison', {}).get('passed') is True
            and warmup['total_rows'] == warmup['prefix_rows'] + fcase['samples']
            and warmup['full_comparison']['samples'] == warmup['total_rows']
            and warmup['full_comparison']['defined_bits'] == warmup['prefix_known_bits'] + fcase['oracle_defined_bits']
            and proof['actual_complete_input_rows'] == proof['actual_complete_sample_count'] == warmup['total_rows'],
            'complete fixed real prefix and unchanged target must both be compared')
    actual_window = proof['actual_window_exact']
    require(actual_window['start_tick'] == planned['window']['start_tick'] + warmup['prefix_duration_ns'] * 1000000
            and actual_window['end_tick'] == planned['window']['end_tick'] + warmup['prefix_duration_ns'] * 1000000,
            'P absolute window is not the fixed relative window plus real prefix duration')
    require(proof.get('format') == 'chip-whole-pin-delay25-native-case-proof-v1' and
            proof.get('qualified') is True and proof.get('full_case_completed') is True and
            proof.get('cycle_exact') is True and proof.get('actual_netlist_gold_comparison') is True and
            proof.get('original_comparer_executed_unmodified') is True and
            proof.get('functional_case_id') == fid and proof.get('compilation_role') == role and
            proof.get('functional_binding') == manifest['functional_binding'] and
            reader.path(proof['functional_compiled_model']) == reader.path(binding['compiled_model']) and
            reader.path(proof['compiled_model']) == reader.path(proof['power_model']['compiled_model']) and
            proof.get('functional_registry') == manifest['functional_workload_evidence'],
            'whole-pin proof is not this same-model complete current-gold comparison')
    require(type(proof.get('original_complete_input_rows')) is int and
            proof['original_complete_input_rows'] == fcase['samples'] ==
                proof.get('original_complete_sample_count') and
            type(proof.get('oracle_defined_bits')) is int and
            proof['oracle_defined_bits'] == proof.get('defined_bits_compared') == fcase['oracle_defined_bits'] and
            proof['reference_gold']['sha256'] == fcase['oracle_gold_sha256'] and
            proof['original_stimulus']['sha256'] == planned['stimulus_sha256'] and
            proof['comparator']['sha256'] == registry['oracle_comparator_sha256'] and
            proof.get('case_result', {}).get('passed') is True,
            'P comparison changed complete sampling/input/current target')
    reader.doc(proof['execution'])
    for item_ref in (proof['reference_gold'], proof['comparator'], proof['original_stimulus'],
                     proof['observed'], proof['vcd'], proof['compiled_model'], proof['functional_compiled_model']):
        reader.path(item_ref)
    require(native.get('whole_pin_input_binding') == proof and
            admission.get('functional_model_sha256') == binding['compiled_model']['sha256'] and
            admission.get('actual_vcd') == proof['vcd'],
            'numeric result or admission changed actual source proof')
    state = proof.get('power_initial_state')
    require(type(state) is dict and state.get('rule') == POWER_INIT_RULE and
            state.get('functional_view_sha256') == binding['functional_simulation']['sha256'] and
            type(state.get('power_stimulus')) is dict and
            state['power_stimulus'].get('rule') == POWER_STIMULUS_RULE and
            state['power_stimulus'].get('source_stimulus_sha256') == planned['stimulus_sha256'] and
            type(state.get('external_storage_determinized_bits')) is int and
            state['external_storage_determinized_bits'] == state['power_stimulus'].get('determinized_bits') and
            type(state.get('determinized_state_instances')) is int and
            admission.get('power_initial_state') == state and native.get('power_initial_state') == state and
            (reader.path(proof['power_model']['compiled_model']) ==
                reader.path(binding['compiled_model'])) == (state['determinized_state_instances'] == 0) and
            state.get('reused_functional_compilation') == (state['determinized_state_instances'] == 0) and
            native.get('power_simulation_model_sha256') == proof['power_model']['compiled_model']['sha256'] ==
                admission.get('power_simulation_model_sha256'),
            'power capture did not use the public power-only INIT x->0 model of this netlist')
    # Internal artifact aliases for the inherited numeric checks only. These
    # are references from the actual proof, not invented raw execution fields.
    execution = {'vcd': proof['vcd'], 'output': proof['observed']}
    case = provenance

    for key, expected in {
        'format': 'chip-power-metrics-v1', 'status': 'ok', 'method': METHOD,
        'mapping_executed': False, 'power_case_id': cid, 'functional_case_id': fid,
        'fixed_power_plan_sha256': manifest['power_plan']['sha256'],
        'functional_binding_sha256': manifest['functional_binding']['sha256'],
        'full_functional_result_sha256': manifest['full_functional_result']['sha256'],
        'actual_case_record_sha256': item['case_record']['sha256'],
        'intake_result_sha256': manifest['intake']['sha256'],
        'hardware_graph_sha256': intake['hardware_graph_sha256'],
        'initial_state_sha256': intake['initial_state_sha256'],
        'fixed_cell_model_sha256': binding['fixed_cell_model_sha256'],
        'functional_model_sha256': binding['compiled_model']['sha256'],
        'core_sha256': CORE_SHA, 'measurement_code_sha256': CORE_SHA,
        'bounded_runtime_sha256': RUNTIME_SHA,
        'sta_payload_sha256': PAYLOAD_SHA, 'window_exact': actual_window,
        'stimulus_sha256': planned['stimulus_sha256'],
        'direct_power_adapter_sha256': POWER_SHA,
        'scope': proof['scope'], 'reference_only': reference, 'compilation_role': role,
    }.items():
        require(native.get(key) == expected, 'native P receipt differs: ' + key)
    require(native.get('measurement_id') == score.canonical_sha256(
        {k: v for k, v in native.items() if k != 'measurement_id'}), 'native P identity mismatch')
    require(native['bindings']['config'] == manifest['power_config']['sha256']
            and native['bindings']['netlist'] == owner['mapped_netlist_sha256']
            and native['bindings']['vcd'] == execution['vcd']['sha256'],
            'native P consumed another configuration/graph/waveform')
    native_manifest = reader.doc(item['native_manifest'])
    reader.path(item['sta_header'])
    require(native['bindings']['manifest'] == item['native_manifest']['sha256']
            and native['executed_header_sha256'] == item['sta_header']['sha256'],
            'actual native manifest/header differs')
    for key, expected in {
        'case_ids': [cid], 'netlist_sha256': owner['mapped_netlist_sha256'],
        'vcd_sha256': execution['vcd']['sha256'], 'window_exact': actual_window,
        'original_relative_window_exact': planned['window'],
        'testcase_manifest_sha256': manifest['power_plan']['sha256'],
        'compiled_simulation_model_sha256': proof['power_model']['compiled_model']['sha256'],
        'functional_simulation_model_sha256': binding['compiled_model']['sha256'],
        'whole_pin_input_binding': proof, 'reference_only': reference, 'compilation_role': role,
        'functional_binding_sha256': manifest['functional_binding']['sha256'],
        'initial_state_sha256': intake['initial_state_sha256'], 'mapping_executed': False,
        'power_simulation_model_sha256': proof['power_model']['compiled_model']['sha256'],
        'power_initial_state': state,
    }.items():
        require(native_manifest.get(key) == expected, 'native measurement manifest differs: ' + key)
    artifacts = item['activity_artifacts']
    audit = core.verify_activity_consumption_result(native,
        activity_path=reader.path(artifacts['independent_vcd_activity']),
        pins_path=reader.path(artifacts['physical_pin_inventory']),
        annotation_path=reader.path(artifacts['annotation_snapshot']),
        consumed_path=reader.path(artifacts['consumed_activity']), expected_payload_sha256=PAYLOAD_SHA)
    require(audit.get('qualified') is True, 'unqualified actual physical-pin activity')
    window_sha, duration = score.window_identity(planned['window'])
    score._close(native['vcd']['duration_ns'] * 1e-9, duration, 'actual native P window duration')
    for key in ('internal_w', 'switching_w', 'leakage_w', 'total_w'):
        score._number(native['power'][key], 'actual native ' + key)
    validation = dict(format='chip-ppa-power-oracle-validation-v1', kind='oracle_reference_defined',
        full_case_completed=True, passed=True, cycle_exact=True, functional_case_id=fid,
        canonical_stimulus_sha256=fcase['canonical_stimulus_sha256'],
        canonical_stimulus_policy_sha256=registry['canonical_stimulus_policy_sha256'],
        reference_sha256=fcase['oracle_gold_sha256'], samples=fcase['samples'],
        oracle_defined_bits=fcase['oracle_defined_bits'], comparator_sha256=registry['oracle_comparator_sha256'],
        output_trace_sha256=execution['output']['sha256'], driver_request_sha256=item['case_record']['sha256'],
        replay_sha256=proof['execution']['sha256'], vcd_sha256=execution['vcd']['sha256'],
        mapped_netlist_sha256=owner['mapped_netlist_sha256'])
    return dict(id=cid, energy_j=native['power']['total_w'] * duration, duration_s=duration,
        vcd_sha256=execution['vcd']['sha256'], measurement_id=native['measurement_id'],
        stimulus_sha256=planned['stimulus_sha256'], window_sha256=window_sha,
        mapped_netlist_sha256=owner['mapped_netlist_sha256'], ad_metric_sha256=owner['ad_metric_sha256'],
        native_metric_sha256=item['native_metrics']['sha256'], oracle_output_validation=validation,
        whole_pin_input_binding=proof, compilation_relation='F_official_unknown_until_real_pins_P_UDP_estimate_and_static_external_driver',
        reference_only=reference, functional_qualification=manifest['full_functional_result'])


def compose(manifest_path, output_path, *, reference=False):
    """Compose all fixed cases, then validate with the unchanged product-v5 scorer."""
    manifest_path, output = Path(manifest_path).resolve(strict=True), Path(output_path).absolute()
    require(not output.exists(), 'do not overwrite original measurements or prior compositions')
    reader = Reader()
    manifest = reader.doc({'path': str(manifest_path), 'sha256': sha(manifest_path)})
    require(manifest.get('format') == 'chip-whole-pin-delay25-netlist-scoring-inputs-v1', 'invalid private composition manifest')
    require(POWER_SHA is not None, 'native adapter closure has not been frozen')
    helpers = reader.module(manifest['baseline_helpers'], '_native_baseline_helpers', BASELINE_SHA)
    binder = reader.module(manifest['binding_validator'], '_direct_actual_binding', BINDER_SHA)
    core = reader.module(manifest['power_core'], '_direct_native_power_observer', CORE_SHA)
    adapter = reader.module(manifest['power_adapter'], '_native_tb_adapter', POWER_SHA)
    require(type(reference) is bool and manifest['input_validator']['sha256'] == INPUT_SHA and
            manifest['ad_engine']['sha256'] == DIRECT_AD_SHA, 'exact whole-pin reader/direct AD required')
    config = reader.doc(manifest['power_config'])
    score = adapter._current_score(config['direct_netlist_runtime'], manifest['scorer'],
                                   reader.doc(manifest['current_gold_guard']))
    intake, binding = reader.doc(manifest['intake']), reader.doc(manifest['functional_binding'])
    require(reader.path(binding['intake_receipt']) == reader.path(manifest['intake']),
            'actual compilation is bound to another accepted submission')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.direct-bind-') as tmp:
        rebound = binder.bind(reader.path(manifest['intake']), reader.path(binding['compiler_receipt']),
                              Path(tmp) / 'binding.json')
        require(rebound['binding_sha256'] == manifest['functional_binding']['sha256'],
                'actual netlist/compiler binding does not reproduce')
    full_f, registered, registry, fields = _full_functional(helpers, reader, manifest, binding,
            manifest['functional_binding'], score, reference=reference)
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
    require(config['direct_netlist_runtime']['native_case_validator'] == manifest['input_validator'],
            'native reader differs between power and composition')
    require(any(ref == manifest['power_adapter'] for ref in config['pinned_files']),
            'actual native adapter absent from fixed context')
    source_plan = reader.doc(plan['source_plan'])
    require(all(plan.get(k) == v for k, v in source_plan.items() if k != 'power_context_id'),
            'new context changed original fixed workloads')
    for ref in config['pinned_files'] + list(config['direct_netlist_runtime'].values()):
        reader.path(ref)
    require(config['direct_netlist_runtime']['direct_ad']['sha256'] == manifest['ad_engine']['sha256'],
            'power and AD use different timing implementations')
    raw_ad, owner = helpers._ad_owner(reader, manifest, intake, binding, fields, plan, score)
    items = manifest['power_cases']
    require(type(items) is list and len(items) == len(planned)
            and len({x['id'] for x in items}) == len(items)
            and {x['id'] for x in items} == set(planned),
            'all fixed power cases are required; no partial aggregation')
    rows = [_power_case(reader, item, planned[item['id']], linked[item['id']], registry,
            binding, manifest, intake, owner, config, score, core, adapter, reference=reference) for item in items]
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
        actual_measurement_power_plan=manifest['power_plan'],
        context_only_migration=False,
        composition_manifest_sha256=sha(manifest_path), composition_code_sha256=sha(__file__),
        mapping_executed=False, reference_only=reference,
        functional_qualification=manifest['full_functional_result'],
        ordinary_functional_F=None if reference else 1,
        compilation_relation='F_official_unknown_until_real_pins_P_UDP_estimate_and_static_external_driver',
        composition_scope='Read-only whole-pin delay25 receipts; unchanged product-v5 reducer. Controlled portfolio retains F/P null.')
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
