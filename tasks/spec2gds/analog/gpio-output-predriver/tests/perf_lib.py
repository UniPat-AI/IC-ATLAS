"""Score adapter for the common GPIO observation superset.

score_observations is pure calculation. score() calls the same canonical
measure_pair implementation for both input/score policies.
"""
import json
import math
import os
from pathlib import Path
import tempfile

from perf.measurement import InvalidPEXError, InvalidPerfError, run as _run, measure_pair, validate_observation, validate_oracle
from perf.functional_checks import check_gates as _check_gates, require_gate_contract
from continuous_score import finite, normalized_axis, transform, gds_content_identity

_PERF_DIRS = ('/tests/perf', '/app/perf', '/opt/perf')
_SPEC_CANDIDATES = ('/tests/perf_spec.txt', '/app/perf_spec.txt', '/opt/perf_spec.txt')

def _spec(path=None):
    path = Path(path) if path else next((Path(p) for p in _SPEC_CANDIDATES if Path(p).is_file()), None)
    if path is None:
        raise InvalidPerfError('Missing continuous scoring specification')
    metrics, gates, resolutions, bench = {}, [], {}, None
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        row = raw.split('#', 1)[0].split()
        if not row:
            continue
        try:
            if row[0] == 'metric' and len(row) == 6:
                _, axis, key, direction, kind, domain = row
                if axis == 'area' or axis in metrics or direction not in ('lower', 'higher', 'target'):
                    raise ValueError('Duplicate/reserved axis or invalid direction')
                if kind not in ('identity', 'magnitude', 'db20'):
                    raise ValueError('Unknown transform')
                if domain not in ('positive', 'nonnegative'):
                    raise ValueError('Unknown physical measurement domain')
                metrics[axis] = (key, direction, kind, domain)
            elif row[0] == 'resolution' and len(row) == 3:
                axis, delta = row[1], float(row[2])
                if axis in resolutions or not finite(delta) or delta <= 0:
                    raise ValueError('Resolution must be a unique finite positive physical value')
                resolutions[axis] = delta
            elif row[0] == 'bench_gds' and len(row) == 2 and bench is None:
                bench = str(path.resolve().parent / row[1])
            elif row[0] == 'gate' and len(row) == 3 and row[2] == 'positive':
                gates.append((row[1], 'positive', []))
            elif row[0] == 'gate' and len(row) == 5:
                key, kind = row[1:3]
                nums = [float(v) for v in row[3:]]
                if kind not in ('range', 'abs', 'rel') or any(math.isnan(v) for v in nums):
                    raise ValueError('Invalid functional gate')
                if kind == 'range' and nums[0] > nums[1]:
                    raise ValueError('Inverted functional range')
                if kind in ('abs', 'rel') and (not finite(nums[0]) or not finite(nums[1]) or nums[1] < 0):
                    raise ValueError('Invalid functional tolerance')
                if kind == 'rel' and nums[0] == 0:
                    raise ValueError('Zero relative nominal')
                gates.append((key, kind, nums))
            else:
                raise ValueError('Unknown or malformed scoring record')
        except ValueError as error:
            raise InvalidPerfError(f'{path}:{number}: {error}') from error
    if not metrics or bench is None:
        raise InvalidPerfError('Electrical axes and a live oracle GDS are required')
    error_axes = {axis for axis, (_key, direction, _kind, domain) in metrics.items()
                  if domain == 'nonnegative' and direction == 'lower'}
    if set(resolutions) != error_axes:
        raise InvalidPerfError('Each nonnegative lower error axis requires exactly one explicit resolution')
    try:
        require_gate_contract(gates)
    except ValueError as error:
        raise InvalidPerfError(str(error)) from error
    return metrics, gates, bench, resolutions

def score_observations(vals, bvals, spec_path=None, identity=None, log='', blog=''):
    """Compute this policy from a completed shared observation pair; no EDA."""
    validate_oracle(bvals)
    validate_observation(vals)
    metrics, gates, _bench, resolutions = _spec(spec_path)
    oracle_ok, oracle_report = _check_gates(bvals, gates)
    if not oracle_ok:
        raise InvalidPerfError('The oracle layout failed functional qualification\n' + '\n'.join(oracle_report))
    # Validate every transformed oracle axis even if this candidate fails gates.
    references = {}
    for axis, (key, direction, kind, domain) in metrics.items():
        oracle = transform(bvals.get(key), kind)
        try:
            normalized_axis(oracle, oracle, direction, domain=domain, resolution=resolutions.get(axis))
        except ValueError as error:
            raise InvalidPerfError(f'Oracle reference for {axis} is unusable: {error}') from error
        references[axis] = oracle
    gates_ok, report = _check_gates(vals, gates)
    # A completed analysis without a positive period/delay has no qualified
    # oscillator/edge response. This is a candidate function result, not a tool error.
    for axis, (key, _direction, _kind, _domain) in metrics.items():
        if axis in ('period', 'rise_delay', 'fall_delay'):
            if not finite(vals.get(key)) or vals[key] <= 0:
                gates_ok = False
                report.append('function: completed analysis without a positive period/edge: ' + key)
    out = {}
    for axis, (key, direction, kind, domain) in metrics.items():
        candidate = transform(vals.get(key), kind)
        try:
            out[axis] = normalized_axis(candidate, references[axis], direction, domain=domain, resolution=resolutions.get(axis))
        except ValueError as error:
            raise InvalidPerfError(f'Exact ratio for axis {axis} is unusable: {error}') from error
        report.append(f'axis {axis}: {key}, candidate={vals.get(key)!r}, oracle={bvals.get(key)!r}, '
                      f'{direction}/{kind}, resolution={resolutions.get(axis)!r}, exact ratio={out[axis]:.17g}')
    if identity is not None:
        report.append('qualified reference measurement reuse: ' + json.dumps(identity, sort_keys=True))
    report.append('All-port positive input power participates in scoring; individual port loading and terminal-current KCL remain diagnostics: /logs/verifier/input_audit/{pex,bench}.json')
    for prefix, text in [('candidate', log), ('oracle', blog)]:
        report.extend(prefix + ': ' + line.strip() for line in text.splitlines()
                      if line.strip().startswith('PEX ASLR'))
    return True, gates_ok, out, report

def score(gds, perf_dir=None, spec_path=None):
    _metrics, _gates, bench, _policy = _spec(spec_path)
    vals, bvals, log, blog, identity = measure_pair(gds, bench, perf_dir)
    return score_observations(vals, bvals, spec_path=spec_path,
                              identity=identity, log=log, blog=blog)
