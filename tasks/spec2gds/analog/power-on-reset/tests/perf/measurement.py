"""One POR scientific acquisition for both GDS input/scoring variants.

Labels identify retained evidence only. All preparation, resources, measurements,
completion and live-oracle reuse are owned here, before either score adapter.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .process_tree import run_bounded
from .audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256
from .gds_identity import gds_content_identity

HERE = Path(__file__).resolve().parent
TIMEOUT = 6600
FUNCTION_GATES = (
    ('supply_ramp_power.sequence_ok', 'range', (1, 1)),
    ('supply_ramp_power.outputs_ok', 'range', (1, 1)),
    ('trip_otrip100.sequence_ok', 'range', (1, 1)),
    ('supply_ramp_power.reset_window', 'range', (5e-5, 3e-4)),
    ('trip_otrip100.otrip_r', 'range', (2.65, 2.95)),
    ('trip_otrip100.otrip_f', 'range', (2.5, 2.75)),
    # Reset asserts 100-500 us after avdd first crosses 2.71 V (debounce window).
    ('supply_ramp_power.assert_delay', 'range', (1e-4, 5e-4)),
)
# The same seven windows at each global FET corner (decks <deck>_<corner>). Corners
# add no power axis; their assert_delay/reset_window enter only the worst-case
# timing values below, and their otrip_r/otrip_f only the hysteresis floor.
CORNERS = ('ss', 'ff', 'sf', 'fs')
NOMINAL_FUNCTION_GATES = FUNCTION_GATES
# Smallest trip hysteresis otrip_r-otrip_f over the nominal and four corner trip
# decks (V), published by the producer only when all five have both thresholds.
WORST_HYSTERESIS = 'trip_otrip100.worst_hysteresis'
DEVICE_STRESS_LIMITS = (('supply_ramp_power.device_overstress_thin_v', 1.98),
                        ('supply_ramp_power.device_overstress_3v3_v', 3.63),
                        ('supply_ramp_power.device_overstress_thick_v', 5.5))
FUNCTION_GATES = NOMINAL_FUNCTION_GATES + tuple(
    (key.replace('supply_ramp_power.', f'supply_ramp_power_{corner}.', 1)
        .replace('trip_otrip100.', f'trip_otrip100_{corner}.', 1), kind, bounds)
    for corner in CORNERS for key, kind, bounds in NOMINAL_FUNCTION_GATES) + (
    # One-sided floor: the oracle's worst value relaxed by 10%, rounded down to
    # 0.01 V. An absent value fails this gate.
    (WORST_HYSTERESIS, 'range', (0.12, math.inf)),
) + tuple(
    # Device terminal-voltage ceilings: absolute rating x 1.1, nominal supply deck
    # over 0-4 ms, excursions shorter than 1 ns ignored (perf/device_stress.py).
    (key, 'range', (0.0, limit)) for key, limit in DEVICE_STRESS_LIMITS)
# Trip selection at private trim codes: the oracle's trips +-5 %, as for code 4 above.
TRIM_WINDOWS = {0: ((2.35, 2.60), (2.21, 2.45)), 2: ((2.49, 2.75), (2.35, 2.59)), 7: ((2.93, 3.24), (2.76, 3.06))}
FUNCTION_GATES += tuple(gate for code, (rising, falling) in TRIM_WINDOWS.items() for gate in (
    (f'trip_code{code}.sequence_ok', 'range', (1, 1)),
    (f'trip_code{code}.otrip_r', 'range', rising),
    (f'trip_code{code}.otrip_f', 'range', falling)))
# Worst case over the nominal and four corner supply decks, published by the
# producer only when all five conditions have the quantity: the largest
# assert_delay and the smallest reset_window (both s).
WORST_CASE = {
    'supply_ramp_power.worst_assert_delay': ('assert_delay', max),
    'supply_ramp_power.worst_reset_window': ('reset_window', min),
}
# The two scored timing axes: the smallest distance to either edge of the gated
# window over the five supply conditions. Published exactly when every condition
# has the quantity, like the worst-case values above.
MARGIN_WINDOWS = {
    'supply_ramp_power.assert_delay_margin': ('assert_delay', 1e-4, 5e-4),
    'supply_ramp_power.reset_window_margin': ('reset_window', 5e-5, 3e-4),
}
SUPPLY_CONDITIONS = ('supply_ramp_power',) + tuple(f'supply_ramp_power_{corner}' for corner in CORNERS)
REFERENCE_POSITIVE_METRICS = (
    'supply_ramp_power.assert_delay',
    'supply_ramp_power.p_active',
    'supply_ramp_power.p_all_ports_positive_mean',
    'supply_ramp_power.worst_assert_delay',
    'supply_ramp_power.worst_reset_window',
    'supply_ramp_power.assert_delay_margin',
    'supply_ramp_power.reset_window_margin',
    WORST_HYSTERESIS,
)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class InvalidPEXError(RuntimeError):
    """The extractor could not preserve the supported physical circuit."""


class InvalidPerfError(RuntimeError):
    """The measurement or reference cannot support a valid grading result."""


def _retain_harness(export, outcome, stdout, stderr, completion, metrics_file, candidate_reuse=None):
    """Persist original outputs before the caller's temporary work disappears."""
    error = sys.exc_info()[1]
    analysis_complete = None
    if completion.is_file():
        try:
            analysis_complete = json.loads(completion.read_text()).get('complete')
        except (OSError, ValueError, AttributeError):
            pass
    outcome.update(required_analysis_complete=analysis_complete,
                   exception=None if error is None else {'type': type(error).__name__, 'message': str(error)[-8192:]})
    export.json(outcome, 'process.json')
    try:
        export.file(completion, 'completion.json', required=error is None)
        export.file(metrics_file, 'metrics.txt', required=error is None)
        if candidate_reuse is not None:
            export.file(metrics_file, 'candidate.metrics.txt', required=error is None)
            export.json({'role': 'candidate', 'measurement_source': 'live_oracle_observation',
                         'independent_measurement': False, 'analysis_complete': analysis_complete,
                         'raw_metrics_member': 'candidate.metrics.txt', 'input_identity': candidate_reuse},
                        'candidate-reuse.json')
        export.text(stdout, 'stdout.log')
        export.text(stderr, 'stderr.log')
    except BaseException as failure:
        outcome['evidence_error'] = {'type': type(failure).__name__, 'message': str(failure)[-8192:]}
        export.json(outcome, 'process.json')
        raise
    finally:
        export.finish(state='complete' if error is None and 'evidence_error' not in outcome else 'failed', **outcome)


