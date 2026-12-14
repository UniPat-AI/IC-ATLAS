"""Branch scoring projection of one complete common SC2 measurement pair."""
import math
import json
from pathlib import Path
from continuous_score import finite, normalized_axis, transform
from perf.measurement import InvalidPEXError, InvalidPerfError, run as _run, measure_pair
from perf.science_contract import check_gates as _check_gates
from perf.execution_budget import PERFORMANCE_SECONDS

_PERF_DIRS = ('/tests/perf', '/app/perf', '/opt/perf')
_SPEC_CANDIDATES = ('/tests/perf_spec.txt', '/app/perf_spec.txt', '/opt/perf_spec.txt')
TIMEOUT = PERFORMANCE_SECONDS

def _spec_details(path=None):
    path = Path(path) if path else next((Path(p) for p in _SPEC_CANDIDATES if Path(p).is_file()), None)
    if path is None:
        raise InvalidPerfError('Missing continuous scoring specification')
    metrics, gates, bands, bench, resolutions = {}, [], {}, None, {}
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
            elif row[0] == 'band' and len(row) == 4:
                axis, relative, absolute = row[1], float(row[2]), float(row[3])
                if axis in bands or not finite(relative) or not 0 <= relative < 1 or not finite(absolute) or absolute < 0:
                    raise ValueError('Invalid numerical band')
                bands[axis] = (relative, absolute)
            elif row[0] == 'resolution' and len(row) == 3:
                axis, value = row[1], float(row[2])
                if axis in resolutions or not finite(value) or value <= 0:
                    raise ValueError('Invalid fixed scoring resolution')
                resolutions[axis] = value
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
    if not metrics or set(bands) != set(metrics) or bench is None:
        raise InvalidPerfError('Each electrical axis needs a band and a live oracle GDS')
    shifted = {axis for axis, (_, direction, _, domain) in metrics.items()
               if domain == 'nonnegative' and direction == 'lower'}
    if set(resolutions) != shifted:
        raise InvalidPerfError('Each nonnegative lower axis needs exactly one fixed scoring resolution; positive axes use no resolution')
    return metrics, gates, bench, bands, resolutions

def _spec(path=None):
    # Keep the existing declaration-inspection API. Scoring also consumes the
    # independently declared fixed resolutions through _spec_details.
    metrics, gates, bench, bands, _ = _spec_details(path)
    return metrics, gates, bench, bands

def score_measurements(observation, spec_path=None):
    metrics, gates, bench, bands, spec_resolutions = _spec_details(spec_path)
    if len(observation) != 5:
        raise InvalidPerfError('Scoring needs the complete common SC2 measurement tuple')
    vals, bvals, log, blog, identity = observation
    oracle_ok, oracle_report = _check_gates(bvals, gates)
    if not oracle_ok:
        raise InvalidPerfError('The oracle layout failed functional qualification\n' + '\n'.join(oracle_report))
    # A trusted content match may share only a complete, functionally valid
    # oracle observation with usable references on every declared axis.
    for axis, (key, direction, kind, domain) in metrics.items():
        oracle = transform(bvals.get(key), kind)
        try:
            normalized_axis(oracle, oracle, direction, domain=domain,
                            resolution=spec_resolutions.get(axis))
        except ValueError as error:
            raise InvalidPerfError(f'Oracle reference for {axis} is unusable: {bvals.get(key)!r}: {error}') from error
    gates_ok, report = _check_gates(vals, gates)
    if identity is not None:
        report.append('trusted oracle measurement reuse: ' + json.dumps(identity, sort_keys=True))
    out = {}
    for axis, (key, direction, kind, domain) in metrics.items():
        candidate = transform(vals.get(key), kind)
        oracle = transform(bvals.get(key), kind)
        if domain == 'positive':
            if candidate is not None and candidate <= 0:
                candidate = None
            if oracle is not None and oracle <= 0:
                oracle = None
        relative, absolute = bands[axis]
        try:
            out[axis] = normalized_axis(candidate, oracle, direction, relative, absolute, domain=domain, resolution=spec_resolutions.get(axis))
        except ValueError as error:
            raise InvalidPerfError(f'Oracle reference for {axis} is unusable: {error}') from error
        report.append(f'axis {axis}: {key}, candidate={vals.get(key)!r}, oracle={bvals.get(key)!r}, '
                      f'{direction}/{kind}, fixed_resolution={spec_resolutions.get(axis)!r}, exact ratio={out[axis]:.9g}')
    for prefix, text in [('candidate', log), ('oracle', blog)]:
        report.extend(prefix + ': ' + line.strip() for line in text.splitlines()
                      if line.strip().startswith('PEX ASLR'))
    return True, gates_ok, out, report

def score(gds, perf_dir=None, spec_path=None):
    _, _, bench, _ = _spec(spec_path)
    pdir = perf_dir or next((p for p in _PERF_DIRS if Path(p).is_dir()), None)
    if not pdir or not Path(bench).is_file():
        raise InvalidPerfError('The grader requires its common harness and actual oracle layout')
    observation = measure_pair(gds, bench, pdir)
    return score_measurements(observation, spec_path)
