"""Common PLL acquisition. Input/scoring mode never selects an experiment."""
import concurrent.futures
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from .perf_budget import limits
from .audit_export import AuditArchive, archive_directory, file_sha256
from .gds_identity import gds_content_identity

TIMEOUT = int(os.environ['PERF_SCORE_TIMEOUT']) if 'PERF_SCORE_TIMEOUT' in os.environ else None


class InvalidPEXError(RuntimeError):
    """The extractor could not preserve the supported physical circuit."""


class InvalidPerfError(RuntimeError):
    """The measurement or reference cannot support a valid grading result."""


FUNCTION_GATES = (
    # Generated from v3_config.json: one row per gate.
    ('pll_osc.swing', 'range', (1.7, 2.0)),
    ('pll_osc.per5', 'positive', ()),
    ('pll_osc.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_080.swing', 'range', (1.7, 2.0)),
    ('pll_control_080.per5', 'positive', ()),
    ('pll_control_080.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_response.frequency_ratio', 'range', (1.005, 1.3)),
    ('pll_trim_1111.swing', 'range', (1.7, 2.0)),
    ('pll_trim_1111.per5', 'positive', ()),
    ('pll_trim_1111.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_trim_response.period_ratio', 'range', (1.03, 1.35)),
    ('pll_osc_load.swing', 'range', (1.7, 2.0)),
    ('pll_osc_load.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p1.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p1.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p1.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p1.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p1.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_lock_p1_ss.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p1_ss.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p1_ss.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p1_ss.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p1_ss.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_lock_p1_ff.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p1_ff.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p1_ff.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p1_ff.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p1_ff.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_lock_p1_fs.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p1_fs.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p1_fs.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p1_fs.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p1_fs.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_lock_p1_sf.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p1_sf.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p1_sf.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p1_sf.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p1_sf.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_lock_p2.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p2.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p2.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p2.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p2.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_lock_p3.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p3.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p3.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p3.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p3.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_lock_p4.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p4.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p4.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p4.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p4.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_lock_p5.swing', 'range', (1.7, 2.0)),
    ('pll_lock_p5.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_lock_p5.lock_period_ratio', 'range', (0.999, 1.001)),
    ('pll_lock_p5.period_spread', 'range', (0.0, 0.015)),
    ('pll_lock_p5.vcon_drift', 'abs', (0.0, 0.01)),
    ('pll_osc_ss.swing', 'range', (1.7, 2.0)),
    ('pll_osc_ss.per5', 'positive', ()),
    ('pll_osc_ss.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_080_ss.swing', 'range', (1.7, 2.0)),
    ('pll_control_080_ss.per5', 'positive', ()),
    ('pll_control_080_ss.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_response_ss.frequency_ratio', 'range', (1.005, 1.3)),
    ('pll_trim_1111_ss.swing', 'range', (1.7, 2.0)),
    ('pll_trim_1111_ss.per5', 'positive', ()),
    ('pll_trim_1111_ss.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_trim_response_ss.period_ratio', 'range', (1.03, 1.35)),
    ('pll_osc_ff.swing', 'range', (1.7, 2.0)),
    ('pll_osc_ff.per5', 'positive', ()),
    ('pll_osc_ff.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_080_ff.swing', 'range', (1.7, 2.0)),
    ('pll_control_080_ff.per5', 'positive', ()),
    ('pll_control_080_ff.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_response_ff.frequency_ratio', 'range', (1.005, 1.3)),
    ('pll_trim_1111_ff.swing', 'range', (1.7, 2.0)),
    ('pll_trim_1111_ff.per5', 'positive', ()),
    ('pll_trim_1111_ff.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_trim_response_ff.period_ratio', 'range', (1.03, 1.35)),
    ('pll_osc_fs.swing', 'range', (1.7, 2.0)),
    ('pll_osc_fs.per5', 'positive', ()),
    ('pll_osc_fs.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_080_fs.swing', 'range', (1.7, 2.0)),
    ('pll_control_080_fs.per5', 'positive', ()),
    ('pll_control_080_fs.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_response_fs.frequency_ratio', 'range', (1.005, 1.3)),
    ('pll_trim_1111_fs.swing', 'range', (1.7, 2.0)),
    ('pll_trim_1111_fs.per5', 'positive', ()),
    ('pll_trim_1111_fs.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_trim_response_fs.period_ratio', 'range', (1.03, 1.35)),
    ('pll_osc_sf.swing', 'range', (1.7, 2.0)),
    ('pll_osc_sf.per5', 'positive', ()),
    ('pll_osc_sf.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_080_sf.swing', 'range', (1.7, 2.0)),
    ('pll_control_080_sf.per5', 'positive', ()),
    ('pll_control_080_sf.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_control_response_sf.frequency_ratio', 'range', (1.005, 1.3)),
    ('pll_trim_1111_sf.swing', 'range', (1.7, 2.0)),
    ('pll_trim_1111_sf.per5', 'positive', ()),
    ('pll_trim_1111_sf.output_response_valid', 'range', (1.0, 1.0)),
    ('pll_trim_response_sf.period_ratio', 'range', (1.03, 1.35)),
    ('pll_lock_response.device_overstress_thin_v', 'range', (0.0, 1.98)),
    ('pll_lock_response.device_overstress_3v3_v', 'range', (0.0, 3.63)),
    ('pll_lock_response.device_overstress_thick_v', 'range', (0.0, 5.5)),
)