def run(gds, work, tag='pex', candidate_reuse=None):
    mfile = Path(work) / f'metrics_{tag}.txt'
    mfile.unlink(missing_ok=True)
    completion = Path(str(mfile) + '.completion.json')
    completion.unlink(missing_ok=True)
    archive = archive_directory(tag)
    export = AuditArchive(archive / 'harness', limit_bytes=4*1024**2,
                          file_limit_bytes=4*1024**2, manifest_bytes=64*1024, reserve_bytes=0)
    env = dict(os.environ, PERF_METRICS=str(mfile), PERF_EVIDENCE_DIR=str(archive),
               PERF_AUDIT_ROLE='oracle' if tag == 'bench' else 'candidate',
               PERF_TIMEOUT='5400', PERF_JOBS='5',
               PERF_AUDIT_FILE=str(Path(work) / ('port_audit_' + tag + '.json')))
    command = ['bash', str(HERE / 'run_perf.sh'), '--pex', str(Path(gds).resolve())]
    outcome = {'command': command, 'cwd': str(work), 'timeout_seconds': TIMEOUT,
               'launched': False, 'exit_code': None, 'timed_out': False, 'descendant_cleanup': None}
    stdout, stderr = '', ''
    try:
        export.json({'role': env['PERF_AUDIT_ROLE'], 'input': str(Path(gds).resolve()),
                     'input_sha256': file_sha256(gds)}, 'input.json')
        try:
            completed = run_bounded(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, timeout=TIMEOUT, cwd=work, env=env)
            stdout, stderr = completed.stdout, completed.stderr
            outcome.update(launched=True, exit_code=completed.returncode,
                           descendant_cleanup=getattr(completed, 'descendant_cleanup', None))
        except subprocess.TimeoutExpired as error:
            cleanup = getattr(error, 'cleanup', None)
            stdout = error.output.decode(errors='replace') if isinstance(error.output, bytes) else error.output or ''
            stderr = error.stderr.decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
            outcome.update(launched=True, timed_out=True, descendant_cleanup=cleanup)
            raise InvalidPerfError(f'{tag}: performance harness timed out; descendant cleanup={cleanup!r}; evidence={archive}') from error
        except OSError as error:
            raise InvalidPerfError(f'{tag}: could not start performance harness: {error}') from error
        log = stdout + stderr
        errors = [line.strip() for line in log.splitlines() if line.strip().startswith('PEX_ERROR:')]
        if errors:
            raise InvalidPEXError(f'{tag}: invalid extraction\n' + '\n'.join(errors))
        perf_errors = [line.strip() for line in log.splitlines() if line.strip().startswith('PERF_ERROR:')]
        if perf_errors:
            raise InvalidPerfError(f'{tag}: invalid electrical measurement\n' + '\n'.join(perf_errors))
        if completed.returncode != 0:
            raise InvalidPerfError(f'{tag}: performance harness exited {completed.returncode}\n' + log[-3000:])
        try:
            receipt = json.loads(completion.read_text())
            if receipt.get('complete') is not True:
                raise ValueError('required analysis completion was not established')
        except (OSError, ValueError, AttributeError) as error:
            raise InvalidPerfError(f'{tag}: no valid analysis completion receipt: {error}') from error
        vals = {}
        if mfile.is_file():
            for line in mfile.read_text().splitlines():
                if '=' not in line:
                    continue
                key, value = line.split('=', 1)
                key = key.strip()
                if key in vals:
                    raise InvalidPerfError(f'{tag}: duplicate metric {key}')
                try:
                    vals[key] = float(value.strip())
                except ValueError:
                    vals[key] = None
        if not vals:
            raise InvalidPerfError(f'{tag}: no electrical measurements were produced')
        validate_measurement(vals, tag)
        return vals, log
    finally:
        try:
            _retain_harness(export, outcome, stdout, stderr, completion, mfile, candidate_reuse)
        except EvidenceError as error:
            raise InvalidPerfError(f'{tag}: required audit evidence could not be retained: {error}') from error



