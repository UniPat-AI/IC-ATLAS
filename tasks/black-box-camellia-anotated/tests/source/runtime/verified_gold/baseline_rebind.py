"""Reference-only producer/context rebind with unchanged original PPA math.

The source metric remains its original object and context. Current registry
objects honestly identify verified_oracle_netlist. A private API instance uses
the original 1fc function bodies with only its provenance admission changed;
no shared module/file, numerical function, old flag or old raw result is patched.
"""
import ast
from copy import deepcopy
import hashlib
from pathlib import Path
import types

import gold_production as gold


CORE_SHA256 = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
FORMAT = 'chip-verified-oracle-baseline-rebind-v1'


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
        replacements = {'reference_rtl': 'verified_oracle_netlist',
                        'oracle_rtl_sha256': 'oracle_netlist_sha256'}
        counts = {key: 0 for key in replacements}
        class Origin(ast.NodeTransformer):
            def visit_Constant(self, node):
                if node.value in replacements if isinstance(node.value, str) else False:
                    counts[node.value] += 1
                    return ast.copy_location(ast.Constant(replacements[node.value]), node)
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
    exec(compile(tree, str(path), 'exec'), namespace)
    return types.SimpleNamespace(**namespace)


def _current_registry(registry, ids, check):
    gold.require(type(check) is dict and check.get('passed') is True and
                 check.get('format') in (gold.GUARD_FORMAT, 'chip-authoritative-gate-gold-check-v1'),
                 'actual current gold producer guard is required')
    gold.require(type(registry) is dict and registry.get('oracle_origin') == 'verified_oracle_netlist',
                 'current gold must honestly identify its verified netlist producer')
    gold.require(registry.get('expected_case_ids') == ids == check['case_ids'],
                 'current producer denominator differs from scoring')
    producer = check['producer_binding']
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
        gold.require(row.get('oracle_gold_sha256') == fact['gold']['sha256'] and
                     row.get('samples') == fact['samples'] and
                     row.get('oracle_defined_bits') == fact.get('defined_bits', row.get('oracle_defined_bits')),
                     'current registry does not use actual complete gate target: ' + fid)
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


def current_registry(historical_registry, current_gold_check):
    """Build a new honest registry; keep the original object as provenance."""
    gold.require(type(historical_registry) is dict, 'historical registry required')
    check = current_gold_check
    gold.require(historical_registry['expected_case_ids'] == check['case_ids'],
                 'new registry cannot change the functional denominator')
    result = deepcopy(historical_registry)
    result['oracle_origin'] = 'verified_oracle_netlist'
    result['oracle_netlist_sha256'] = check['producer_binding']['functional_netlist_sha256']
    result['historical_source_qualification'] = {
        'oracle_origin': historical_registry.get('oracle_origin'),
        'oracle_rtl_sha256': historical_registry.get('oracle_rtl_sha256'),
        'registry': check.get('historical_registry')}
    result.pop('oracle_rtl_sha256', None)
    facts = {row['case_id']: row for row in check['cases']}
    for row in result['cases']:
        current = facts[row['functional_case_id']]
        row['oracle_gold_sha256'] = current['gold']['sha256']
        row['oracle_defined_bits'] = current.get('defined_bits', row['oracle_defined_bits'])
    _current_registry(result, result['expected_case_ids'], check)
    return result


def _diff(left, right, prefix=''):
    if type(left) is dict and type(right) is dict and set(left) == set(right):
        out = {}
        for key in left:
            escaped = str(key).replace('~', '~0').replace('/', '~1')
            out.update(_diff(left[key], right[key], prefix + '/' + escaped))
        return out
    if type(left) is list and type(right) is list and len(left) == len(right):
        out = {}
        for index, (a, b) in enumerate(zip(left, right)):
            out.update(_diff(a, b, prefix + '/' + str(index)))
        return out
    return {} if type(left) is type(right) and left == right else {prefix: (left, right)}


