"""Shared single-GDS observation launcher; no scoring policy selects simulation."""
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
from .gds_identity import gds_content_identity
from .audit_export import AuditArchive, archive_directory, file_sha256
from .functional_checks import check_gates, declared_gates, finite
from .output_schema import validate as validate_output_schema

TIMEOUT = int(os.environ['PERF_SCORE_TIMEOUT']) if 'PERF_SCORE_TIMEOUT' in os.environ else None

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
        validate_observation(vals, label=tag)
        return vals, log
    finally:
        _retain_harness(export, process, stdout, stderr, timed_out, completion, mfile, candidate_reuse)

run = _run


def validate_observation(values, *, label='candidate'):
    """Require shared measured data without turning a functional fail into error.

    Unconditional native measurements and observer results must be finite.
    Conditional edge delays may be absent on a complete no-edge trace, and
    droop is withheld only under the fixture's measured baseline condition.
    Finite gate failures and measured zero candidate power remain valid data.
    """
    try:
        validate_output_schema(values, label=label)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise InvalidPerfError(str(error)) from error


def validate_oracle(values):
    """One common reference must qualify the full shared experiment and both adapters."""
    validate_observation(values, label='oracle')
    qualified, report = check_gates(values, declared_gates())
    if not qualified:
        raise InvalidPerfError('The common oracle failed functional qualification\n' + '\n'.join(report))
    # Scored references: worst-case turn-on delay and all-port power are
    # positive-domain ratios. The worst-case droop axis (magnitude, nonnegative)
    # also needs a nonzero reference for the netlist zero-absolute-band
    # normalization, while a candidate's zero droop remains legitimate.
    for key in ('predrive_dynamics.turn_on_delay_worst', 'predrive_dynamics.positive_input_power_w',
                'drive_droop.droop_pd_worst'):
        value = values.get(key)
        magnitude = abs(value) if key == 'drive_droop.droop_pd_worst' and finite(value) else value
        if not finite(magnitude) or magnitude <= 0:
            raise InvalidPerfError('The common oracle has an unusable required reference metric: ' + key)


def measure_pair(gds, bench, perf_dir=None):
    """Acquire one common candidate/reference pair within this invocation only.

    Native physical checks precede this call. Exact timestamp-only identity
    permits reuse of one actual live-oracle observation. Both score adapters
    still validate its shared function gates and their reference-axis domains.
    A failed or unproven identity falls back to actual measurement of both GDS
    inputs. No score-policy argument, persistent metric cache or frozen scalar
    denominator participates in acquisition.
    """
    pdir = Path(perf_dir) if perf_dir is not None else Path(__file__).resolve().parent
    if not pdir.is_dir() or not Path(bench).is_file():
        raise InvalidPerfError('The grader requires its common harness and actual oracle layout')
    try:
        identity = gds_content_identity(gds, bench)
    except (OSError, ValueError) as error:
        raise InvalidPerfError(f'Cannot establish framed GDS reference identity: {error}') from error
    with tempfile.TemporaryDirectory(prefix='gpio_measure_pair_') as work:
        if identity is not None:
            bvals, blog = run(bench, pdir, work, tag='bench', candidate_reuse=identity)
            vals, log = bvals, 'Candidate shares the qualified actual oracle measurement by strict GDS content proof'
        else:
            # Two independent invocations run concurrently (scheduling only).
            # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
            (bvals, blog), (vals, log) = concurrent_legs(
                (run, (bench, pdir, work), {'tag': 'bench'}),
                (run, (gds, pdir, work), {}))
    validate_oracle(bvals)
    validate_observation(vals)
    return vals, bvals, log, blog, identity
