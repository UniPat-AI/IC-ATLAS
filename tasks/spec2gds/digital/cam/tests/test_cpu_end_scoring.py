"""Current task policy: whole-checkpoint discount and measured die-area quality."""
import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import grading_result
import history_runtime
import history_scoring as scoring

TESTS = Path(__file__).resolve().parent
TASK_CONFIG = TESTS.parent / 'task.toml'
CONFIG = scoring.TASK_SCORING_CONFIG
REFERENCE = CONFIG['anchors']['oracle']
POLICY = dict(version=scoring.CHECK_POLICY_VERSION,
              functional=[{'id': 'f1'}, {'id': 'f2'}], physical=[{'id': 'p1'}, {'id': 'p2'}])
POLICY_SHA = scoring.digest_json(POLICY)
FIXED = dict(task_config=hashlib.sha256(TASK_CONFIG.read_bytes()).hexdigest(),
             scoring_policy=hashlib.sha256((TESTS / 'history_scoring.py').read_bytes()).hexdigest())
VERSION = 'history-qualification-cpu-end-v4'


def point(index, clock, quality=2.0, fail=None, artifact=None):
    artifact = artifact or f'{index:064x}'
    identity = scoring.evaluation_identity(artifact, POLICY_SHA, FIXED)
    metrics = dict(REFERENCE, die_area_um2=REFERENCE['die_area_um2'] / quality)
    report = dict(schema_version=1, check_policy_version=scoring.CHECK_POLICY_VERSION,
        check_policy_sha256=POLICY_SHA, input_odb_sha256=artifact,
        evaluation_inputs_sha256=identity,
        evaluation_inputs=dict(schema_version=1, input_odb_sha256=artifact,
                               check_policy_sha256=POLICY_SHA, fixed_inputs=FIXED),
        grading_status='complete', qualified=fail is None, metrics=metrics,
        functional=[dict(id=g['id'], state='FAIL' if g['id'] == fail else 'PASS') for g in POLICY['functional']],
        physical=[dict(id=g['id'], state='FAIL' if g['id'] == fail else 'PASS') for g in POLICY['physical']])
    return dict(iter=index, work_cpu_ns=clock, bucket=0, input_odb_sha256=artifact,
                evaluation_id=identity, checks=report)


def grade(history, final=None, total=100, **kwargs):
    return scoring.aggregate_history(CONFIG, POLICY, history, final or point(99, total),
        check_policy_sha256=POLICY_SHA, total_cpu_ns=total, **kwargs)


@pytest.mark.parametrize('final_fails', [False, True])
def test_three_of_five_example_independent_of_final(final_fails):
    history = [point(1, 20, 1.5), point(2, 30, 1), point(3, 40, .5),
               point(4, 50, 100, 'f1'), point(5, 60, 100, 'p1')]
    result = grade(history, point(99, 100, 10, 'f1' if final_fails else None))
    assert result['scoring_policy_version'] == VERSION
    assert result['history_qualified_score'] == pytest.approx(1.2)
    assert result['qualified_history_count'] == 3 and result['unique_history_count'] == 5
    assert result['history_qualification_ratio'] == .6
    assert result['total_score_raw'] == pytest.approx(.72)
    assert result['otq_score'] == result['total_score'] == .72
    assert result['final_quality_score'] == (0 if final_fails else pytest.approx(10))
    assert 'failure_multiplier' not in result and 'failure_alpha' not in result
    assert result['task_passed'] is False


def test_die_area_controls_history_and_final_cell_area_is_diagnostic():
    first, final = point(1, 20), point(99, 100, 4)
    result = grade([first], final)
    for item in (first, final):
        item['checks']['metrics'].update(area_um2=1e12, chip_area_um2=1e12)
    repeated = grade([first], final)
    assert repeated['total_score'] == result['total_score'] == 1.6
    assert repeated['final_quality_score'] == result['final_quality_score'] == pytest.approx(4)
    first['checks']['metrics']['die_area_um2'] *= 2
    final['checks']['metrics']['die_area_um2'] *= 2
    changed = grade([first], final)
    assert changed['total_score'] == .8
    assert changed['final_quality_score'] == pytest.approx(2)


