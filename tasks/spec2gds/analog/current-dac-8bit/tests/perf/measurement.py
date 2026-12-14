"""One common GDS-to-metrics acquisition for both CDAC scoring adapters.

This module owns process cleanup, completion, audit retention and invocation-local
candidate/oracle acquisition. No branch selects an electrical experiment.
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

# The nominal TT deck and three global FET process-corner decks (sf is omitted:
# impractically slow OP convergence). A corner
# deck is the nominal code sweep with only its .lib section changed and Vbias
# re-adjusted so that I(255) matches the same design's TT full-scale current.
NOMINAL_DECK = 'tb_code_sweep'
CORNER_DECKS = ('tb_code_sweep_ss', 'tb_code_sweep_ff', 'tb_code_sweep_fs')
CORNER_CHAIN_KEYS = ('i_fs_target_ua', 'vbias_v', 'bias_i_fs_ua', 'bias_error')
FUNCTION_GATES = [
    ('tb_code_sweep.mono_bad', 'abs', [0.0, 0.5]),
    ('tb_code_sweep.i_fs', 'range', [514.0, 588.93]),
    ('tb_code_sweep.i_zero', 'abs', [0.0, 0.01]),
    ('tb_code_sweep.i_span', 'range', [500.0, float('inf')]),
    ('tb_code_sweep.select_input_current_max_a', 'range', [0.0, 1e-09]),
    # CORNER_GATES_BEGIN
    # Global FET corners, with Vbias re-adjusted to restore the TT full-scale current.
    ('tb_code_sweep_ss.mono_bad', 'abs', [0.0, 0.5]),
    ('tb_code_sweep_ss.i_fs_ratio', 'range', [0.99, 1.01]),
    ('tb_code_sweep_ss.i_zero', 'abs', [0.0, 0.01]),
    ('tb_code_sweep_ss.select_input_current_max_a', 'range', [0.0, 1e-09]),
    ('tb_code_sweep_ff.mono_bad', 'abs', [0.0, 0.5]),
    ('tb_code_sweep_ff.i_fs_ratio', 'range', [0.99, 1.01]),
    ('tb_code_sweep_ff.i_zero', 'abs', [0.0, 0.01]),
    ('tb_code_sweep_ff.select_input_current_max_a', 'range', [0.0, 1e-09]),
    ('tb_code_sweep_fs.mono_bad', 'abs', [0.0, 0.5]),
    ('tb_code_sweep_fs.i_fs_ratio', 'range', [0.99, 1.01]),
    ('tb_code_sweep_fs.i_zero', 'abs', [0.0, 0.01]),
    ('tb_code_sweep_fs.select_input_current_max_a', 'range', [0.0, 1e-09]),
    # CORNER_GATES_END
]
# Derived metrics, computed here from the acquired per-deck output only.
DNL_KEY = 'tb_code_sweep.dnl_max_lsb'
# Scored axes: worst case over the nominal deck and the corner decks.
INL_WORST_KEY = 'tb_code_sweep.inl_worst_lsb'
DNL_WORST_KEY = 'tb_code_sweep.dnl_worst_lsb'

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


def run(gds, perf_dir, work, tag='pex', candidate_reuse=None):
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
        timeout = budget['total_seconds']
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
        validate_measurements(vals, perf_dir, label=tag)
        derive_metrics(vals, perf_dir, label=tag)
        return vals, log
    finally:
        _retain_harness(export, process, stdout, stderr, timed_out, completion, mfile, candidate_reuse)


def check_gates(vals, gates):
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


def validate_measurements(values, perf_dir, *, label='measurement'):
    """Require the complete finite superset before either scoring adapter runs.

    Data absence is an acquisition error, even when a branch does not score the
    missing metric. Finite observations outside functional bounds remain a
    normal functional verdict; no function or scoring-domain test is done here.
    """
    contract = json.loads((Path(perf_dir) / 'analysis_contract.json').read_text())
    if [deck['name'] for deck in contract['decks']] != [NOMINAL_DECK, *CORNER_DECKS]:
        raise InvalidPerfError(f'{label}: analysis contract decks differ from the nominal and corner decks')
    required = []
    for deck in contract['decks']:
        name = deck['name']
        codes = deck['stages'][-1]['codes']
        required += [name + '.' + stem + str(code)
                     for code in codes for stem in ('iout_c', 'vout_c')]
        required += [name + '.' + key for key in (
            'i_zero', 'i_fs', 'i_span', 'lsb_ua', 'mono_bad',
            'inl_endpoint_max_lsb', 'maximum_positive_input_power_w', 'select_input_current_max_a')]
        if name != NOMINAL_DECK:
            required += [name + '.' + key for key in CORNER_CHAIN_KEYS]
    for key in required:
        if not finite(values.get(key)):
            raise InvalidPerfError(f'{label}: required common metric is missing or nonfinite: {key}')


def derive_metrics(values, perf_dir, *, label='measurement'):
    """Add per-deck DNL, the corner full-scale ratios and the worst-case axes.

    For each deck D (nominal and the process corners), over every sampled
    adjacent pair (N, N+1) whose two codes are both in the declared code list,
    DNL(N) = (I(N+1)-I(N))/lsb_ua - 1 with I = D.iout_cN and lsb_ua = D.lsb_ua in
    microamps; ``D.dnl_max_lsb`` is the maximum absolute DNL in LSB. It is
    published only when finite: a nonpositive code span yields no value.
    ``C.i_fs_ratio`` = C.i_fs / tb_code_sweep.i_fs for each corner deck C, when
    the nominal full-scale current is positive (the re-biased corner must restore
    it). The scored ``inl_worst_lsb`` and ``dnl_worst_lsb`` are the maxima over
    the nominal and corner decks, each published only when all inputs are finite. A
    value that is not published scores zero or fails its gate; it is never an
    invented number or an error. No simulation is added.
    """
    contract = json.loads((Path(perf_dir) / 'analysis_contract.json').read_text())
    derived = [deck['name'] + '.dnl_max_lsb' for deck in contract['decks']]
    derived += [name + '.i_fs_ratio' for name in CORNER_DECKS] + [INL_WORST_KEY, DNL_WORST_KEY]
    for key in derived:
        if key in values:
            raise InvalidPerfError(f'{label}: duplicate derived metric {key}')
    inls, dnls = [], []
    for deck in contract['decks']:
        name = deck['name']
        codes = deck['stages'][-1]['codes']
        present = set(codes)
        pairs = [code for code in codes if code + 1 in present]
        lsb = values.get(name + '.lsb_ua')
        worst = None
        if pairs and finite(lsb) and lsb > 0:
            try:
                worst = max(abs((values[f'{name}.iout_c{code + 1}'] - values[f'{name}.iout_c{code}']) / lsb - 1.0)
                            for code in pairs)
            except (OverflowError, ZeroDivisionError):
                worst = None
        if finite(worst):
            values[name + '.dnl_max_lsb'] = worst
        dnls.append(worst)
        inls.append(values.get(name + '.inl_endpoint_max_lsb'))
    nominal_fs = values.get(NOMINAL_DECK + '.i_fs')
    if finite(nominal_fs) and nominal_fs > 0:
        for name in CORNER_DECKS:
            corner_fs = values.get(name + '.i_fs')
            if finite(corner_fs):
                ratio = corner_fs / nominal_fs
                if finite(ratio):
                    values[name + '.i_fs_ratio'] = ratio
    if all(finite(value) for value in inls):
        values[INL_WORST_KEY] = max(inls)
    if all(finite(value) for value in dnls):
        values[DNL_WORST_KEY] = max(dnls)
    return values


def validate_reference(values, perf_dir):
    """A shared live oracle must satisfy the entire acquired output contract."""
    validate_measurements(values, perf_dir, label='oracle')
    qualified, report = check_gates(values, FUNCTION_GATES)
    if not qualified:
        raise InvalidPerfError('The oracle layout failed common functional qualification\n' + '\n'.join(report))
    # Scored references: the worst-case DNL must be positive because the
    # fixed-netlist relative band has no absolute zero-reference margin (a
    # candidate zero DNL remains legal); worst-case INL must be nonnegative.
    for key, positive in (
        (INL_WORST_KEY, False),
        (DNL_WORST_KEY, True),
        ('tb_code_sweep.maximum_positive_input_power_w', True),
    ):
        value = values.get(key)
        if not finite(value) or value < 0 or positive and value == 0:
            raise InvalidPerfError('Oracle violates the common metric domain: ' + key)


def measure_pair(gds, oracle, perf_dir=None):
    """Return vals, bvals, log, blog, identity from this invocation only.

    Strict timestamp-only identity saves one electrical call after the external
    physical checks. No earlier job, frozen scalar or source-netlist result is
    substituted. The complete common oracle output is validated before reuse.
    """
    pdir = Path(perf_dir) if perf_dir is not None else Path(__file__).resolve().parent
    if not pdir.is_dir() or not Path(oracle).is_file():
        raise InvalidPerfError('The common measurement needs its harness and actual oracle layout')
    try:
        identity = gds_content_identity(gds, oracle)
    except (OSError, ValueError) as error:
        raise InvalidPerfError('Cannot read GDS reference identity: ' + str(error)) from error
    with tempfile.TemporaryDirectory() as work:
        if identity is not None:
            bvals, blog = run(oracle, pdir, work, tag='bench', candidate_reuse=identity)
            validate_reference(bvals, pdir)
            vals = dict(bvals)
            log = 'Candidate shares the qualified actual oracle measurement by strict GDS content proof'
        else:
            # The two nonidentical legs are independent invocations: separate
            # process sessions, evidence archives, temporary trees and tagged
            # metric/audit/log files. They run concurrently, each with its own
            # unchanged per-call budget. Leaving the executor waits for both legs.
            # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                candidate_leg = pool.submit(run, gds, pdir, work)
                oracle_leg = pool.submit(run, oracle, pdir, work, tag='bench')
            bvals, blog = oracle_leg.result()
            vals, log = candidate_leg.result()
            validate_reference(bvals, pdir)
    return vals, bvals, log, blog, identity
