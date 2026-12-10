"""Reference-only inheritance across the two exact independent-window schedules.

Keep the original measured metric, measurement ID and context literally intact.
Only the private outer entry may compare it with a current-context candidate.
No numerical scorer, simulator, driver, workload or measurement is replaced.
"""
from copy import deepcopy
from pathlib import Path

import baseline_rebind as base
import gold_production as gold

FORMAT = 'chip-independent-window-scheduler-reference-v1'
SCHEDULES = {
    '/opt/chip/native_cost.py': (
        '288ca623b98e5314abc65855fa8311d2a784247c63919ff5fa38884ba4b0fcac',
        '6b00a227c374f8f32ecb93d73f4e6f938aaefb6db6bbbd1247afa8214e02ffae'),
    '/opt/chip/whole_pin_delay25/official_whole_pin.py': (
        'e069c9f208c0f2c877d4c61fbc59063e9bf864f12a8139e6a9fcebfed400e2c2',
        'ff9860819a05ee75dfa51beef91d41dbb8b6dbc334d06ea9641450ef91260eec'),
}


def validate(packet, api):
    gold.require(type(packet) is dict and packet.get('format') == FORMAT and
                 packet.get('role') == 'reference_only', 'exact scheduler reference required')
    source, target = packet['source'], packet['target']
    gold.require(source['metrics_ref']['sha256'] ==
                 '4763e352a6e7b3f50b5ec30fce2e1c2a882d6d4aebfc2e22bcb3438833ab1d53' and
                 source['power_config']['sha256'] ==
                 'b4c5e1fcd0d3affb9847879c58854a4daf9f67967b77f811db6ac78a817360a6' and
                 source['power_plan']['sha256'] ==
                 '604cf9d3460575241cf1474e5b44dea18f59e1685b97816cac5be6bc674beb33',
                 'only the exact actual five-window baseline is inheritable')
    metric = base._doc(source['metrics_ref'])
    gold.require(metric == source['metrics'], 'original measured metric changed')
    old_plan, new_plan = base._doc(source['power_plan']), base._doc(target['power_plan'])
    old_cfg, new_cfg = base._doc(source['power_config']), base._doc(target['power_config'])
    registry = base._doc(packet['functional_registry'])
    binding = base._doc(packet['functional_binding'])
    # There are precisely two changed configuration leaves. Everything used by
    # the numerical/native workers, including all 1751 other pins, is identical.
    left, right = old_cfg['pinned_files'], new_cfg['pinned_files']
    gold.require(len(left) == len(right), 'scheduler migration changed dependency count')
    expected = {}
    for name, pair in SCHEDULES.items():
        indexes = [i for i, item in enumerate(left) if item['path'] == name]
        gold.require(len(indexes) == 1, 'unique original scheduler pin required')
        i = indexes[0]
        gold.require(left[i] == {'path': name, 'sha256': pair[0]} and
                     right[i] == {'path': name, 'sha256': pair[1]},
                     'unsupported scheduler source pair')
        code = packet['schedule_sources'][name]
        gold.require(code['source']['sha256'] == pair[0] and
                     code['target'] == right[i], 'scheduler source proof changed')
        base._path(code['source'])
        base._path(code['target'])
        expected['/pinned_files/' + str(i) + '/sha256'] = pair
    gold.require(base._diff(old_cfg, new_cfg) == expected,
                 'a non-scheduling power dependency changed')
    old_context, new_context = old_plan['direct_measurement_context'], new_plan['direct_measurement_context']
    gold.require(old_context['power_config_sha256'] == source['power_config']['sha256'] and
                 new_context['power_config_sha256'] == target['power_config']['sha256'],
                 'power contexts do not bind their complete configurations')
    gold.require(base._diff(old_context, new_context) == {
        '/power_config_sha256': (source['power_config']['sha256'], target['power_config']['sha256'])},
        'numerical context changed beyond the two exact scheduler pins')
    gold.require(old_plan['power_context_id'] == api.canonical_sha256(old_context) and
                 new_plan['power_context_id'] == api.canonical_sha256(new_context),
                 'invalid context identifiers')
    gold.require(base._diff(old_plan, new_plan) == {
        '/power_context_id': (old_plan['power_context_id'], new_plan['power_context_id']),
        '/direct_measurement_context/power_config_sha256': (
            source['power_config']['sha256'], target['power_config']['sha256'])},
        'fixed workload, time, window, model or library changed')
    ids = registry['expected_case_ids']
    api.validate_power_functional_plan(new_plan, registry, ids)
    summary = api.validate_metrics(metric, binding, old_plan, reference=True,
        functional_workload_evidence=registry, expected_functional_case_ids=ids)
    gold.require(packet['unchanged_scalar_measurements'] ==
                 {key: metric[key] for key in ('power', 'area', 'delay')},
                 'reference scalars changed')
    return metric, binding, registry, new_plan, summary