def test_baseline_is_the_reference_for_energy_scoring():
    exponents, reference = scoring.objective(CONFIG)
    assert reference == CONFIG['anchors']['baseline'] == CONFIG['anchors']['oracle']
    assert reference['benchmark_energy_nj'] == pytest.approx(reference['power_mw'] * 800 / 1000)
    assert scoring.point_quality(reference, exponents, reference) == 1
    assert scoring.scoring_reference({'baseline': reference, 'oracle': {}}) is reference


def test_baseline_matches_reference_and_weaker_design_still_qualifies():
    baseline = grade([point(1, 0, 1)], point(99, 100, 1))
    assert baseline['total_score'] == baseline['final_quality_score'] == 1
    weaker = grade([point(1, 20, .5)])
    assert weaker['qualified_history_count'] == 1
    assert weaker['history_qualification_ratio'] == 1 and weaker['total_score'] == .4


@pytest.mark.parametrize('invalid', [None, 0, -1, float('nan'), float('inf'), True])
def test_invalid_die_area_never_falls_back_to_cell_area(invalid):
    item = point(1, 20)
    item['checks']['metrics']['die_area_um2'] = invalid
    item['checks']['metrics'].update(area_um2=1.0, chip_area_um2=1.0)
    result = grade([item], copy.deepcopy(item))
    assert result['score_available']
    assert result['qualified_history_count'] == 0
    assert result['total_score'] == result['final_quality_score'] == 0


@pytest.mark.parametrize('failure', ['f1', 'p1', 'missing', 'damaged'])
def test_failed_checkpoint_contributes_one_denominator_vote(failure):
    bad = point(2, 40, fail=failure if failure in ('f1', 'p1') else None)
    if failure in ('missing', 'damaged'):
        bad.update(checks=None, archive_error=failure + ' submitted archive')
    result = grade([point(1, 20), bad])
    assert result['history_qualified_score'] == pytest.approx(1.6)
    assert result['history_qualification_ratio'] == .5
    assert result['total_score'] == .8


def test_duplicate_and_final_do_not_add_history_votes():
    first = point(1, 20)
    duplicate = dict(copy.deepcopy(first), iter=3, work_cpu_ns=60)
    result = grade([first, point(2, 40, fail='p1'), duplicate], copy.deepcopy(first))
    assert result['admitted_history_count'] == 3 and result['duplicate_count'] == 1
    assert result['unique_history_count'] == 2 and result['qualified_history_count'] == 1
    assert result['total_score'] == .8


@pytest.mark.parametrize('history', [[], [point(1, 100)], [point(1, 20, fail='f1')]])
def test_zero_trajectory_cases(history):
    result = grade(history)
    assert result['score_available'] and result['total_score'] == 0
    assert result['final_point_interval_cpu_ns'] == 0


@pytest.mark.parametrize('error', ['missing_report', 'infrastructure', 'binding', 'clock', 'end_clock'])
def test_unknown_evidence_is_unavailable_not_a_design_failure(error):
    item = point(2, 40)
    total = 100
    if error == 'missing_report':
        item['checks'] = None
    elif error == 'infrastructure':
        item['checks']['physical'][0]['state'] = 'ERROR'
    elif error == 'binding':
        item['checks']['input_odb_sha256'] = 'e' * 64
    elif error == 'clock':
        item['work_cpu_ns'] = 101
    else:
        total = None
    result = grade([point(1, 20), item], total=total)
    assert not result['score_available'] and result['grading_errors']
    assert result['unique_history_count'] == 2
    assert result['qualified_history_count'] is None and result['history_qualification_ratio'] is None
    assert result['otq_score'] is None and result['total_score_raw'] is None


def test_task_pass_requires_final_and_discounted_threshold():
    history = [point(1, 20)]
    assert grade(history)['task_passed']
    failed = grade(history, point(99, 100, fail='f1'))
    assert failed['total_score'] == 1.6 and not failed['task_passed']
    history.append(point(2, 40, fail='f1'))
    assert grade(history)['total_score'] == .8 and not grade(history)['task_passed']