def validate_measurement(values, tag):
    """Function failure cannot waive complete finite power/status observations.

    A legitimate missing edge has no conditional timing/threshold metric. The
    corresponding sequence bit, rather than a completion failure annotation,
    determines whether that metric must exist. Supplied metrics must be finite.
    """
    stages = [('supply_ramp_power', 'trip_otrip100')] + [
        (f'supply_ramp_power_{corner}', f'trip_otrip100_{corner}') for corner in CORNERS]
    required = [f'{supply}.sequence_ok' for supply, _ in stages] + [
        f'{supply}.outputs_ok' for supply, _ in stages] + [
        f'{trip}.sequence_ok' for _, trip in stages] + [
        f'trip_code{code}.sequence_ok' for code in TRIM_WINDOWS] + [
        'supply_ramp_power.p_active', 'supply_ramp_power.p_static',
        'supply_ramp_power.p_all_ports_positive_mean'] + [key for key, _ in DEVICE_STRESS_LIMITS]
    invalid = [key for key in required if not finite(values.get(key))]
    # Device stress is a nonnegative voltage, published for every completed deck.
    invalid.extend(key for key, _ in DEVICE_STRESS_LIMITS if finite(values.get(key)) and values[key] < 0)
    invalid.extend(key for key, value in values.items() if not finite(value))
    if invalid:
        raise InvalidPerfError(f'{tag}: missing or nonfinite required common measurement: '
                               + ', '.join(sorted(set(invalid))))
    for status, conditional in [pair for supply, trip in stages for pair in (
            (f'{supply}.sequence_ok', (f'{supply}.assert_delay', f'{supply}.reset_window')),
            (f'{trip}.sequence_ok', (f'{trip}.otrip_r', f'{trip}.otrip_f')))] + [
            (f'trip_code{code}.sequence_ok', (f'trip_code{code}.otrip_r', f'trip_code{code}.otrip_f'))
            for code in TRIM_WINDOWS]:
        if values[status] == 1:
            missing = [key for key in conditional if key not in values]
            if missing:
                raise InvalidPerfError(f'{tag}: successful {status} lacks conditional measurements: '
                                       + ', '.join(missing))
    # A worst-case value exists exactly when all five supply conditions have the
    # quantity, and then equals its max/min; otherwise a condition has already
    # failed its sequence gate and the scored value is absent (axis ratio 0).
    for key, (metric, pick) in WORST_CASE.items():
        observed = [values.get(f'{deck}.{metric}') for deck in SUPPLY_CONDITIONS]
        expected = pick(observed) if all(value is not None for value in observed) else None
        if values.get(key) != expected:
            raise InvalidPerfError(f'{tag}: inconsistent worst-case measurement {key}: '
                                   f'{values.get(key)!r} vs {expected!r}')
    for key, (metric, low, high) in MARGIN_WINDOWS.items():
        observed = [values.get(f'{deck}.{metric}') for deck in SUPPLY_CONDITIONS]
        expected = (min(min(value - low, high - value) for value in observed)
                    if all(value is not None for value in observed) else None)
        if values.get(key) != expected:
            raise InvalidPerfError(f'{tag}: inconsistent timing margin {key}: '
                                   f'{values.get(key)!r} vs {expected!r}')
    # Same rule for the hysteresis floor: absent exactly when a condition lacks a
    # threshold, which means its trip sequence gate has already failed.
    thresholds = [(values.get(f'{trip}.otrip_r'), values.get(f'{trip}.otrip_f')) for _, trip in stages]
    expected = (min(rising - falling for rising, falling in thresholds)
                if all(None not in pair for pair in thresholds) else None)
    if values.get(WORST_HYSTERESIS) != expected:
        raise InvalidPerfError(f'{tag}: inconsistent worst-case measurement {WORST_HYSTERESIS}: '
                               f'{values.get(WORST_HYSTERESIS)!r} vs {expected!r}')