def wrap(api, scorer_ref, current_gold_check):
    """Adapt only the trusted reference packet; keep all original math functions."""
    original_validate, original_combine = api.validate_metrics, api.combine_score
    # A separate API object avoids changing any function used to validate the
    # original metric. The same current verified-netlist guard applies to both.
    reference_api = base.scoring_api(scorer_ref, current_gold_check)

    def validate_metrics(metrics, expected_functional_binding, workload_plan, reference=False,
            functional_workload_evidence=None, expected_functional_case_ids=None, configuration_id=None):
        if type(metrics) is not dict or metrics.get('format') != FORMAT:
            return original_validate(metrics, expected_functional_binding, workload_plan, reference,
                functional_workload_evidence, expected_functional_case_ids, configuration_id)
        gold.require(reference is True, 'scheduler packet is never candidate evidence')
        _, binding, registry, plan, summary = validate(metrics, reference_api)
        gold.require(binding == expected_functional_binding and registry == functional_workload_evidence and
                     registry['expected_case_ids'] == expected_functional_case_ids and plan == workload_plan and
                     (configuration_id is None or configuration_id == plan['configuration_id']),
                     'outer inputs differ from the exact scheduler reference')
        return summary

    def combine_score(functional_score, candidate_metrics=None, reference_metrics=None, policy=None,
            expected_functional_binding=None, reference_functional_binding=None,
            workload_plan=None, functional_workload_evidence=None, expected_functional_case_ids=None):
        if (functional_score != 1 or type(reference_metrics) is not dict or
                reference_metrics.get('format') != FORMAT):
            return original_combine(functional_score, candidate_metrics, reference_metrics, policy,
                expected_functional_binding, reference_functional_binding, workload_plan,
                functional_workload_evidence, expected_functional_case_ids)
        reference_summary = validate_metrics(reference_metrics, reference_functional_binding, workload_plan,
            reference=True, functional_workload_evidence=functional_workload_evidence,
            expected_functional_case_ids=expected_functional_case_ids)
        candidate_summary = original_validate(candidate_metrics, expected_functional_binding, workload_plan,
            functional_workload_evidence=functional_workload_evidence,
            expected_functional_case_ids=expected_functional_case_ids)
        reference = reference_metrics['source']['metrics']
        gold.require(candidate_metrics['ad_context_id'] == reference['ad_context_id'],
                     'candidate/reference A/D contexts differ')
        result = api.score_numeric_product(functional_score, candidate_metrics, reference, policy)
        result.pop('evidence_scope')
        result.update(format='chip-ppa-score-v4', candidate_metrics=candidate_metrics,
            reference_metrics=reference, candidate_power_summary=candidate_summary,
            reference_power_summary=reference_summary,
            evidence_scope='exact_independent_window_schedule_reference_inheritance',
            original_reference_measurement_id=reference['measurement_id'],
            source_power_context_id=reference['power_context_id'],
            target_power_context_id=workload_plan['power_context_id'],
            reference_schedule_bridge=deepcopy(reference_metrics))
        return result

    api.validate_metrics, api.combine_score = validate_metrics, combine_score
    return api
