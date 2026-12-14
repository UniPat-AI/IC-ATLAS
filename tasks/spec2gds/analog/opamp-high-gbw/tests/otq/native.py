"""Observe native grading with explicit qualification and direct ratio quality."""
import argparse
from contextlib import ExitStack
import functools
import importlib
import math
import os
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import read_json, sha, write_json
from entry_environment import native_environment

PHYSICAL = ('gds_identity', 'native_drc', 'physical_ports', 'extracted_interface')


def modules(tests):
    tests = Path(tests).resolve()
    previous = sys.modules.get('perf_lib')
    if previous is not None and Path(previous.__file__).parent != tests:
        raise ValueError('each task native verifier requires a separate process')
    sys.path.insert(0, str(tests))
    return tuple(importlib.import_module(name) for name in
                 ('perf_lib', 'verify_lib', 'continuous_score', 'candidate_fault'))


def specification(perf, tests):
    axes, gates, *_ = perf._spec(Path(tests) / 'perf_spec.txt')
    return axes, gates


def describe(tests):
    perf, _, _, _ = modules(tests)
    axes, gates = specification(perf, tests)
    if not gates:
        raise ValueError('empty functional gate registry')
    return dict(check_policy_version='history-check-groups-v1',
        functional=[dict(id=f'{i}:{key}:{kind}', metric=key, kind=kind,
            bounds=[v if math.isfinite(v) else str(v) for v in bounds])
            for i, (key, kind, bounds) in enumerate(gates)],
        physical=[dict(id=key) for key in PHYSICAL],
        axes={name: dict(metric=values[0], direction=values[1], transform=values[2],
                         domain=values[3]) for name, values in axes.items()})


def ratio_product(ratios, score):
    # The history quality is the same weighted product the final reward uses.
    if not ratios or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
                         for v in ratios.values()):
        raise ValueError('invalid observed native ratios')
    if any(v == 0 for v in ratios.values()):
        return 0.0
    try:
        result = score.weighted_product(ratios)
    except OverflowError as error:
        raise ValueError('quality product outside finite positive range') from error
    if not math.isfinite(result) or result <= 0:
        raise ValueError('quality product outside finite positive range')
    return result


def physical_groups(record, legal):
    flags = [record.get('drawn_bbox_area_um2', 0) > 0 and record.get('input_contract', {}).get('status') == 'pass',
             record.get('drc_violations') == 0 and record.get('full_drc', {}).get('status') == 'pass',
             record.get('physical_ports_passed') is True,
             record.get('pdk_extraction_passed') is True]
    if legal and not all(flags):
        raise ValueError('physical pass lacks complete native evidence')
    failed = False
    groups = []
    for key, passed in zip(PHYSICAL, flags):
        state = 'PASS' if passed else 'NOT_RUN'
        if legal is False and not passed and not failed:
            state, failed = 'FAIL', True
        groups.append(dict(id=key, state=state))
    return groups


def clean_values(values):
    return {key: value if type(value) not in (int, float) or math.isfinite(value) else None
            for key, value in values.items()}


def functional_groups(perf, values, gates, policy):
    if hasattr(perf, 'function_result'):
        passed, messages = perf.function_result(values)
    else:
        passed, messages = perf._check_gates(values, gates)
    if len(messages) < len(gates):
        raise ValueError('native functional report is incomplete')
    groups = []
    for entry, gate, message in zip(policy['functional'], gates, messages):
        if not message.startswith('function ' + gate[0] + ': '):
            raise ValueError('native functional report order or metric differs')
        suffix = message.rsplit(' -> ', 1)[-1]
        if suffix not in ('pass', 'FAIL'):
            raise ValueError('native functional report has no explicit verdict')
        groups.append(dict(id=entry['id'], state='PASS' if suffix == 'pass' else 'FAIL', reason=message))
    if all(group['state'] == 'PASS' for group in groups) != passed:
        raise ValueError('native aggregate and per-gate qualification differ')
    return groups


def measure(tests, gds, output):
    with native_environment(tests) as environment:
        return _measure(tests, gds, output, environment)


