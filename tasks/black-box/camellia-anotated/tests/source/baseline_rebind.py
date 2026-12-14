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


def _pointer(value, pointer):
    for part in pointer.split('/')[1:]:
        part = part.replace('~1', '/').replace('~0', '~')
        value = value[int(part)] if type(value) is list else value[part]
    return value


def _config_relation(old_cfg, new_cfg, declared):
    differences = _diff(old_cfg, new_cfg)
    gold.require(set(differences) == set(declared), 'undeclared power configuration change')
    for pointer, (left, right) in differences.items():
        fact = declared[pointer]
        role = fact.get('role')
        gold.require(fact.get('source') == left and fact.get('target') == right and role in
            ('current_gold', 'functional_registry', 'corpus', 'gold_producer',
             'gold_comparator', 'source_path_transport'),
            'configuration change is not exact producer metadata: ' + pointer)
        parent_pointer = pointer.rsplit('/', 1)[0]
        before, after = _pointer(old_cfg, parent_pointer), _pointer(new_cfg, parent_pointer)
        if role == 'source_path_transport':
            gold.require(pointer.endswith('/path') and type(left) is str and type(right) is str and
                type(before) is dict and type(after) is dict and
                before.get('sha256') == after.get('sha256') and
                gold.SHA.fullmatch(str(before.get('sha256'))) is not None,
                'source path transport must preserve its actual artifact SHA256')
            continue
        gold.require(not re_numeric_pointer(pointer),
                     'numeric/runtime condition cannot be rebound: ' + pointer)
        if type(before) is dict and 'path' in before:
            old_name, new_name = Path(before['path']).name.lower(), Path(after.get('path', '')).name.lower()
            name = old_name + '/' + new_name
            forbidden = ('ppa_scoring', 'power_core', 'direct_power', 'direct_ad',
                         'bounded_runtime', 'sta_payload', 'cells.lib', 'cells.v')
            gold.require(not any(token in name for token in forbidden),
                         'producer role cannot replace a numerical/runtime artifact')
            allowed = {'current_gold': ('gold', 'expected', 'trace'),
                'functional_registry': ('registry', 'workload-evidence'),
                'corpus': ('corpus', 'cases', 'manifest'),
                'gold_producer': ('gold', 'functional_grade', 'native_functional', 'netlist_verify'),
                'gold_comparator': ('align', 'compar', 'gold')}[role]
            gold.require(any(token in name for token in allowed),
                         'artifact does not match its explicit producer metadata role')
    return differences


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
            if role == 'gold' and old_payload != new_payload:
                validation_ref = witness.get('current_output_validation')
                validation = _doc(validation_ref)
                gold.require(validation.get('format') == 'chip-verified-netlist-current-output-validation-v1' and
                             validation.get('functional_case_id') == a['functional_case_id'] and
                             validation.get('observed') == witness['source_actual_output'] and
                             validation.get('current_gold') == new_ref and
                             validation.get('passed') is True and validation.get('full_case_completed') is True and
                             validation.get('samples') == witness['samples'],
                             'changed current gold needs actual whole-output validation: ' + cid)
                rerun = gold.validate_output(functional_case_id=a['functional_case_id'],
                    observed=witness['source_actual_output'], current_gold=new_ref,
                    samples=witness['samples'], codec=validation['codec'], interface=validation.get('interface'))
                gold.require(rerun['passed'] is True and all(rerun.get(key) == validation.get(key) for key in
                    ('samples', 'oracle_defined_bits', 'defined_bits_compared', 'first_mismatch')),
                    'current output revalidation differs from original receipt: ' + cid)
                fields[role] = {'source': old_ref, 'target': new_ref,
                    'source_payload_sha256': old_payload, 'target_payload_sha256': new_payload,
                    'current_output_validation': validation_ref}
            else:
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
        declared = allowed_config_changes or {}
        _config_relation(old_cfg, new_cfg, declared)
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
    normalized = []
    for part in parts:
        for suffix in ('_sha256', '_hash', '_path', '_id'):
            if part.endswith(suffix):
                part = part[:-len(suffix)]
                break
        normalized.append(part)
    return any(part in ('constraints', 'timing', 'liberty', 'library', 'fixed_cell_model',
        'sta_payload', 'power_core', 'bounded_runtime', 'bounded_runtime_fourstate',
        'voltage', 'temperature', 'frequency', 'period', 'clock', 'window', 'engine',
        'ad_engine', 'direct_ad', 'scorer', 'measurement_code', 'simulation_model') for part in normalized)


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
    relation = packet.get('configuration_relation')
    if relation is not None:
        _config_relation(_doc(relation['source']), _doc(relation['target']), relation['changes'])
    witnesses = {}
    for row in packet['window_equivalence']:
        item = {'functional_case_id': row['functional_case_id'], 'samples': row['samples']}
        for role, details in row['artifacts'].items():
            item['source_' + role], item['target_' + role] = details['source'], details['target']
            if 'current_output_validation' in details:
                item['current_output_validation'] = details['current_output_validation']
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