def check_gates(vals, gates=FUNCTION_GATES):
    ok, report = True, []
    for key, kind, nums in gates:
        value = vals.get(key)
        if not finite(value):
            good = False
        elif kind == 'range':
            good = nums[0] <= value <= nums[1]
        elif kind == 'abs':
            good = abs(value - nums[0]) <= nums[1]
        elif kind == 'positive':
            good = value > 0
        else:
            good = abs(value / nums[0] - 1) <= nums[1]
        ok = ok and good
        report.append(f'function {key}: {value!r}, {kind} {nums} -> {"pass" if good else "FAIL"}')
    return ok, report


def validate_gate_contract(gates):
    actual = tuple((key, kind, tuple(nums)) for key, kind, nums in gates)
    if actual != FUNCTION_GATES:
        raise InvalidPerfError('Scoring adapter functional declarations differ from the common POR science contract')


def validate_oracle(values):
    ok, report = check_gates(values)
    if not ok:
        raise InvalidPerfError('The live oracle failed common POR functional qualification\n' + '\n'.join(report))
    invalid = [key for key in REFERENCE_POSITIVE_METRICS
               if not finite(values.get(key)) or values[key] <= 0]
    if invalid:
        raise InvalidPerfError('The live oracle lacks valid common positive metrics: ' + ', '.join(invalid))


def measure_pair(gds, oracle, *, perf_dir=None):
    """Acquire vals, bvals, log, blog, identity within this invocation only."""
    if perf_dir is not None and Path(perf_dir).resolve() != HERE:
        raise InvalidPerfError('A scoring adapter cannot select a different POR science harness')
    if not Path(oracle).is_file():
        raise InvalidPerfError('The common experiment requires an actual live oracle GDS')
    try:
        identity = gds_content_identity(gds, oracle)
    except (OSError, ValueError) as error:
        raise InvalidPerfError(f'Could not establish actual GDS identity: {error}') from error
    with tempfile.TemporaryDirectory(prefix='por-pair-') as work:
        if identity is not None:
            bvals, blog = run(oracle, work, tag='bench', candidate_reuse=identity)
            validate_oracle(bvals)
            vals, log = dict(bvals), ''
        else:
            # Distinct inputs: the two independent legs (separate harness process
            # trees, archives and per-tag files) run concurrently. Leaving the
            # executor waits for both legs before the shared work directory closes.
            # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
            with ThreadPoolExecutor(max_workers=2) as pool:
                candidate_leg = pool.submit(run, gds, work)
                oracle_leg = pool.submit(run, oracle, work, tag='bench')
            bvals, blog = oracle_leg.result()
            vals, log = candidate_leg.result()
            validate_oracle(bvals)
    return vals, bvals, log, blog, identity