def _window_equivalence(source_plan, target_plan, witnesses):
    left = {row['id']: row for row in source_plan['cases']}
    right = {row['id']: row for row in target_plan['cases']}
    gold.require(source_plan['expected_case_ids'] == target_plan['expected_case_ids'] and
                 set(left) == set(right) == set(witnesses),
                 'rebind requires every original fixed power window exactly once')
    result = []
    for cid in source_plan['expected_case_ids']:
        a, b, witness = left[cid], right[cid], witnesses[cid]
        for key in ('id', 'functional_case_id', 'stimulus_sha256', 'window'):
            gold.require(a.get(key) == b.get(key), 'fixed power identity changed: ' + cid + '/' + key)
        fields = {}
        for role in ('input', 'gold', 'actual_output'):
            old_ref, new_ref = witness['source_' + role], witness['target_' + role]
            old_path, new_path = _path(old_ref), _path(new_ref)
            old_payload, new_payload = gold._payload_sha(old_path), gold._payload_sha(new_path)
            gold.require(old_payload == new_payload,
                         'same-output rebind changed actual ' + role + ': ' + cid)
            fields[role] = {'source': old_ref, 'target': new_ref, 'payload_sha256': old_payload}
        gold.require(witness.get('functional_case_id') == a['functional_case_id'],
                     'window witness belongs to another functional case')
        gold._count(witness.get('samples'), 'whole-case window witness samples', positive=True)
        result.append({'id': cid, 'functional_case_id': a['functional_case_id'],
            'samples': witness['samples'], 'window': a['window'], 'artifacts': fields})
    return result


def rebind_baseline(*, scorer_ref, source_metrics, source_binding, source_plan,
                    source_registry, target_plan, target_registry,
                    current_gold_check, window_witnesses, output,
                    source_power_config=None, target_power_config=None,
                    allowed_config_changes=None):
    """Bind an original baseline to equivalent current producer metadata.

    Same graph/library/constraints, exact fixed windows, actual whole input,
    gold and observed output payloads are mandatory. Raw source measurements
    and contexts are retained literally. Metadata config changes are recorded
    by exact JSON pointer/value pairs; numerical/runtime changes are rejected.
    This initial route covers actual-same-gold migrations such as iDMA. Real
    changed knownness needs its explicit actual-output revalidation route.
    """
    refs = (source_metrics, source_binding, source_plan, source_registry, target_plan, target_registry)
    before = [(item, gold.sha(_path(item))) for item in refs]
    metric, binding, old_plan, old_registry, new_plan, new_registry = map(_doc, refs)
    original = _core(scorer_ref)
    target = scoring_api(scorer_ref, current_gold_check)
    ids = old_registry['expected_case_ids']
    gold.require(ids == new_registry['expected_case_ids'] == current_gold_check['case_ids'],
                 'producer rebind cannot change the complete functional denominator')
    original.validate_metrics(metric, binding, old_plan, reference=True,
        functional_workload_evidence=old_registry, expected_functional_case_ids=ids)
    target.validate_power_functional_plan(new_plan, new_registry, ids)
    for key in ('configuration_id', 'library_sha256', 'constraints_sha256'):
        gold.require(old_plan.get(key) == new_plan.get(key), 'numerical power condition changed: ' + key)
    producer = current_gold_check['producer_binding']
    gold.require(metric['hardware_graph_sha256'] == producer['hardware_graph_sha256'] and
                 metric['library_sha256'] == producer['library_sha256'],
                 'current producer is not the measured baseline hardware/library')
    if 'initial_state_sha256' in metric:
        gold.require(metric['initial_state_sha256'] == producer['initial_state_sha256'],
                     'current producer changed measured INIT')
    windows = _window_equivalence(old_plan, new_plan, window_witnesses)
    conditions = None
    if source_power_config is not None or target_power_config is not None:
        gold.require(source_power_config is not None and target_power_config is not None,
                     'both original configs are required')
        old_cfg, new_cfg = _doc(source_power_config), _doc(target_power_config)
        differences = _diff(old_cfg, new_cfg)
        declared = allowed_config_changes or {}
        gold.require(set(differences) == set(declared), 'undeclared power configuration change')
        for pointer, (left, right) in differences.items():
            fact = declared[pointer]
            gold.require(fact.get('source') == left and fact.get('target') == right and
                         fact.get('role') in ('current_gold', 'functional_registry', 'corpus',
                            'gold_producer', 'gold_comparator', 'source_path_transport'),
                         'configuration change is not exact producer metadata: ' + pointer)
            gold.require(not re_numeric_pointer(pointer), 'numeric/runtime condition cannot be rebound: ' + pointer)
        conditions = {'source': source_power_config, 'target': target_power_config,
                      'changes': declared}
    packet = {'format': FORMAT, 'role': 'reference_only',
        'source': {'metrics': metric, 'metrics_ref': source_metrics, 'functional_binding': source_binding,
                   'power_plan': source_plan, 'functional_registry': source_registry},
        'target': {'power_plan': target_plan, 'functional_registry': target_registry},
        'contexts': {'source_power': old_plan['power_context_id'], 'target_power': new_plan['power_context_id'],
                     'source_AD': metric['ad_context_id'], 'target_AD': metric['ad_context_id']},
        'current_gold_check': deepcopy(current_gold_check), 'window_equivalence': windows,
        'configuration_relation': conditions, 'scorer': scorer_ref,
        'scalar_measurements_unchanged': {key: metric[key] for key in ('power','area','delay')},
        'scope': 'Original raw numerical baseline, qualified current producer and exact same complete window payloads. No new measurement or relabeled metric.'}
    gold.require(all(gold.sha(_path(item)) == identity for item, identity in before),
                 'original evidence changed while rebinding')
    gold._new(Path(output).absolute(), packet)
    return packet


