"""One SAR acquisition path for every input/scoring adapter.

run() owns the native harness invocation, completion/parser checks, cleanup and
bounded archive. measure_pair() performs live acquisition and timestamp-only GDS
identity reuse within this call. Neither entry accepts a scoring/input mode.
Scoring policies and their arithmetic remain in their respective adapters.
"""
import concurrent.futures
import hashlib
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

FUNCTION_GATES = (
    ('adc_multi_boundary.function_pass', 'range', (1.0, 1.0)),
    ('adc_multi_boundary.cross_input_order_pass', 'range', (1.0, 1.0)),
    ('adc_multi_boundary.digital_supply_pass', 'range', (1.0, 1.0)),
    ('adc_multi_boundary.process_corner_pass', 'range', (1.0, 1.0)),
    ('adc_multi_boundary.code_monotonic_pass', 'range', (1.0, 1.0)),
    ('adc_multi_boundary.hold_shift_lsb', 'range', (0.0, 2.0)),
    ('adc_multi_boundary.device_overstress_thin_v', 'range', (0.0, 1.98)),
    ('adc_multi_boundary.device_overstress_thick_v', 'range', (0.0, 5.5)),
    ('adc_multi_boundary.device_overstress_3v3_v', 'range', (0.0, 3.63)),
)
MEASURED_GATE_KEYS = tuple(gate[0] for gate in FUNCTION_GATES if gate[2] != (1.0, 1.0))
DIGITAL_SUPPLY_CASES = 2
PROCESS_CORNER_CASES = 18
POWER_KEY = 'adc_multi_boundary.maximum_positive_input_power_w'
ERROR_KEY = 'adc_multi_boundary.boundary_error_max_lsb'
# Scored worst process-corner boundary drift (LSB); published only when every
# corner case reaches a 1 LSB bracket, and always when process_corner_pass is 1.
CORNER_SHIFT_KEY = 'adc_multi_boundary.process_corner_shift_max_lsb'




class InvalidPEXError(RuntimeError):
    """The extractor could not preserve the supported physical circuit."""


class InvalidPerfError(RuntimeError):
    """The measurement or reference cannot support a valid grading result."""


def finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _gds_identity(path):
    """Keep every GDS byte except the two standard date-record payloads.

    This checks record framing and library/structure boundaries. It does not
    replace native physical qualification or prove that different geometry is
    equivalent. Paths, library names, element order, labels and all coordinates
    remain significant.
    """
    raw = Path(path).read_bytes()
    normalized = bytearray(raw)
    position, dates, in_structure, saw_library, ended = 0, [], False, False, False
    if len(raw) < 6 or raw[:4] != b'\x00\x06\x00\x02':
        raise ValueError('GDS identity requires a framed HEADER record')
    while position < len(raw):
        if position + 4 > len(raw):
            raise ValueError('Truncated GDS record header')
        length = int.from_bytes(raw[position:position + 2], 'big')
        kind, datatype = raw[position + 2:position + 4]
        if length < 4 or length % 2 or position + length > len(raw) or ended:
            raise ValueError('Invalid GDS record framing')
        if kind in (0x01, 0x05):
            if length != 28 or datatype != 2:
                raise ValueError('Malformed GDS date record')
            if kind == 0x01:
                if saw_library or position != 6:
                    raise ValueError('Invalid GDS BGNLIB boundary')
                saw_library = True
            else:
                if not saw_library or in_structure:
                    raise ValueError('Invalid GDS BGNSTR boundary')
                in_structure = True
            normalized[position + 4:position + length] = b'\x00' * 24
            dates.append({'offset': position, 'record_type': kind})
        elif kind == 0x07:
            if not in_structure or length != 4 or datatype != 0:
                raise ValueError('Invalid GDS ENDSTR boundary')
            in_structure = False
        elif kind == 0x04:
            if not saw_library or in_structure or length != 4 or datatype != 0:
                raise ValueError('Invalid GDS ENDLIB boundary')
            ended = True
        position += length
    if not ended or not saw_library or in_structure:
        raise ValueError('Incomplete GDS library boundaries')
    return {'raw_sha256': hashlib.sha256(raw).hexdigest(),
            'timestamp_normalized_sha256': hashlib.sha256(normalized).hexdigest(),
            'byte_count': len(raw), 'ignored_date_records': dates}, bytes(normalized)


