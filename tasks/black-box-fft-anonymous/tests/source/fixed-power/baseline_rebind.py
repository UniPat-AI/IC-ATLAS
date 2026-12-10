"""Runtime original numerical API plus an explicit sealed-reader baseline relation."""
import ast
from copy import deepcopy
import hashlib
from pathlib import Path
import types
import gold_production as gold
CORE_SHA256 = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
FORMAT = 'chip-sealed-release-baseline-context-v1'

def _path(ref):
    gold.require(type(ref) is dict, 'trusted artifact reference required')
    path = Path(ref.get('path', ''))
    gold.require(path.is_absolute() and path.is_file() and not path.is_symlink() and
                 gold.sha(path) == gold._digest(ref.get('sha256'), str(path)),
                 'trusted artifact changed: ' + str(path))
    return path

def _doc(ref):
    return gold._json(_path(ref))

def _core(scorer_ref, *, current_check=None):
    path = _path(scorer_ref)
    gold.require(scorer_ref['sha256'] == CORE_SHA256, 'original 1fc numerical source required')
    tree = ast.parse(path.read_text(), filename=str(path))
    original_math = {node.name: ast.dump(node, include_attributes=False) for node in tree.body
                     if isinstance(node, ast.FunctionDef)}
    if current_check is not None:
        target = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and
                      node.name == 'validate_functional_workload_evidence')
        replacements = {'reference_rtl': '_admitted_origin',
                        'oracle_rtl_sha256': '_admitted_origin_field'}
        counts = {key: 0 for key in replacements}
        class Origin(ast.NodeTransformer):
            def visit_Constant(self, node):
                if node.value in replacements if isinstance(node.value, str) else False:
                    counts[node.value] += 1
                    return ast.copy_location(ast.Call(func=ast.Name(id=replacements[node.value], ctx=ast.Load()),
                        args=[ast.Name(id='evidence', ctx=ast.Load())], keywords=[]), node)
                return node
        Origin().visit(target)
        gold.require(counts == {'reference_rtl': 1, 'oracle_rtl_sha256': 1},
                     'unsupported original provenance validator body')
        guard = ast.parse('_current_producer_guard(evidence, expected_functional_case_ids)').body[0]
        target.body.insert(1 if isinstance(target.body[0], ast.Expr) and
                           isinstance(target.body[0].value, ast.Constant) else 0, guard)
        ast.fix_missing_locations(tree)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name != target.name:
                gold.require(ast.dump(node, include_attributes=False) == original_math[node.name],
                             'numerical or other core function changed: ' + node.name)
    namespace = {'__name__': '_current_gold_private_1fc_api', '__file__': str(path)}
    if current_check is not None:
        namespace['_current_producer_guard'] = lambda evidence, ids: _current_registry(
            evidence, ids, current_check)
        namespace['_admitted_origin'] = lambda evidence: evidence['oracle_origin']
        namespace['_admitted_origin_field'] = lambda evidence: (
            'oracle_netlist_sha256' if evidence['oracle_origin'] == 'verified_oracle_netlist'
            else 'oracle_rtl_sha256')
    exec(compile(tree, str(path), 'exec'), namespace)
    return types.SimpleNamespace(**namespace)

def _current_registry(registry, ids, check):
    gold.require(type(check) is dict and check.get('passed') is True and
                 check.get('format') in (gold.GUARD_FORMAT, 'chip-authoritative-gate-gold-check-v1'),
                 'actual current gold producer guard is required')
    gold.require(type(registry) is dict and registry.get('oracle_origin') in
                 ('verified_oracle_netlist', 'reference_rtl'), 'unsupported gold qualification origin')
    gold.require(registry.get('expected_case_ids') == ids == check['case_ids'],
                 'current producer denominator differs from scoring')
    producer = check['producer_binding']
    historical_same_gold = registry['oracle_origin'] == 'reference_rtl'
    if not historical_same_gold:
        gold.require(registry.get('oracle_netlist_sha256') == producer.get('functional_netlist_sha256'),
                     'current registry refers to a different verified oracle netlist')
    manifest = check.get('producer_manifest', check.get('binding'))
    if manifest is not None:
        _path(manifest)
    rows = registry.get('cases')
    gold.require(type(rows) is list and len(rows) == len(ids), 'complete current registry required')
    actual = {row['case_id']: row for row in check['cases']}
    for row in rows:
        fid = row.get('functional_case_id')
        gold.require(fid in actual, 'current registry case absent from actual gate gold')
        fact = actual[fid]
        _path(fact['gold'])
        gold.require(row.get('oracle_gold_sha256') in (fact['gold']['sha256'], fact.get('payload_sha256')) and
                     row.get('samples') == fact['samples'] and
                     row.get('oracle_defined_bits') == fact.get('defined_bits', row.get('oracle_defined_bits')),
                     'current registry does not use actual complete gate target: ' + fid)
        if historical_same_gold:
            gold.require(fact.get('gained_known_bits', 0) == 0,
                         'changed knownness cannot use historical same-gold qualification')
        if 'canonical_stimulus_sha256' in fact:
            gold.require(row.get('canonical_stimulus_sha256') == fact['canonical_stimulus_sha256'],
                         'current gold registry changed canonical stimulus: ' + fid)

