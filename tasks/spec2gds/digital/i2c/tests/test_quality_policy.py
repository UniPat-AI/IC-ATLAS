"""Useful-work energy quality and final-independent historical qualification."""
import copy

import pytest
import grading_result
import history_scoring as SCORING

POLICY = dict(version='history-check-groups-static-ir-v2',
              functional=[dict(id='functional')], physical=[dict(id='physical')])
TIMING = {
    'operation_latency': dict(perf_ns=-1.0),
    'protocol_period': dict(effcp_ns=-1.0),
    'operation_cycles_times_period': dict(avg_op_cycles=-1.0, effcp_ns=-1.0),
    'fixed_payload_throughput': dict(payload_throughput_bytes_per_ns=1.0),
}
FIXED = dict(testbench='a' * 64, source='b' * 64)

def config(basis='operation_latency'):
    exponents = dict(TIMING[basis], die_area_um2=-1.0, benchmark_energy_nj=-1.0)
    reference = dict(die_area_um2=1000.0, perf_ns=8.0, effcp_ns=2.0,
                     avg_op_cycles=4.0, power_mw=10.0, benchmark_energy_nj=80.0,
                     payload_throughput_bytes_per_ns=0.125)
    return dict(budget_n=50, work_budget_enabled=False, work_slot_cpu_s=0,
        trajectory_axis='agent_cpu_end_v1', scoring_policy='history-qualification-cpu-end-v4',
        quality_policy='useful-work-energy-v2', objective=dict(exponents=exponents,
            performance_basis=basis, sum_abs_exponents=sum(map(abs, exponents.values()))),
        anchors=dict(oracle=reference, baseline=copy.deepcopy(reference)))


def point(scoring, cfg, fixed, index, clock, *, quality=1.0, fail=False,
          energy_missing=False, artifact=None):
    artifact = artifact or f'{index:064x}'
    policy_sha = scoring.digest_json(POLICY)
    identity = scoring.evaluation_identity(artifact, policy_sha, fixed)
    metrics = dict(cfg['anchors']['oracle'])
    metrics['die_area_um2'] /= quality
    if energy_missing:
        del metrics['benchmark_energy_nj']
    inputs = dict(schema_version=1, input_odb_sha256=artifact,
                  check_policy_sha256=policy_sha, fixed_inputs=fixed)
    report = dict(schema_version=1, check_policy_version='history-check-groups-static-ir-v2',
        check_policy_sha256=policy_sha, input_odb_sha256=artifact,
        evaluation_inputs_sha256=identity, evaluation_inputs=inputs,
        grading_status='complete', qualified=not fail, metrics=metrics,
        functional=[dict(id='functional', state='PASS')],
        physical=[dict(id='physical', state='FAIL' if fail else 'PASS')])
    return dict(iter=index, work_cpu_ns=clock, bucket=0, evaluation_id=identity,
                input_odb_sha256=artifact, checks=report)


def grade(cfg, history, final):
    return SCORING.aggregate_history(cfg, POLICY, history, final,
        check_policy_sha256=SCORING.digest_json(POLICY), total_cpu_ns=100)


@pytest.mark.parametrize('basis', TIMING)
def test_valid_quality_policy_uses_each_declared_performance_basis(basis):
    cfg = config(basis)
    exponents, reference = SCORING.objective(cfg)
    assert SCORING.point_quality(reference, exponents, reference) == 1.0
    energy_only = dict(reference, benchmark_energy_nj=reference['benchmark_energy_nj'] / 4)
    assert SCORING.point_quality(energy_only, exponents, reference) == pytest.approx(4)
    changed = dict(energy_only, die_area_um2=reference['die_area_um2'] / 2)
    assert SCORING.point_quality(changed, exponents, reference) == pytest.approx(8)


@pytest.mark.parametrize('basis', TIMING)
def test_previous_energy_policy_is_not_silently_reinterpreted(basis):
    cfg = config(basis)
    cfg['quality_policy'] = 'useful-work-energy-v1'
    cfg['objective']['exponents']['benchmark_energy_nj'] = -0.5
    cfg['objective']['sum_abs_exponents'] = sum(map(abs, cfg['objective']['exponents'].values()))
    with pytest.raises(ValueError, match='unsupported design quality policy'):
        SCORING.objective(cfg)


@pytest.mark.parametrize('basis', [*TIMING, 'task_config'])
@pytest.mark.parametrize('final_fails', [False, True])
def test_linear_energy_reaches_final_reward_and_independent_otq(basis, final_fails, tmp_path):
    if basis == 'task_config':
        cfg = copy.deepcopy(SCORING.TASK_SCORING_CONFIG)
    else:
        cfg = config(basis)
    history = [point(SCORING, cfg, FIXED, 1, 20),
               point(SCORING, cfg, FIXED, 2, 40, quality=100, fail=True)]
    history[0]['checks']['metrics']['benchmark_energy_nj'] /= 4
    final = point(SCORING, cfg, FIXED, 99, 100, quality=2, fail=final_fails)
    final['checks']['metrics']['benchmark_energy_nj'] /= 4
    result = grade(cfg, history, final)
    assert result['score_available']
    assert result['quality_policy_version'] == 'useful-work-energy-v2'
    assert result['unique_history_count'] == 2 and result['qualified_history_count'] == 1
    assert result['history_qualification_ratio'] == .5
    assert result['history_qualified_score'] == pytest.approx(3.2)
    assert result['otq_score'] == pytest.approx(1.6)
    assert result['final_quality_score'] == (0 if final_fails else pytest.approx(8))
    assert result['final_point_interval_cpu_ns'] == 0
    grading_result.write_json(tmp_path / 'rubric_result.json', result)
    published = grading_result.finalize(tmp_path, runner_rc=1 if final_fails else 0)
    assert published['score_available'] and not published['grading_errors']
    assert published['otq_score'] == pytest.approx(1.6)
    assert published['reward_metric'] == 'final_quality_score'
    assert published['reward_score'] == (0 if final_fails else pytest.approx(8))
    assert (tmp_path / 'reward.txt').read_text() == ('0.0000\n' if final_fails else '8.0000\n')


