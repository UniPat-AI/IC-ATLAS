"""Exact official r1/r2 native manifest comparison; measured contexts remain distinct."""
import copy
import hashlib
import importlib.util
from pathlib import Path
import sys

SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
OLD_MANIFEST_SHA = 'c47287ae88c13e39251e126607f1aaec3b084e8271830be949e4adcff46f3064'
NEW_MANIFEST_SHA = 'acd8eb06b84bbd67c9a6cf2cb62df65f6311ae3d9e74f53bf9bfab18dff9d2ed'
DESCRIPTOR_SHA = '9c317d7367136366797a9840c8bab5376486fe7c88cdf091fa7e4c182291bf91'
MANIFEST_PATH = '/opt/ppa-cad/native-runtime-manifest.json'
AD_ENGINE_SHA = '87180ba32e60133861ca20fc9b822db3630a7828e93ab351d5880ec1dd69ac16'
ABC_SHA = '9a47b87ed0f705246d61b289669c5540a42f31203da2c7971e35baed9fdfb4cf'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


core = sys.modules.get('ppa_scoring')
_path = Path(core.__file__) if core is not None else Path(__file__).with_name('ppa_scoring.py')
if sha(_path) != SCORER_SHA:
    raise ValueError('scoring implementation checksum mismatch')
if core is None:
    _spec = importlib.util.spec_from_file_location('_manifest_context_product_v5', _path)
    core = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(core)


def require(value, message):
    if not value:
        raise core.ScoringError(message)


def validate_native_manifests(old, new, refs):
    require(refs['old_manifest']['sha256'] == OLD_MANIFEST_SHA
        and refs['new_manifest']['sha256'] == NEW_MANIFEST_SHA
        and refs['descriptor']['sha256'] == DESCRIPTOR_SHA,
        'only the independently approved official native manifest pair is admitted')
    left = {r['path']:r for r in old['entries']}
    right = {r['path']:r for r in new['entries']}
    require(len(left) == len(old['entries']) == 1181 and len(right) == len(new['entries']) == 1182,
        'native node inventory incomplete or duplicated')
    require(all(right.get(k) == v for k,v in left.items()), 'native original node bytes/type/mode/link changed')
    alias = dict(path='lib/yosys-abc', type='symlink', mode=511, target='../bin/yosys-abc')
    require(set(right) - set(left) == {'lib/yosys-abc'} and right['lib/yosys-abc'] == alias,
        'unexpected native node or ABC alias target')
    require(left['bin/yosys-abc']['sha256'] == ABC_SHA
        and old['native_entrypoints'] == new['native_entrypoints']
        and old['external_OS_requirements'] == new['external_OS_requirements']
        and old['image_prefix'] == new['image_prefix'] == '/opt/ppa-cad',
        'native entrypoint, OS requirement or actual ABC wrapper differs')
    return dict(original_nodes=1181, target_nodes=1182, original_payloads_unchanged=True,
        only_added_alias=alias)


def validate_config_contexts(source, target):
    old, new = source['power_config'], target['power_config']
    expected = copy.deepcopy(old)
    changes = 0
    for row in expected['pinned_files']:
        if row['path'] == MANIFEST_PATH:
            require(row['sha256'] == OLD_MANIFEST_SHA, 'unexpected original manifest pin')
            row['sha256'] = NEW_MANIFEST_SHA
            changes += 1
    require(changes == 1 and len(old['pinned_files']) == len(new['pinned_files']) == 1738
        and expected == new, 'native comparison permits exactly one indexed manifest pin replacement')
    old_AD = source['metrics']['context_document']
    new_AD = target['ad_context_document']
    expected_AD = copy.deepcopy(old_AD)
    replacements = 0
    for row in expected_AD['config']['pinned_files']:
        if row.get('sha256') == OLD_MANIFEST_SHA:
            row['sha256'] = NEW_MANIFEST_SHA
            replacements += 1
    require(replacements == 1 and expected_AD == new_AD
        and old_AD.get('runner_sha256') == new_AD.get('runner_sha256') == AD_ENGINE_SHA
        and old_AD.get('method') == new_AD.get('method') == 'fixed-liberty-direct-submitted-netlist-opensta-v1',
        'native actual AD source/conditions differ beyond the exact manifest identity')
    require(core.canonical_sha256(old_AD) == source['metrics']['ad_context_id']
        and source['metrics']['context_id'] == source['metrics']['ad_context_id'],
        'original AD context identity differs')
    ignored = {'source_plan', 'power_context_id', 'direct_measurement_context'}
    require(source['power_plan']['source_plan']['sha256'] == target['power_plan']['source_plan']['sha256'],
        'native comparison changed the original source-plan bytes')
    require({k:v for k,v in source['power_plan'].items() if k not in ignored}
        == {k:v for k,v in target['power_plan'].items() if k not in ignored},
        'native comparison changed a fixed P case/input/gold/window/registry')
    contexts = []
    for side in (source, target):
        plan = side['power_plan']; config = side['power_config']; context = plan['direct_measurement_context']
        require(core.canonical_sha256(context) == plan['power_context_id']
            and context.get('format') == 'chip-direct-netlist-power-context-v1'
            and context.get('method') == 'native-direct-submitted-netlist-own-vcd-consumed-activity-v1'
            and context.get('power_config_sha256') == side['refs']['power_config']['sha256']
            and context.get('scorer_sha256') == SCORER_SHA
            and context.get('library_sha256') == config['liberty']['sha256'] == plan['library_sha256']
            and context.get('constraints_sha256') == core.canonical_sha256(config['constraints']) == plan['constraints_sha256']
            and context.get('fixed_cell_model_sha256') == config['simulation_model']['sha256']
            and context.get('sta_payload_sha256') == config['sta_payload']['sha256']
            and context.get('direct_runtime_sha256') == {k:v['sha256'] for k,v in config['direct_netlist_runtime'].items()},
            'native P context does not bind its exact actual configuration')
        contexts.append({k:v for k,v in context.items() if k != 'power_config_sha256'})
    require(contexts[0] == contexts[1], 'native P runtime/numerical settings differ')
    return dict(source_AD_context_id=source['metrics']['ad_context_id'],
        target_AD_context_id=core.canonical_sha256(new_AD),
        source_P_context_id=source['power_plan']['power_context_id'],
        target_P_context_id=target['power_plan']['power_context_id'], original_contexts_rewritten=False)