def entry_api(scorer_ref, current_gold_check):
    """Drop-in single-configuration API for an unchanged ordinary outer entry.

    The reference JSON may be an explicit rebind packet. Reference preflight
    validates its ORIGINAL metric and target relation; it never turns the
    packet into a fake newly measured target-context metric.
    """
    api = scoring_api(scorer_ref, current_gold_check)
    ordinary_validate = api.validate_metrics
    ordinary_combine = api.combine_score
    def same_current(packet):
        bound = packet['current_gold_check']
        def signature(check):
            return (check['producer_binding'], check['case_ids'],
                    [(row['case_id'], row['gold']['sha256'], row.get('payload_sha256'),
                      row['samples'], row.get('defined_bits')) for row in check['cases']])
        gold.require(signature(bound) == signature(current_gold_check),
                     'reference packet binds another current-gold producer')
    def validate_metrics(metrics, expected_functional_binding, workload_plan, reference=False,
            functional_workload_evidence=None, expected_functional_case_ids=None, configuration_id=None):
        if type(metrics) is dict and metrics.get('format') == FORMAT:
            gold.require(reference is True, 'a candidate cannot submit a reference rebind packet')
            same_current(metrics)
            old_metric, registry, plan = validate_rebound_reference(metrics)
            gold.require(registry == functional_workload_evidence and plan == workload_plan and
                         registry['expected_case_ids'] == expected_functional_case_ids and
                         _doc(metrics['source']['functional_binding']) == expected_functional_binding,
                         'outer reference inputs differ from the explicit producer rebind')
            source_api = _core(scorer_ref)
            return source_api.validate_metrics(old_metric, expected_functional_binding,
                _doc(metrics['source']['power_plan']), reference=True,
                functional_workload_evidence=_doc(metrics['source']['functional_registry']),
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
            validate_metrics(reference_metrics, reference_functional_binding, workload_plan,
                reference=True, functional_workload_evidence=functional_workload_evidence,
                expected_functional_case_ids=expected_functional_case_ids)
            return combine_score(functional_score=functional_score, policy=policy,
                scorer_ref=scorer_ref, candidate_metrics=candidate_metrics,
                expected_functional_binding=expected_functional_binding, reference_packet=reference_metrics)
        return ordinary_combine(functional_score, candidate_metrics, reference_metrics, policy,
            expected_functional_binding, reference_functional_binding, workload_plan,
            functional_workload_evidence, expected_functional_case_ids)
    api.validate_metrics = validate_metrics
    api.combine_score = combine
    return api


def materialize_packet(packet, directory, runtime_directory):
    """Copy only consumed small evidence and relocate its outer references.

    Inline original metric objects and original execution argv/provenance stay
    literally unchanged. No historical VCD/model/CPP tree is pulled in. Each
    consumed artifact is copied by content hash and its source/target mapping
    recorded; raw JSON files themselves are never rewritten.
    """
    import shutil
    root, virtual = Path(directory).absolute(), Path(runtime_directory)
    gold.require(virtual.is_absolute() and not root.exists(), 'fresh portable evidence directory required')
    root.mkdir(parents=True)
    copies = {}
    def move(ref):
        source = _path(ref)
        name = ref['sha256'] + source.suffix
        destination = root / name
        if name not in copies:
            shutil.copyfile(source, destination)
            gold.require(gold.sha(destination) == ref['sha256'], 'portable evidence copy changed bytes')
            copies[name] = {'source': ref, 'host': gold.artifact(destination),
                            'runtime': {'path': str(virtual / name), 'sha256': ref['sha256']}}
        return dict(ref, path=str(virtual / name))
    result = deepcopy(packet)
    for key in ('metrics_ref', 'functional_binding', 'power_plan', 'functional_registry'):
        result['source'][key] = move(result['source'][key])
    for key in ('power_plan', 'functional_registry'):
        result['target'][key] = move(result['target'][key])
    check = result['current_gold_check']
    for key in ('producer_manifest', 'binding', 'historical_registry'):
        if key in check:
            check[key] = move(check[key])
    for row in check['cases']:
        row['gold'] = move(row['gold'])
    for row in result['window_equivalence']:
        for details in row['artifacts'].values():
            for side in ('source', 'target'):
                details[side] = move(details[side])
            # A revalidation receipt with file references has to be regenerated
            # under the runtime namespace by the task's metadata producer.
            if 'current_output_validation' in details:
                raw_validation = details['current_output_validation']
                validation = _doc(raw_validation)
                validation['source_validation'] = move(raw_validation)
                for field in ('observed', 'current_gold', 'interface'):
                    if validation.get(field) is not None:
                        validation[field] = move(validation[field])
                name = 'validation-' + hashlib.sha256(str(sorted(validation.items())).encode()).hexdigest() + '.json'
                derived = root / name
                gold._new(derived, validation)
                details['current_output_validation'] = {'path': str(virtual / name), 'sha256': gold.sha(derived)}
    relation = result.get('configuration_relation')
    if relation is not None:
        relation['source'], relation['target'] = move(relation['source']), move(relation['target'])
    result['scorer'] = move(result['scorer'])
    gold.require(result['source']['metrics'] == packet['source']['metrics'],
                 'portable packet modified original metric provenance')
    gold._new(root / 'packet.json', result)
    gold._new(root / 'transport.json', {'format': 'chip-gold-rebind-reference-path-transport-v1',
        'files': list(copies.values()), 'original_metric_literal_preserved': True,
        'no_original_raw_file_was_rewritten': True})
    return result