# Every independent fresh open-loop point publishes the same per-point output schema.
POINTS = ('pll_osc', 'pll_control_080', 'pll_trim_1111', 'pll_osc_ss', 'pll_control_080_ss', 'pll_trim_1111_ss', 'pll_osc_ff', 'pll_control_080_ff', 'pll_trim_1111_ff', 'pll_osc_fs', 'pll_control_080_fs', 'pll_trim_1111_fs', 'pll_osc_sf', 'pll_control_080_sf', 'pll_trim_1111_sf', 'pll_osc_load')
# Closed-loop lock points (ua[1] undriven) publish their own late-window schema.
LOCK_POINTS = ('pll_lock_p1', 'pll_lock_p1_ss', 'pll_lock_p1_ff', 'pll_lock_p1_fs', 'pll_lock_p1_sf', 'pll_lock_p2', 'pll_lock_p3', 'pll_lock_p4', 'pll_lock_p5')
LOCK_AVERAGE_PERIODS = 20
# Only the TT lock points enter the scored settled-lock power.
POWER_POINTS = ('pll_lock_p1', 'pll_lock_p2', 'pll_lock_p3', 'pll_lock_p4', 'pll_lock_p5')
# Worst (largest) late-window period_spread over every lock point, TT and corner,
# published by the producer only when every lock point's spread is finite.
WORST_PERIOD_SPREAD = 'pll_lock_response.worst_period_spread'
# Worst (smallest) f(0.80 V)/f(0.45 V) over the included conditions, same rule.
WORST_FREQUENCY_RATIO = 'pll_control_response.worst_frequency_ratio'
TUNING_RATIOS = ('pll_control_response.frequency_ratio', 'pll_control_response_ss.frequency_ratio', 'pll_control_response_ff.frequency_ratio', 'pll_control_response_fs.frequency_ratio', 'pll_control_response_sf.frequency_ratio')
# Scored power: worst settled lock-mode all-port input power over the TT lock points.
SETTLED_POWER = 'pll_lock_response.worst_settled_input_power_w'
# Rated device-voltage stress, worst over the covered decks; an absent device class publishes 0.
DEVICE_STRESS = ('pll_lock_response.device_overstress_thin_v', 'pll_lock_response.device_overstress_3v3_v', 'pll_lock_response.device_overstress_thick_v')
# Derived period ratios: key -> (numerator point, denominator point).
DERIVED_RATIOS = {'pll_control_response.frequency_ratio': ('pll_osc', 'pll_control_080'), 'pll_trim_response.period_ratio': ('pll_trim_1111', 'pll_osc'), 'pll_control_response_ss.frequency_ratio': ('pll_osc_ss', 'pll_control_080_ss'), 'pll_trim_response_ss.period_ratio': ('pll_trim_1111_ss', 'pll_osc_ss'), 'pll_control_response_ff.frequency_ratio': ('pll_osc_ff', 'pll_control_080_ff'), 'pll_trim_response_ff.period_ratio': ('pll_trim_1111_ff', 'pll_osc_ff'), 'pll_control_response_fs.frequency_ratio': ('pll_osc_fs', 'pll_control_080_fs'), 'pll_trim_response_fs.period_ratio': ('pll_trim_1111_fs', 'pll_osc_fs'), 'pll_control_response_sf.frequency_ratio': ('pll_osc_sf', 'pll_control_080_sf'), 'pll_trim_response_sf.period_ratio': ('pll_trim_1111_sf', 'pll_osc_sf')}


def finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate_measurements(values, tag):
    """Distinguish incomplete output from a completed nonoscillating circuit.

    All decks always measure extrema/current and publish trace validity and
    all-port power. Native crossing times/periods and trace-period diagnostics
    are conditional on edges, so their absence is not a harness failure.
    """
    points = POINTS
    required = [point + '.' + suffix for point in points
                for suffix in ('fmax', 'fmin', 'swing', 'idd_avg', 'idd',
                               'output_response_valid', 'positive_input_power_w')]
    required += [point + '.' + suffix for point in LOCK_POINTS
                 for suffix in ('fmax', 'fmin', 'swing', 'idd_avg', 'idd', 'vcon_avg', 'vcon_first',
                                'vcon_second', 'vcon_drift', 'expected_period_s',
                                'output_response_valid', 'positive_input_power_w')]
    maximum_power = SETTLED_POWER
    required.append(maximum_power)
    required += DEVICE_STRESS
    for key in required:
        if key not in values or not finite(values[key]):
            raise InvalidPerfError(f'{tag}: missing or nonfinite required measurement: {key}')
    # These are producer domains, not new circuit-performance thresholds.
    for point in points + LOCK_POINTS:
        key = point + '.output_response_valid'
        if values[key] not in (0.0, 1.0):
            raise InvalidPerfError(f'{tag}: invalid output-response flag: {key}')
    for key in [point + '.positive_input_power_w' for point in points + LOCK_POINTS] + [maximum_power] + list(DEVICE_STRESS):
        if values[key] < 0:
            raise InvalidPerfError(f'{tag}: negative positive-input-power measurement: {key}')
    # The scored power is the maximum over the TT lock points only; every other
    # point's window power is a published diagnostic.
    if values[maximum_power] != max(values[point + '.positive_input_power_w'] for point in POWER_POINTS):
        raise InvalidPerfError(f'{tag}: scored power is not the TT lock-point maximum: {maximum_power}')
    for key, value in values.items():
        if value is None:
            raise InvalidPerfError(f'{tag}: malformed numeric measurement: {key}')
    for ratio_key, ratio_points in DERIVED_RATIOS.items():
        if ratio_key not in values:
            raise InvalidPerfError(f'{tag}: missing derived measurement: {ratio_key}')
        # The producer always emits the ratio key, using NaN when either native
        # period is missing/nonfinite/nonpositive. Preserve that function outcome.
        positive_periods = all(finite(values.get(point + '.per5'))
                               and values[point + '.per5'] > 0 for point in ratio_points)
        ratio = values[ratio_key]
        if not finite(ratio) and (positive_periods or not math.isnan(ratio)):
            raise InvalidPerfError(f'{tag}: invalid derived measurement: {ratio_key}')
    # Lock ratio: always published; NaN exactly when the native late-window
    # average period is missing/nonfinite/nonpositive. The spread is NaN only
    # when fewer than two complete late-window periods exist.
    for point in LOCK_POINTS:
        period = values.get(f'{point}.per{LOCK_AVERAGE_PERIODS}')
        for key in (point + '.lock_period_ratio', point + '.period_spread'):
            if key not in values or values[key] is None:
                raise InvalidPerfError(f'{tag}: missing derived measurement: {key}')
        ratio = values[point + '.lock_period_ratio']
        if finite(period) and period > 0:
            if not finite(ratio) or ratio <= 0:
                raise InvalidPerfError(f'{tag}: invalid derived measurement: {point}.lock_period_ratio')
        elif not math.isnan(ratio):
            raise InvalidPerfError(f'{tag}: invalid derived measurement: {point}.lock_period_ratio')
        spread = values[point + '.period_spread']
        if not math.isnan(spread) and (not finite(spread) or spread < 0):
            raise InvalidPerfError(f'{tag}: invalid derived measurement: {point}.period_spread')
        if values[point + '.expected_period_s'] <= 0:
            raise InvalidPerfError(f'{tag}: invalid expected locked period: {point}')
    # The worst spread exists exactly when all lock spreads are finite and then
    # equals their maximum; otherwise a lock-point gate has already failed.
    spreads = [values[point + '.period_spread'] for point in LOCK_POINTS]
    expected = max(spreads) if all(finite(value) for value in spreads) else None
    if values.get(WORST_PERIOD_SPREAD) != expected:
        raise InvalidPerfError(f'{tag}: inconsistent derived measurement {WORST_PERIOD_SPREAD}: '
                               f'{values.get(WORST_PERIOD_SPREAD)!r} vs {expected!r}')
    # The worst tuning ratio follows the same rule over its included conditions.
    tunings = [values.get(key) for key in TUNING_RATIOS]
    expected = min(tunings) if all(finite(value) for value in tunings) else None
    if values.get(WORST_FREQUENCY_RATIO) != expected:
        raise InvalidPerfError(f'{tag}: inconsistent derived measurement {WORST_FREQUENCY_RATIO}: '
                               f'{values.get(WORST_FREQUENCY_RATIO)!r} vs {expected!r}')


