"""GDS admission and CPU-end OTQ discounted by historical qualification."""
import math
import re

from history_core import aggregate_history, digest_json, evaluation_identity

PATH = re.compile(r'/logs/agent/checkpoint_inputs/iter_([0-9]{3,})/layout[.]gds\Z')
HEX = re.compile(r'[0-9a-f]{64}\Z')
SCORING_POLICY_VERSION = 'history-qualification-cpu-end-v4'


def admission(rows, config, interval):
    start, end = interval['start'], interval['end']
    previous_seq, previous_cpu, previous_mono = 0, start['cpu_ns'], start['mono_ns']
    admitted, excluded = [], []
    iterations = set()
    if not isinstance(rows, list):
        raise ValueError('complete ledger must be a list')
    for row in rows:
        if (not isinstance(row, dict) or type(row.get('seq')) is not int or row['seq'] <= previous_seq
                or type(row.get('cpu_ns')) is not int or not previous_cpu <= row['cpu_ns'] <= end['cpu_ns']
                or type(row.get('mono_ns')) is not int or not previous_mono <= row['mono_ns'] <= end['mono_ns']
                or type(row.get('size')) is not int or row['size'] < 0
                or not isinstance(row.get('sha256'), str) or not HEX.fullmatch(row['sha256'])):
            raise ValueError('malformed or out-of-interval root stamp')
        previous_seq, previous_cpu, previous_mono = row['seq'], row['cpu_ns'], row['mono_ns']
        path = row.get('path')
        match = PATH.fullmatch(path) if isinstance(path, str) else None
        if match is None or f'iter_{int(match[1]):03d}' != 'iter_' + match[1]:
            excluded.append(dict(stamp=row, reason='not_a_checkpoint_path'))
            continue
        if len(admitted) >= config['budget_n']:
            excluded.append(dict(stamp=row, reason='submission_budget_exhausted'))
            continue
        iteration = int(match[1])
        if iteration in iterations:
            raise ValueError('duplicate stamped iteration')
        iterations.add(iteration)
        admitted.append(dict(iter=iteration, stamp=row, input_artifact_sha256=row['sha256'],
            work_cpu_ns=row['cpu_ns'] - start['cpu_ns'], bucket=0, checks=None))
    return dict(admitted=admitted, excluded=excluded)


def point_report(point, native, policy_sha, fixed):
    identity = evaluation_identity(point['input_artifact_sha256'], policy_sha, fixed)
    point['evaluation_id'] = identity
    inputs = dict(schema_version=1, input_artifact_sha256=point['input_artifact_sha256'],
                  check_policy_sha256=policy_sha, fixed_inputs=fixed)
    return dict(schema_version=1, check_policy_version='history-check-groups-v1',
        check_policy_sha256=policy_sha, input_artifact_sha256=point['input_artifact_sha256'],
        evaluation_inputs_sha256=identity, evaluation_inputs=inputs,
        grading_status=native['grading_status'], qualified=native['qualified'],
        functional=native['functional'], physical=native['physical'],
        metrics={'quality_ratio': native.get('quality_ratio')},
        axis_ratios=native.get('axis_ratios', {}), native_evidence_sha256=digest_json(native))


def aggregate(config, policy, history, final, interval, admitted_count, duplicates):
    if config.get('scoring_policy') != SCORING_POLICY_VERSION:
        raise ValueError('unsupported analog OTQ scoring policy')
    core = dict(budget_n=config['budget_n'], trajectory_axis='agent_cpu_end_v1',
        work_budget_enabled=False, work_slot_cpu_s=0,
        objective=dict(exponents={'quality_ratio': 1.0}, sum_abs_exponents=1.0),
        anchors=dict(oracle={'quality_ratio': 1.0}))
    result = aggregate_history(core, policy, history, final,
        check_policy_sha256=digest_json(policy), total_cpu_ns=interval['total_cpu_ns'],
        task_passed_threshold=1.01,
        admitted_history_count=admitted_count, duplicate_count=duplicates)
    # Reuse authenticated evidence validation and the CPU integral, but replace
    # the digital core's final-dependent scoring with whole-checkpoint counts.
    complete = result['score_available']
    count = result['unique_history_count']
    qualified = sum(point['qualified'] for point in result['checkpoint_checks']) if complete else None
    ratio = (qualified / count if count else 0.0) if complete else None
    raw = result['history_qualified_score'] * ratio if complete else None
    score = round(raw, 4) if complete else None
    result.pop('failure_alpha', None)
    result.pop('failure_multiplier', None)
    result.update(scoring_policy_version=SCORING_POLICY_VERSION,
        qualified_history_count=qualified, history_qualification_ratio=ratio,
        total_score_raw=raw, total_score=score,
        task_passed=complete and result['final_qualified'] and score >= result['task_passed_threshold'])
    result['agent_timing'] = interval
    result['otq_score'] = score if complete else None
    native = final.get('native')
    final_score = None
    if result['final_checks']['verified']:
        if final.get('archive_error'):
            final_score = 0.0
        elif native and native['grading_status'] == 'complete':
            value = native.get('final_score')
            if (type(value) in (int, float) and math.isfinite(value) and value >= 0
                    and (result['final_qualified'] or value == 0)):
                final_score = value
    if final_score is None:
        if not any(reason.startswith('final:') for reason in result['grading_errors']):
            result['grading_errors'].append('final:native_score_unavailable')
        result.update(grading_status='grading_error', score_available=False, final_qualified=False, task_passed=False)
    result['final_score'] = final_score
    result['final_quality_score'] = final_score
    result['final_score_available'] = final_score is not None
    result['otq_score_available'] = complete
    result['final_scoring_policy'] = 'direct-ratio-product-qualification-v3'
    return result