def validate_reference(packet, *, target_workload_plan=None, target_registry=None,
        target_binding=None, expected_case_ids=None, target_power_config=None,
        target_power_config_sha256=None):
    require(packet.get('format') == 'chip-native-manifest-context-reference-v1'
        and packet.get('reference_only') is True, 'explicit manifest-only reference packet required')
    require(packet['implementation']['sha256'] == sha(__file__)
        and packet['reference_id'] == core.canonical_sha256({k:v for k,v in packet.items() if k != 'reference_id'}),
        'manifest-only reference implementation/identity differs')
    native = validate_native_manifests(packet['old_manifest'], packet['new_manifest'], packet['transport_refs'])
    descriptor = packet['descriptor']
    pinned = descriptor['pinned_files']
    expected_pins = {'/opt/ppa-cad/' + row['path']: row['sha256']
        for row in packet['new_manifest']['entries'] if row['type'] == 'regular'}
    expected_pins[MANIFEST_PATH] = NEW_MANIFEST_SHA
    require(len(pinned) == len({r['path'] for r in pinned}) == 1068
        and {r['path']:r['sha256'] for r in pinned} == expected_pins,
        'corrected descriptor does not bind all unchanged native regular files and the new manifest')
    source, target = packet['source'], packet['target']
    contexts = validate_config_contexts(source, target)
    ids = packet['expected_case_ids']; registry = packet['registry']; binding = packet['reference_functional_binding']
    summary = core.validate_metrics(source['metrics'], binding, source['power_plan'], reference=True,
        functional_workload_evidence=registry, expected_functional_case_ids=ids)
    core.validate_power_functional_plan(target['power_plan'], registry, ids)
    require(source['metrics']['measurement_id'] == core.canonical_sha256(
        {k:v for k,v in source['metrics'].items() if k != 'measurement_id'}), 'original metric identity changed')
    for passed, actual, name in [(target_workload_plan, target['power_plan'], 'plan'),
        (target_registry, registry, 'registry'), (target_binding, binding, 'reference F binding'),
        (expected_case_ids, ids, 'case IDs'), (target_power_config, target['power_config'], 'P config'),
        (target_power_config_sha256, target['refs']['power_config']['sha256'], 'P config SHA')]:
        if passed is not None: require(passed == actual, 'entry differs from native manifest comparison ' + name)
    return dict(format='chip-native-manifest-comparison-validation-v1', qualified=True,
        native_transport=native, comparison_context=contexts, original_power_summary=summary,
        reference_id=packet['reference_id'], source_metric_retagged=False)


def combine_score(functional_score, candidate_metrics=None, reference_metrics=None, policy=None,
        expected_functional_binding=None, reference_functional_binding=None, workload_plan=None,
        functional_workload_evidence=None, expected_functional_case_ids=None,
        candidate_power_config=None, candidate_power_config_sha256=None, source_artifacts=None):
    if functional_score != 1:
        return core.combine_score(functional_score, policy=policy)
    core.validate_policy(policy)
    relation = validate_reference(reference_metrics, target_workload_plan=workload_plan,
        target_registry=functional_workload_evidence, target_binding=reference_functional_binding,
        expected_case_ids=expected_functional_case_ids, target_power_config=candidate_power_config,
        target_power_config_sha256=candidate_power_config_sha256)
    summary = core.validate_metrics(candidate_metrics, expected_functional_binding, workload_plan,
        functional_workload_evidence=functional_workload_evidence, expected_functional_case_ids=expected_functional_case_ids)
    expected_AD = reference_metrics['target']['ad_context_document']
    require(candidate_metrics['context_document'] == expected_AD
        and candidate_metrics['ad_context_id'] == candidate_metrics['context_id'] == core.canonical_sha256(expected_AD)
        and candidate_metrics['ad_engine_sha256'] == AD_ENGINE_SHA,
        'candidate actual AD context differs from approved manifest-only target')
    result = core.score_numeric_product(1, candidate_metrics, reference_metrics['source']['metrics'], policy)
    result.pop('evidence_scope')
    result.update(format='chip-native-manifest-context-score-v1', candidate_metrics=candidate_metrics,
        reference_metrics=reference_metrics, reference_validation=relation,
        candidate_power_summary=summary, reference_power_summary=relation['original_power_summary'],
        source_artifacts=source_artifacts)
    return result