def gds_content_identity(candidate, oracle):
    """Return a strict timestamp-only identity proof, or None for different bytes.

    A caller may reuse one *qualified actual oracle measurement* only after the
    candidate passes native physical checks. Oracle measurement completion,
    function and every reference axis must still be validated independently.
    """
    try:
        candidate_record, candidate_bytes = _gds_identity(candidate)
        oracle_record, oracle_bytes = _gds_identity(oracle)
    except ValueError:
        # This is an optional measurement-reuse proof, not another physical
        # acceptance gate. Native-accepted encodings outside this strict parser
        # (for example padding) fall back to two independently qualified runs.
        return None
    if candidate_bytes != oracle_bytes:
        return None
    return {'schema': 'ams.spec-gds.timestamp-only-content-identity.v1',
            'identity': True, 'candidate': candidate_record, 'oracle': oracle_record,
            'ignored_fields': 'BGNLIB and BGNSTR standard creation/modification timestamps only',
            'all_other_bytes_identical': True,
            'does_not_replace_physical_or_oracle_measurement_qualification': True}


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


def run(gds, perf_dir, work, tag='pex', candidate_reuse=None, shared_workers=None):
    mfile = Path(work) / f'metrics_{tag}.txt'
    mfile.unlink(missing_ok=True)
    completion = Path(str(mfile) + '.completion.json')
    completion.unlink(missing_ok=True)
    archive = archive_directory(tag)
    export = AuditArchive(archive / 'harness', limit_bytes=4*1024**2,
                          file_limit_bytes=4*1024**2, manifest_bytes=64*1024, reserve_bytes=0)
    env = dict(os.environ, PERF_METRICS=str(mfile), PERF_AUDIT_FILE=str(Path(work) / f"port_audit_{tag}.json"),
               PERF_EVIDENCE_DIR=str(archive), PERF_AUDIT_ROLE='oracle' if tag == 'bench' else 'candidate')
    # Worker sharing is owned here: only measure_pair's concurrent distinct legs use it.
    env.pop('PERF_SHARED_SLOTS', None)
    env.pop('PERF_SHARED_LEGS', None)
    if shared_workers is not None:
        env.update(PERF_SHARED_SLOTS=str(shared_workers), PERF_SHARED_LEGS='2')
    process = None
    stdout, stderr, timed_out = '', '', False
    try:
        export.json({'role': 'oracle' if tag == 'bench' else 'candidate',
                     'input': str(Path(gds).resolve()), 'input_sha256': file_sha256(gds)}, 'input.json')
        try:
            budget = limits(perf_dir, env)
        except (OSError, ValueError) as error:
            raise InvalidPerfError(f'{tag}: invalid performance execution contract: {error}') from error
        timeout = budget['total_seconds']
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
        _validate_data(vals, tag)
        return vals, log
    finally:
        _retain_harness(export, process, stdout, stderr, timed_out, completion, mfile, candidate_reuse)


def validate_gate_declarations(gates):
    """Catch a materialized adapter declaring a different functional contract."""
    declared = tuple((key, kind, tuple(numbers)) for key, kind, numbers in gates)
    if declared != FUNCTION_GATES:
        raise InvalidPerfError('Scoring declaration differs from the common SAR functional gates')


def function_result(vals):
    """The same published aggregate predicates apply to both adapters."""
    report = []
    ok = True
    for key, kind, numbers in FUNCTION_GATES:
        value = vals.get(key)
        good = finite(value) and numbers[0] <= value <= numbers[1]
        ok = ok and good
        report.append(f'function {key}: {value!r}, {kind} {list(numbers)} -> {"pass" if good else "FAIL"}')
    return ok, report