def test_previous_explicit_policy_is_not_silently_reinterpreted():
    with pytest.raises(ValueError, match='unsupported CPU-end scoring policy'):
        scoring.aggregate_history(dict(CONFIG, scoring_policy='history-check-product-cpu-end-v3'),
            POLICY, [], point(99, 100), check_policy_sha256=POLICY_SHA, total_cpu_ns=100)


def test_root_config_and_published_objective():
    task = TESTS.parent
    assert CONFIG['scoring_policy'] == VERSION
    assert CONFIG['objective']['exponents']['die_area_um2'] == -1
    assert 'area_um2' not in CONFIG['objective']['exponents']
    assert 'chip_area_um2' not in CONFIG['objective']['exponents']
    assert 'die_area_um2' in CONFIG['objective']['formula']
    for relative in ('tests/task.toml', 'tests/measure/task.toml'):
        assert not (task / relative).exists()
    for anchor in CONFIG['anchors'].values():
        assert anchor['die_area_um2'] > 0
    instruction = (task / 'instruction.md').read_text()
    assert VERSION in instruction and 'OTQ = H * R_hist' in instruction
    assert 'excludes filler' not in instruction


def test_runtime_to_reward_uses_new_policy(monkeypatch, tmp_path):
    temporary = tmp_path / 'grade'
    temporary.mkdir()
    output = tmp_path / 'output'
    archive = tmp_path / 'checkpoint_inputs'
    points, stamps = {}, []
    for index, clock, fail in [(1, 20, None), (2, 40, 'f1')]:
        path = archive / f'iter_{index:03d}/out/6_final.odb'
        path.parent.mkdir(parents=True)
        path.write_bytes(str(index).encode())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        points[index] = point(index, clock, fail=fail, artifact=digest)
        stamps.append(dict(seq=index, cpu_ns=1000 + clock, sha256=digest, path=str(path)))
    final = tmp_path / 'final.odb'
    final.write_bytes(b'final')
    final_point = point(99, 100, artifact=hashlib.sha256(final.read_bytes()).hexdigest())
    history_runtime.write_json(temporary / 'backend_final/checkpoint_checks.json', final_point['checks'])
    monkeypatch.setenv('IC_ATLAS_GRADE_TMP', str(temporary))
    monkeypatch.setattr(history_runtime, 'read_agent_interval', lambda: dict(
        start=dict(cpu_ns=1000, mono_ns=1000), end=dict(cpu_ns=1100, mono_ns=2000), total_cpu_ns=100))
    kernel = SimpleNamespace(sha256_file=lambda p: hashlib.sha256(p.read_bytes()).hexdigest(),
        verify_archive=lambda candidate, stamp, root: None)
    work = SimpleNamespace(source='ledger', ledger={'state': 'read'}, malformed_lines=0,
                           stamps=stamps, archive_root=archive, total_ns=None)
    aggregation = yaml.safe_load((TESTS / 'rubric.yaml').read_text())['aggregation']
    context = dict(policy=POLICY, policy_sha256=POLICY_SHA, fixed_inputs=FIXED)
    calls = []
    def measure(cp):
        calls.append(cp['iter'])
        return ({}, True, True, {'checkpoint_checks': points[cp['iter']]['checks']})
    result = history_runtime.evaluate_history(CONFIG, aggregation, context, work, measure,
        kernel, True, final_odb=final, output_dir=output)
    assert calls == [1, 2] and result['total_score'] == .8
    assert result['history_qualification_ratio'] == .5
    history_runtime.write_json(output / 'rubric_result.json', result)
    published = grading_result.finalize(output, runner_rc=1)
    assert published['score_available'] and (output / 'reward.txt').read_text() == '2.0000\n'
    assert published['total_score'] == .8 and published['otq_score'] == .8
    assert published['final_quality_score'] == pytest.approx(2)
    broken = grading_result.finalize(output, runner_rc=65)
    assert not broken['score_available'] and broken['otq_score'] is None