@pytest.mark.parametrize('invalid', [None, 0, -1, True, '1', float('nan'), float('inf')])
@pytest.mark.parametrize('key', ['die_area_um2', 'benchmark_energy_nj', 'perf_ns'])
def test_invalid_scored_candidate_metric_never_qualifies(key, invalid):
    cfg = config()
    checkpoint = point(SCORING, cfg, FIXED, 1, 20)
    checkpoint['checks']['metrics'][key] = invalid
    if key == 'perf_ns':
        checkpoint['checks']['metrics'].pop('effcp_ns')
    result = grade(cfg, [checkpoint], copy.deepcopy(checkpoint))
    assert result['score_available']
    assert result['qualified_history_count'] == 0
    assert result['otq_score'] == result['final_quality_score'] == 0


@pytest.mark.parametrize('key', ['die_area_um2', 'benchmark_energy_nj', 'perf_ns'])
def test_missing_scored_metric_no_cell_or_power_substitution(key):
    cfg = config()
    checkpoint = point(SCORING, cfg, FIXED, 1, 20)
    checkpoint['checks']['metrics'].pop(key)
    checkpoint['checks']['metrics'].update(area_um2=0.01, chip_area_um2=0.01, power_mw=0.01)
    if key == 'perf_ns':
        checkpoint['checks']['metrics'].pop('avg_op_cycles')
    result = grade(cfg, [checkpoint], copy.deepcopy(checkpoint))
    assert result['score_available']
    assert result['otq_score'] == result['final_quality_score'] == 0


@pytest.mark.parametrize('basis', TIMING)
@pytest.mark.parametrize('mutation', ['cell_area', 'power', 'missing_energy',
                                    'energy_sign', 'energy_weight', 'extra_metric',
                                    'wrong_performance', 'missing_performance_basis'])
def test_quality_schema_rejects_changed_dimensions_and_weights(basis, mutation):
    cfg = config(basis)
    exponents = cfg['objective']['exponents']
    if mutation == 'cell_area':
        exponents['area_um2'] = exponents.pop('die_area_um2')
    elif mutation == 'power':
        exponents['power_mw'] = exponents.pop('benchmark_energy_nj')
    elif mutation == 'missing_energy':
        exponents.pop('benchmark_energy_nj')
    elif mutation == 'energy_sign':
        exponents['benchmark_energy_nj'] = 0.5
    elif mutation == 'energy_weight':
        exponents['benchmark_energy_nj'] = -0.5
    elif mutation == 'extra_metric':
        exponents['power_mw'] = -0.5
    elif mutation == 'wrong_performance':
        cfg['objective']['performance_basis'] = 'operation_latency' if basis != 'operation_latency' else 'protocol_period'
    else:
        cfg['objective'].pop('performance_basis')
    cfg['objective']['sum_abs_exponents'] = sum(map(abs, exponents.values()))
    with pytest.raises(ValueError):
        SCORING.objective(cfg)


@pytest.mark.parametrize('basis', TIMING)
def test_idle_average_power_alone_cannot_improve_quality(basis):
    cfg = config(basis)
    exponents, reference = SCORING.objective(cfg)
    idle = dict(reference, power_mw=reference['power_mw'] / 1000)
    assert SCORING.point_quality(idle, exponents, reference) == 1
    for key, exponent in TIMING[basis].items():
        idle[key] *= 2 if exponent < 0 else .5
    assert SCORING.point_quality(idle, exponents, reference) < 1


@pytest.mark.parametrize('final_mode', ['pass', 'failed', 'missing', 'metric_missing', 'outer_gate'])
def test_final_qualification_does_not_discount_history(final_mode):
    cfg = config()
    history = [point(SCORING, cfg, FIXED, 1, 20, quality=2),
               point(SCORING, cfg, FIXED, 2, 40, quality=100, fail=True)]
    final = point(SCORING, cfg, FIXED, 99, 100, quality=9,
                  fail=final_mode == 'failed', energy_missing=final_mode == 'metric_missing')
    if final_mode == 'missing':
        final.update(checks=None, archive_error='known_missing_final')
    if final_mode == 'outer_gate':
        final['qualification_gate'] = False
    result = grade(cfg, history, final)
    assert result['score_available']
    assert result['history_qualification_ratio'] == .5
    assert result['history_qualified_score'] == pytest.approx(1.6)
    assert result['otq_score'] == .8
    assert result['final_quality_score'] == (pytest.approx(9) if final_mode == 'pass' else 0)
    assert result['final_point_interval_cpu_ns'] == 0


def test_unqualified_history_has_one_vote_and_no_quality():
    cfg = config()
    good = point(SCORING, cfg, FIXED, 1, 10, quality=2)
    bad = point(SCORING, cfg, FIXED, 2, 20, quality=100, energy_missing=True)
    result = grade(cfg, [good, bad], point(SCORING, cfg, FIXED, 99, 100))
    assert result['unique_history_count'] == 2 and result['qualified_history_count'] == 1
    assert result['history_qualified_score'] == pytest.approx(1.8)
    assert result['otq_score'] == .9