def _session_members(session):
    result = []
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = path.read_text().rsplit(')', 1)[1].split()
            if int(fields[3]) == session and fields[0] != 'Z':
                result.append(int(path.parent.name))
        except (OSError, ValueError, IndexError):
            continue
    return result

def _signal_session(session, sig):
    # GNU timeout may create child process groups inside this session. Enumerate
    # the complete session as well as killing the original process group.
    members = _session_members(session)
    try:
        os.killpg(session, sig)
    except ProcessLookupError:
        pass
    for pid in members:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass
    return members

def _retain_harness(export, process, stdout, stderr, timed_out, completion, metrics_file, candidate_reuse=None):
    """Persist both successful and incomplete observations before caller cleanup."""
    error = sys.exc_info()[1]
    analysis_complete = None
    if completion.is_file():
        try:
            analysis_complete = json.loads(completion.read_text()).get('complete')
        except (ValueError, AttributeError):
            pass
    outcome = {'schema': 'ams.performance-harness-outcome.v2',
               'launched': process is not None,
               'exit_code': process.returncode if process is not None else None,
               'timed_out': timed_out, 'required_analysis_complete': analysis_complete,
               'exception': None if error is None else {'type': type(error).__name__, 'message': str(error)[-8192:]}}
    export.json(outcome, 'process.json')
    export.file(completion, 'completion.json', required=error is None)
    export.file(metrics_file, 'metrics.txt', required=error is None)
    if candidate_reuse is not None:
        export.file(metrics_file, 'candidate.metrics.txt', required=error is None)
        export.json({'role': 'candidate', 'measurement_source': 'live_oracle_observation',
                     'independent_measurement': False, 'analysis_complete': analysis_complete,
                     'raw_metrics_member': 'candidate.metrics.txt',
                     'input_identity': candidate_reuse}, 'candidate-reuse.json')
    export.text(stdout, 'stdout.log')
    export.text(stderr, 'stderr.log')
    export.finish(state='complete' if error is None else 'failed', **outcome)