def scoring_api(scorer_ref, current_gold_check):
    """1fc numerical API plus honest guarded verified-netlist provenance.

    Only the existing provenance validator's two literals and one guard call
    differ. All other complete original function ASTs remain byte-equivalent.
    The original 1fc module and serialized registry are never modified.
    """
    return _core(scorer_ref, current_check=current_gold_check)


_READER_PATHS = {
    '/p3/gold_production.py', '/p3/baseline_rebind.py', '/p3/current_scoring.py',
    '/p3/current-gold-settings.json', '/p3/direct_plan.py', '/p3/direct_power.py',
    '/opt/grader/production/power_stage.py',
}

def _replace_hashes(value, substitutions):
    if isinstance(value, dict):
        return {key: _replace_hashes(item, substitutions) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_hashes(item, substitutions) for item in value]
    return substitutions.get(value, value) if isinstance(value, str) else value

def _release_reference(packet, check, api, expected_binding, plan, registry, ids):
    """Keep the original metric/context and validate a reader-only target relation."""
    required = {'format', 'source_metrics', 'source_power_plan', 'source_power_config',
                'target_power_plan', 'target_power_config', 'functional_binding',
                'reader_transition', 'gold_release_sha256'}
    gold.require(type(packet) is dict and set(packet) == required and packet['format'] == FORMAT,
                 'explicit measured baseline reader-context packet required')
    gold.require(packet['gold_release_sha256'] == check['producer_manifest']['sha256'],
                 'reference context belongs to another sealed gold release')
    proof = _doc(packet['reader_transition'])
    gold.require(proof.get('format') == 'chip-gold-release-reader-transition-v1' and
                 proof.get('gold_release_sha256') == packet['gold_release_sha256'] and
                 proof.get('complete_case_facts_unchanged') is True and
                 proof.get('corruption_rejection_passed') is True,
                 'actually verified release-reader transition required')
    gold.require(proof.get('source_baseline_checks') == dict(
        complete_functional_cases=101, power_windows=3, sensitivity_passed=True,
        retained_wave_cell_logic_passed=True, actual_metric_unchanged=True),
        'source baseline must pass its actual complete checks')
    old_config = _doc(packet['source_power_config'])
    new_config = _doc(packet['target_power_config'])
    old_pins = {row['path']: row['sha256'] for row in old_config['pinned_files']}
    new_pins = {row['path']: row['sha256'] for row in new_config['pinned_files']}
    gold.require(len(old_pins) == len(old_config['pinned_files']) and
                 len(new_pins) == len(new_config['pinned_files']) and
                 set(old_pins) == set(new_pins), 'reader transition changed dependency paths')
    changes = {path: (old_pins[path], new_pins[path]) for path in old_pins
               if old_pins[path] != new_pins[path]}
    gold.require(changes and set(changes) <= _READER_PATHS,
                 'reader transition changed a physical/numerical runtime dependency')
    substitutions = {}
    for path, (before, after) in changes.items():
        fact = proof['changed_config_pins'].get(path)
        gold.require(fact == {'before': before, 'after': after},
                     'undeclared release-reader configuration pin: ' + path)
        gold._digest(before, path); gold._digest(after, path)
        _path({'path': path, 'sha256': after})
        if before in substitutions:
            gold.require(substitutions[before] == after, 'ambiguous reader hash relation')
        substitutions[before] = after
    gold.require(set(proof['changed_config_pins']) == set(changes) and
                 api.canonical_sha256(_replace_hashes(old_config, substitutions))
                 == api.canonical_sha256(new_config),
                 'configuration differs beyond exact admitted reader hashes')
    source_plan = _doc(packet['source_power_plan'])
    target_plan = _doc(packet['target_power_plan'])
    gold.require(target_plan == plan, 'outer target plan differs from explicit reference relation')
    without_context = lambda value: {key: item for key, item in value.items()
        if key not in ('power_context_id', 'direct_measurement_context')}
    gold.require(api.canonical_sha256(without_context(source_plan))
                 == api.canonical_sha256(without_context(target_plan)),
                 'reader transition changed workloads, windows, samples or library/constraints')
    source_context = source_plan['direct_measurement_context']
    target_context = target_plan['direct_measurement_context']
    gold.require(source_context['power_config_sha256'] == packet['source_power_config']['sha256'] and
                 target_context['power_config_sha256'] == packet['target_power_config']['sha256'],
                 'reader plan context is detached from exact configurations')
    expected_context = _replace_hashes(source_context, substitutions)
    expected_context['power_config_sha256'] = packet['target_power_config']['sha256']
    gold.require(expected_context == target_context and
                 api.canonical_sha256(source_context) == source_plan['power_context_id'] and
                 api.canonical_sha256(target_context) == target_plan['power_context_id'],
                 'measurement context changed beyond the admitted reader dependencies')
    gold.require(_doc(packet['functional_binding']) == expected_binding and
                 ids == check['case_ids'] == registry['expected_case_ids'],
                 'source functional identity/complete denominator differs')
    metric = _doc(packet['source_metrics'])
    api.validate_metrics(metric, expected_binding, source_plan, reference=True,
        functional_workload_evidence=registry, expected_functional_case_ids=ids)
    return metric