def re_numeric_pointer(pointer):
    parts = pointer.lower().split('/')
    return any(part in ('constraints', 'timing', 'liberty', 'library', 'fixed_cell_model',
        'sta_payload', 'power_core', 'bounded_runtime', 'bounded_runtime_fourstate',
        'voltage', 'temperature', 'frequency', 'period', 'clock', 'window') for part in parts)


def validate_rebound_reference(packet):
    gold.require(type(packet) is dict and packet.get('format') == FORMAT and
                 packet.get('role') == 'reference_only', 'explicit reference-only rebind packet required')
    source, target = packet['source'], packet['target']
    metric = _doc(source['metrics_ref'])
    gold.require(metric == source['metrics'], 'original baseline bytes/object changed')
    api = _core(packet['scorer'])
    old_registry = _doc(source['functional_registry'])
    api.validate_metrics(metric, _doc(source['functional_binding']), _doc(source['power_plan']),
        reference=True, functional_workload_evidence=old_registry,
        expected_functional_case_ids=old_registry['expected_case_ids'])
    now = scoring_api(packet['scorer'], packet['current_gold_check'])
    registry, plan = _doc(target['functional_registry']), _doc(target['power_plan'])
    now.validate_power_functional_plan(plan, registry, registry['expected_case_ids'])
    witnesses = {}
    for row in packet['window_equivalence']:
        item = {'functional_case_id': row['functional_case_id'], 'samples': row['samples']}
        for role, details in row['artifacts'].items():
            item['source_' + role], item['target_' + role] = details['source'], details['target']
        witnesses[row['id']] = item
    gold.require(_window_equivalence(_doc(source['power_plan']), plan, witnesses) == packet['window_equivalence'],
                 'rebound window proof changed')
    return metric, registry, plan


def combine_score(*, functional_score, policy, scorer_ref, candidate_metrics=None,
                  expected_functional_binding=None, reference_packet=None):
    """Original numerical product after both original/current evidence validates."""
    core = _core(scorer_ref)
    if functional_score != 1:
        return core.combine_score(functional_score=functional_score, policy=policy)
    reference, registry, plan = validate_rebound_reference(reference_packet)
    current = scoring_api(scorer_ref, reference_packet['current_gold_check'])
    current.validate_metrics(candidate_metrics, expected_functional_binding, plan,
        functional_workload_evidence=registry, expected_functional_case_ids=registry['expected_case_ids'])
    gold.require(candidate_metrics['ad_context_id'] == reference['ad_context_id'],
                 'candidate/reference AD comparison conditions differ')
    result = core.score_numeric_product(functional_score, candidate_metrics, reference, policy)
    result.update(evidence_scope='source_and_current_producer_validated_reference_rebind',
        source_power_context_id=reference['power_context_id'],
        target_power_context_id=candidate_metrics['power_context_id'],
        original_reference_measurement_id=reference['measurement_id'])
    return result
