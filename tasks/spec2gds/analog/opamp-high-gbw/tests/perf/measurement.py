"""One single-input/pair acquisition path, independent of score policy.

All physical qualification still precedes scoring. Strict timestamp-only GDS
identity can reuse one complete live-oracle observation within this call only.
"""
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
from .functional_contract import evaluate, load, validate_measurements
from .gds_identity import gds_content_identity

class InvalidPEXError(RuntimeError):
    """The extractor could not preserve the supported physical circuit."""


class InvalidPerfError(RuntimeError):
    """The measurement or reference cannot support a valid grading result."""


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


def _leg_sessions():
    """Harness sessions started by this process; every leg is a session leader."""
    parent, result = os.getpid(), []
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = path.read_text().rsplit(')', 1)[1].split()
            pid = int(path.parent.name)
            if int(fields[1]) == parent and int(fields[3]) == pid and fields[0] != 'Z':
                result.append(pid)
        except (OSError, ValueError, IndexError):
            continue
    return result


def concurrent_legs(*legs):
    """Run independent single-input invocations concurrently; scheduling only.

    Each leg is one complete ``run`` call with its own session, timeout,
    metrics file, evidence archive and stage directories. Every leg finishes
    before any result is used. Results are read in call order, so the first
    leg's error takes precedence. An interrupted caller stops every harness
    session started here.
    """
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(legs))
    futures = []
    try:
        futures = [pool.submit(function, *args, **kwargs) for function, args, kwargs in legs]
        concurrent.futures.wait(futures)
    except BaseException:
        for session in _leg_sessions():
            _signal_session(session, signal.SIGKILL)
        raise
    finally:
        pool.shutdown(wait=True)
    return [future.result() for future in futures]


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
    if candidate_reuse is not None and error is None:
        export.file(metrics_file, 'candidate.metrics.txt', required=error is None)
        export.json({'role': 'candidate', 'measurement_source': 'live_oracle_observation',
                     'independent_measurement': False, 'analysis_complete': analysis_complete,
                     'raw_metrics_member': 'candidate.metrics.txt',
                     'input_identity': candidate_reuse}, 'candidate-reuse.json')
    export.text(stdout, 'stdout.log')
    export.text(stderr, 'stderr.log')
    export.finish(state='complete' if error is None else 'failed', **outcome)


def run(gds, perf_dir, work, tag='pex', candidate_reuse=None, *, input_kind='pex', validate_oracle=False):
    if candidate_reuse is not None and not validate_oracle:
        raise InvalidPerfError('Live-oracle validation is required before recording candidate reuse')
    if input_kind not in ('pex', 'netlist'):
        raise InvalidPerfError('Unknown common input representation')
    if not tag or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in tag):
        raise InvalidPerfError('Invalid evidence label')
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
        env['PERF_SCORE_TIMEOUT'] = str(timeout)
        try:
            process = subprocess.Popen(
                ['bash', str(Path(perf_dir) / 'run_perf.sh'), '--pex' if input_kind == 'pex' else '--netlist', str(Path(gds).resolve())],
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
        try:
            validate_measurements(vals)
        except ValueError as error:
            raise InvalidPerfError(f'{tag}: incomplete common measurement: {error}') from error
        if validate_oracle:
            require_valid_reference(vals)
        return vals, log
    finally:
        _retain_harness(export, process, stdout, stderr, timed_out, completion, mfile, candidate_reuse)


def check_gates(values, declared=None):
    """Both adapters consume the exact common gate list; no branch overrides."""
    contract, _ = load()
    gates = [(gate['key'], gate['kind'], gate['arguments']) for gate in contract['gates']]
    if declared is not None and declared != gates:
        raise InvalidPerfError('Scoring adapter gate declarations differ from the common functional contract')
    result = evaluate(values)
    report = [f'function {gate["key"]}: {gate["observed"]!r}, {gate["kind"]} {gate["arguments"]}'
              + (' -> pass' if gate['passed'] else ' -> FAIL') for gate in result['gates']]
    if 'pi.rails_valid' in values and not values.get('pi.rails_valid'):
        report.append('function pi: supply-rail-R offset unavailable (rails-R extraction, seeded DC ramp or '
                      'vout=1.65 V crossing missing/nonconverged) -> FAIL')
    return result['passed'], report


def require_valid_reference(values):
    """Validate the common full output before any within-call oracle reuse."""
    passed, report = check_gates(values)
    if not passed:
        raise InvalidPerfError('The live oracle failed the common functional contract\n' + '\n'.join(report))
    for key in ('av0.av0_lin_worst', 'av0.ugf_worst', 'av0.dut_quiescent_input_power_w'):
        value = values.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise InvalidPerfError('The live oracle has no finite positive reference for ' + key)
    for key in ('cmrr.cmrr_100k', 'cmrr.cmrr_100k_bounded', 'pi.rails_offset_v'):
        value = values.get(key)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise InvalidPerfError('The live oracle has no finite reference for ' + key)
        try:
            linear = 10.0 ** (value / 20.0)
        except OverflowError as error:
            raise InvalidPerfError('The live oracle linear CMRR is outside the finite domain: ' + key) from error
        if not math.isfinite(linear) or linear <= 0:
            raise InvalidPerfError('The live oracle linear CMRR is not finite and positive: ' + key)


def measure_pair(candidate, oracle, *, perf_dir=None):
    """Return vals, bvals, log, blog, identity from the same live experiment.

    Input conformance/physical checks are the caller's prior responsibility.
    This function performs no fixed-target LVS and has no cross-job cache.
    The common oracle validation covers the complete metric superset even when
    a particular scoring adapter uses fewer axes.
    """
    candidate, oracle = Path(candidate), Path(oracle)
    pdir = Path(perf_dir) if perf_dir is not None else Path(__file__).resolve().parent
    if not candidate.is_file() or not oracle.is_file() or not (pdir / 'run_perf.sh').is_file():
        raise InvalidPerfError('Common acquisition requires the actual candidate, oracle and simulation tree')
    try:
        identity = gds_content_identity(candidate, oracle)
    except OSError as error:
        raise InvalidPerfError('Could not read candidate/oracle identity inputs: ' + str(error)) from error
    with tempfile.TemporaryDirectory(prefix='opamp_measure_pair_') as work:
        if identity is not None:
            bvals, blog = run(oracle, pdir, work, tag='bench',
                              candidate_reuse=identity, validate_oracle=True)
            vals, log = dict(bvals), ''
        else:
            # Two independent invocations run concurrently (scheduling only).
            # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
            (bvals, blog), (vals, log) = concurrent_legs(
                (run, (oracle, pdir, work), {'tag': 'bench', 'validate_oracle': True}),
                (run, (candidate, pdir, work), {'tag': 'pex'}))
    return vals, bvals, log, blog, identity