def _validate_data(vals, role):
    """Malformed common output is an error, not a manufactured function result."""
    prefix = 'adc_multi_boundary.'
    if not isinstance(vals, dict) or any(not finite(value) for value in vals.values()):
        raise InvalidPerfError(f'{role}: nonfinite or malformed common measurements')
    for key, _kind, _numbers in FUNCTION_GATES:
        if key in MEASURED_GATE_KEYS:
            # A value outside its gate range is a functional failure; a missing or
            # impossible value from a completed deck is an acquisition error.
            if not finite(vals.get(key)) or vals[key] < 0:
                raise InvalidPerfError(f'{role}: missing or invalid measured gate result: {key}')
        elif vals.get(key) not in (0, 1):
            raise InvalidPerfError(f'{role}: missing or invalid explicit function result: {key}')
    if vals[prefix + 'function_pass'] != vals[prefix + 'cross_input_order_pass']:
        raise InvalidPerfError(f'{role}: inconsistent common function/order results')
    if vals.get(prefix + 'case_count') != 22:
        raise InvalidPerfError(f'{role}: common acquisition requires all 22 input/direction cases')
    if vals.get(prefix + 'digital_supply_case_count') != DIGITAL_SUPPLY_CASES:
        raise InvalidPerfError(f'{role}: common acquisition requires both digital-supply corner cases')
    if vals[prefix + 'digital_supply_pass'] > vals[prefix + 'function_pass']:
        raise InvalidPerfError(f'{role}: digital-supply gate passed without nominal function')
    if vals.get(prefix + 'process_corner_case_count') != PROCESS_CORNER_CASES:
        raise InvalidPerfError(f'{role}: common acquisition requires all process-corner cases')
    if vals[prefix + 'process_corner_pass'] > vals[prefix + 'function_pass']:
        raise InvalidPerfError(f'{role}: process-corner gate passed without nominal function')
    if not finite(vals.get(prefix + 'code_monotonic_case_count')) or vals[prefix + 'code_monotonic_case_count'] <= 0:
        raise InvalidPerfError(f'{role}: common acquisition requires its monotonicity result')
    if vals[prefix + 'code_monotonic_pass'] > vals[prefix + 'function_pass']:
        raise InvalidPerfError(f'{role}: monotonicity gate passed without nominal function')
    if not finite(vals.get(POWER_KEY)) or vals[POWER_KEY] < 0:
        raise InvalidPerfError(f'{role}: missing or invalid common all-port input power')
    if vals[prefix + 'function_pass'] == 1:
        required = [ERROR_KEY, prefix + 'direction_spread_max_lsb']
        required += [f'{prefix}p{i}_{direction}_boundary_lsb'
                     for i in range(11) for direction in ('up', 'down')]
        if any(not finite(vals.get(key)) or vals[key] < 0 for key in required):
            raise InvalidPerfError(f'{role}: qualified function lacks finite nonnegative boundary results')
    if vals[prefix + 'digital_supply_pass'] == 1:
        shift = vals.get(prefix + 'digital_supply_shift_max_lsb')
        if not finite(shift) or shift < 0:
            raise InvalidPerfError(f'{role}: qualified digital-supply gate lacks its finite shift result')
    if vals[prefix + 'process_corner_pass'] == 1:
        shift = vals.get(prefix + 'process_corner_shift_max_lsb')
        if not finite(shift) or shift < 0:
            raise InvalidPerfError(f'{role}: qualified process-corner gate lacks its finite shift result')


def _validate_oracle(vals):
    _validate_data(vals, 'oracle')
    ok, report = function_result(vals)
    if not ok:
        raise InvalidPerfError('The oracle layout failed functional qualification\n' + '\n'.join(report))
    if vals[POWER_KEY] <= 0:
        raise InvalidPerfError('The live oracle requires a finite positive common input-power reference')
    # Both adapters score the process-corner shift; the fixed-netlist relative
    # band has no absolute zero-reference margin, so the common oracle needs a
    # finite positive shift (a candidate zero shift remains legal).
    if not finite(vals.get(CORNER_SHIFT_KEY)) or vals[CORNER_SHIFT_KEY] <= 0:
        raise InvalidPerfError('The live oracle requires a finite positive process-corner shift reference')


def measure_pair(gds, bench, perf_dir=None):
    """Return vals, bvals, log, blog, identity after one common live experiment.

    Native physical qualification precedes this call in each verifier. Identity
    ignores only BGNLIB/BGNSTR timestamp payloads. A proof allows one complete
    live-oracle run in this invocation; otherwise both layouts are actually
    acquired. Evidence labels affect output names only. There is no job cache.
    The adapters still validate their distinct scoring domains and formulas.
    """
    pdir = Path(perf_dir) if perf_dir is not None else Path(__file__).resolve().parent
    if not pdir.is_dir() or not Path(bench).is_file():
        raise InvalidPerfError('The grader requires its common harness and actual oracle layout')
    try:
        identity = gds_content_identity(gds, bench)
    except (OSError, ValueError) as error:
        raise InvalidPerfError(f'Cannot establish framed GDS reference identity: {error}') from error
    with tempfile.TemporaryDirectory(prefix='sar-measurement-') as work:
        if identity is not None:
            bvals, blog = run(bench, pdir, work, tag='bench', candidate_reuse=identity)
            _validate_oracle(bvals)
            vals = bvals.copy()
            log = 'Candidate shares the qualified actual oracle measurement by strict GDS content proof'
        else:
            # Distinct layouts: both complete invocations run at the same time and
            # share one set of the declared case workers, so no more case chains
            # (native simulations) run at once than in a single invocation, and
            # every per-stage limit is unchanged. Leaving the block waits for both legs.
            # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
            workers = Path(work) / 'shared_case_workers'
            workers.mkdir()
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as legs:
                candidate = legs.submit(run, gds, pdir, work, shared_workers=workers)
                oracle = legs.submit(run, bench, pdir, work, tag='bench', shared_workers=workers)
            bvals, blog = oracle.result()
            vals, log = candidate.result()
            _validate_oracle(bvals)
    return vals, bvals, log, blog, identity