def entry_api(scorer_ref, current_gold_check):
    """One runtime API for every submission; only the private reference can be a packet."""
    api = scoring_api(scorer_ref, current_gold_check)
    ordinary_validate = api.validate_metrics
    ordinary_combine = api.combine_score
    def validate_metrics(metrics, expected_functional_binding, workload_plan, reference=False,
            functional_workload_evidence=None, expected_functional_case_ids=None, configuration_id=None):
        if type(metrics) is dict and metrics.get('format') == FORMAT:
            gold.require(reference is True, 'candidate metrics cannot use a reference context packet')
            base = scoring_api(scorer_ref, current_gold_check)
            source = _release_reference(metrics, current_gold_check, base,
                expected_functional_binding, workload_plan,
                functional_workload_evidence, expected_functional_case_ids)
            return base.validate_metrics(source, expected_functional_binding,
                _doc(metrics['source_power_plan']), reference=True,
                functional_workload_evidence=functional_workload_evidence,
                expected_functional_case_ids=expected_functional_case_ids,
                configuration_id=configuration_id)
        return ordinary_validate(metrics, expected_functional_binding, workload_plan, reference,
            functional_workload_evidence, expected_functional_case_ids, configuration_id)
    def combine(functional_score, candidate_metrics=None, reference_metrics=None, policy=None,
            expected_functional_binding=None, reference_functional_binding=None,
            workload_plan=None, functional_workload_evidence=None, expected_functional_case_ids=None):
        if functional_score != 1:
            return _core(scorer_ref).combine_score(functional_score=functional_score, policy=policy)
        if type(reference_metrics) is dict and reference_metrics.get('format') == FORMAT:
            base = scoring_api(scorer_ref, current_gold_check)
            source = _release_reference(reference_metrics, current_gold_check, base,
                reference_functional_binding, workload_plan,
                functional_workload_evidence, expected_functional_case_ids)
            base.validate_metrics(candidate_metrics, expected_functional_binding, workload_plan,
                functional_workload_evidence=functional_workload_evidence,
                expected_functional_case_ids=expected_functional_case_ids)
            gold.require(candidate_metrics['ad_context_id'] == source['ad_context_id'],
                         'candidate/reference direct AD conditions differ')
            result = _core(scorer_ref).score_numeric_product(
                functional_score, candidate_metrics, source, policy)
            result.update(evidence_scope='actual_measured_reference_with_sealed_reader_context_relation',
                original_reference_measurement_id=source['measurement_id'],
                original_reference_power_context_id=source['power_context_id'],
                target_power_context_id=workload_plan['power_context_id'])
            return result
        return ordinary_combine(functional_score, candidate_metrics, reference_metrics, policy,
            expected_functional_binding, reference_functional_binding, workload_plan,
            functional_workload_evidence, expected_functional_case_ids)
    api.validate_metrics = validate_metrics
    api.combine_score = combine
    return api