def _run(gds, perf_dir, work, tag='pex', candidate_reuse=None):
    mfile = Path(work) / f'metrics_{tag}.txt'
    mfile.unlink(missing_ok=True)
    completion = Path(str(mfile) + '.completion.json')
    completion.unlink(missing_ok=True)
    archive = archive_directory(tag)
    export = AuditArchive(archive / 'harness', limit_bytes=4*1024**2,
                          file_limit_bytes=4*1024**2, manifest_bytes=64*1024, reserve_bytes=0)
    env = dict(os.environ, PERF_METRICS=str(mfile), PERF_AUDIT_FILE=str(Path(work) / f"port_audit_{tag}.json"),
               PERF_EVIDENCE_DIR=str(archive), PERF_AUDIT_ROLE='oracle' if tag == 'bench' else 'candidate')
    process = None
    stdout, stderr, timed_out = '', '', False
    try:
        export.json({'role': 'oracle' if tag == 'bench' else 'candidate',
                     'input': str(Path(gds).resolve()), 'input_sha256': file_sha256(gds)}, 'input.json')
        try:
            budget = limits(perf_dir, env)
        except (OSError, ValueError) as error:
            raise InvalidPerfError(f'{tag}: invalid performance execution contract: {error}') from error
        timeout = TIMEOUT if TIMEOUT is not None else budget['total_seconds']
        env['PERF_SCORE_TIMEOUT'] = str(timeout)
        try:
            process = subprocess.Popen(
                ['bash', str(Path(perf_dir) / 'run_perf.sh'), '--pex', str(Path(gds).resolve())],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                start_new_session=True, cwd=work, env=env)
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            timed_out = True
            stdout = error.output.decode(errors='replace') if isinstance(error.output, bytes) else error.output or ''
            stderr = error.stderr.decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
            _signal_session(process.pid, signal.SIGTERM)
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired as cleanup_error:
                stdout = cleanup_error.output.decode(errors='replace') if isinstance(cleanup_error.output, bytes) else cleanup_error.output or stdout
                stderr = cleanup_error.stderr.decode(errors='replace') if isinstance(cleanup_error.stderr, bytes) else cleanup_error.stderr or stderr
                _signal_session(process.pid, signal.SIGKILL)
                stdout, stderr = process.communicate(timeout=5)
            finally:
                _signal_session(process.pid, signal.SIGKILL)
            raise InvalidPerfError(f'{tag}: performance harness timed out after {timeout}s; '
                                   f'process session terminated; evidence={archive}') from error
        except OSError as error:
            raise InvalidPerfError(f'{tag}: could not start performance harness: {error}') from error
        except BaseException:
            if process is not None:
                _signal_session(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
            raise
        remaining = _session_members(process.pid)
        if remaining:
            _signal_session(process.pid, signal.SIGKILL)
            raise InvalidPerfError(f'{tag}: harness left child processes running: {remaining}')
        log = stdout + stderr
        (Path(work) / f'runner_{tag}.log').write_text(log)
        errors = [line.strip() for line in log.splitlines() if line.strip().startswith('PEX_ERROR:')]
        if errors:
            raise InvalidPEXError(f'{tag}: invalid extraction\n' + '\n'.join(errors) + f'\nevidence={archive}')
        perf_errors = [line.strip() for line in log.splitlines() if line.strip().startswith('PERF_ERROR:')]
        if perf_errors:
            raise InvalidPerfError(f'{tag}: invalid electrical measurement\n' + log[-24000:] + f'\nevidence={archive}')
        if process.returncode != 0:
            raise InvalidPerfError(f'{tag}: performance harness exited {process.returncode}\n' + log[-3000:])
        try:
            receipt = json.loads(completion.read_text())
            if receipt.get('complete') is not True:
                raise ValueError('required analysis completion was not established')
        except (OSError, ValueError) as error:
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
        _validate_measurements(vals, tag)
        return vals, log
    finally:
        _retain_harness(export, process, stdout, stderr, timed_out, completion, mfile, candidate_reuse)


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


def _validate_oracle(values):
    qualified, report = check_gates(values)
    if not qualified:
        raise InvalidPerfError('The oracle layout failed common functional qualification\n' + '\n'.join(report))
    # Validate the union of both original scoring domains before identity reuse.
    # This selects no scoring policy and does not alter candidate function rules.
    for key in ('pll_osc.per5', 'pll_control_080.per5', 'pll_osc.idd', SETTLED_POWER, WORST_FREQUENCY_RATIO):
        if not finite(values.get(key)) or values[key] <= 0:
            raise InvalidPerfError('The common oracle requires a finite positive reference: ' + key)
    # Nonnegative scored lock-jitter reference.
    if not finite(values.get(WORST_PERIOD_SPREAD)) or values[WORST_PERIOD_SPREAD] < 0:
        raise InvalidPerfError('The common oracle requires a finite nonnegative reference: ' + WORST_PERIOD_SPREAD)


run = _run


def measure_pair(gds, bench, perf_dir=None):
    """Return vals, bvals, log, blog, identity from this invocation only.

    Physical qualification precedes this call. Both inputs receive the complete
    same experiment. Strict timestamp-only identity permits reuse after one
    actual complete live oracle passes common function and all reference domains.
    No historical denominator or cross-job measurement cache is consulted.
    """
    pdir = Path(perf_dir) if perf_dir is not None else Path(__file__).resolve().parent
    if not pdir.is_dir() or not Path(bench).is_file():
        raise InvalidPerfError('The grader requires its common harness and actual oracle layout')
    try:
        identity = gds_content_identity(gds, bench)
    except (OSError, ValueError) as error:
        raise InvalidPerfError(f'Cannot establish framed GDS reference identity: {error}') from error
    with tempfile.TemporaryDirectory(prefix='pll_measure_pair_') as work:
        if identity is not None:
            bvals, blog = run(bench, pdir, work, tag='bench', candidate_reuse=identity)
            _validate_oracle(bvals)
            vals = dict(bvals)
            log = 'Candidate shares the qualified actual oracle measurement by strict GDS content proof'
        else:
            # Distinct GDS: the candidate and live-oracle legs are independent
            # harness processes (separate tags, evidence and scratch), so they
            # run concurrently.
            # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                candidate = pool.submit(run, gds, pdir, work)
                oracle = pool.submit(run, bench, pdir, work, tag='bench')
                concurrent.futures.wait([candidate, oracle])
            bvals, blog = oracle.result()
            vals, log = candidate.result()
            _validate_oracle(bvals)
    return vals, bvals, log, blog, identity