def _measure(tests, gds, output, environment):
    tests, gds, output = Path(tests).resolve(), Path(gds).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    perf, verifier, score, attribution = modules(tests)
    policy = describe(tests)
    _, gates = specification(perf, tests)
    pair_owner = perf if hasattr(perf, 'measure_pair') else perf.measurement
    original_grade, original_pair, original_combine = verifier.grade, pair_owner.measure_pair, verifier.combine
    observed = {}
    result = dict(grading_status='grading_error', qualified=False, final_score=None,
        entry_environment=environment,
        artifact_sha256=sha(gds), functional=[dict(id=g['id'], state='NOT_RUN') for g in policy['functional']],
        physical=[dict(id=key, state='NOT_RUN') for key in PHYSICAL],
        native_sources={name: sha(tests / name) for name in
                        ('verify_lib.py', 'perf_lib.py', 'continuous_score.py', 'candidate_fault.py')})

    def pair(*args, **kwargs):
        value = original_pair(*args, **kwargs)
        observed['candidate'], observed['oracle'] = dict(value[0]), dict(value[1])
        observed['reuse'] = value[4]
        return value

    def combine(*args, **kwargs):
        value = original_combine(*args, **kwargs)
        observed['ratios'] = dict(args[2] if len(args) > 2 else kwargs['axes'])
        return value

    def export(work, report):
        return original_export(work, report, destination=str(output / 'physical_export'))

    original_export = verifier.export_physical_audit
    old_evidence = os.environ.get('PERF_EVIDENCE_DIR')
    os.environ['PERF_EVIDENCE_DIR'] = str(output / 'electrical_evidence')
    try:
        # These observers only retain returned evidence. The upstream grade,
        # simulation arguments, exception attribution and final formula execute unchanged.
        with ExitStack() as stack:
            stack.enter_context(patch.object(pair_owner, 'measure_pair', pair))
            stack.enter_context(patch.object(verifier, 'combine', combine))
            stack.enter_context(patch.object(verifier, 'export_physical_audit', export))
            stack.enter_context(patch.object(verifier, 'grade', functools.partial(
                original_grade, app_dir=str(gds.parent), work_dir=str(output / 'physical'))))
            legal, final_score, report, fault = attribution.grade_with_attribution(legal_fault_score=0.0)
        if (type(legal) is not bool or type(final_score) not in (int, float)
                or not math.isfinite(final_score) or final_score < 0
                or (not legal and final_score != 0)):
            raise ValueError('native grade returned an invalid verdict')
        (output / 'report.txt').write_text('\n'.join(report) + '\n')
        path = output / 'physical/physical_checks.actual.json'
        record = read_json(path) if path.exists() else {}
        result['physical'] = physical_groups(record, legal)
        if 'candidate' in observed:
            result['candidate_metrics'] = clean_values(observed['candidate'])
            result['oracle_metrics'] = clean_values(observed['oracle'])
            result['oracle_reuse'] = observed['reuse']
            result['functional'] = functional_groups(perf, observed['candidate'], gates, policy)
        functional_passed = verifier.FUNCTIONAL_STAGE['passed']
        if legal and type(functional_passed) is not bool:
            raise ValueError('native grade lacks an explicit functional verdict')
        qualified = legal and functional_passed is True
        if not qualified and final_score != 0:
            raise ValueError('unqualified native grade has a nonzero score')
        ratios = observed.get('ratios', {})
        quality = ratio_product(ratios, score) if qualified else 0.0
        if qualified and (not all(g['state'] == 'PASS' for g in result['functional'])
                          or score.combine(True, True, ratios) != final_score):
            raise ValueError('observed checks or ratios differ from the native final grade')
        result.update(grading_status='complete', qualified=qualified and quality > 0,
            native_qualification_passed=qualified, physical_passed=legal,
            final_score=float(final_score), quality_ratio=quality, axis_ratios=ratios,
            fault_attribution=fault, final_scoring_policy='direct-ratio-product-qualification-v3')
    except Exception as error:
        result['error'] = dict(type=type(error).__name__, message=str(error))
    finally:
        if old_evidence is None:
            os.environ.pop('PERF_EVIDENCE_DIR', None)
        else:
            os.environ['PERF_EVIDENCE_DIR'] = old_evidence
        if sha(gds) != result['artifact_sha256']:
            result.update(grading_status='grading_error', qualified=False,
                          error=dict(type='artifact_changed', message='frozen GDS changed'))
        write_json(output / 'native.json', result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('describe', 'measure'))
    parser.add_argument('--tests', type=Path, required=True)
    parser.add_argument('--gds', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.command == 'describe':
        import json
        print(json.dumps(describe(args.tests)))
    else:
        result = measure(args.tests, args.gds, args.output)
        raise SystemExit(0 if result['grading_status'] == 'complete' else 65)


if __name__ == '__main__':
    main()
