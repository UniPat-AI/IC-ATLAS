"""Common BG acquisition, live-oracle validation and invocation-local identity reuse.

Scoring adapters never select decks, solver settings, measurement windows,
completion rules, environment or cleanup. There is no persistent metric cache.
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
from .gds_identity import gds_content_identity
from .measurement_contract import MeasurementContractError, contract, derive_metrics, evaluate_function, validate_metrics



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
        try:
            validate_metrics(vals, perf_dir)
            # Scored derived metrics (worst temperature span, line regulation)
            # from this same acquisition; no additional simulation.
            derive_metrics(vals, perf_dir)
        except MeasurementContractError as error:
            raise InvalidPerfError(f'{tag}: incomplete common BG measurements: {error}') from error
        if candidate_reuse is not None:
            validate_oracle(vals, perf_dir)
        return vals, log
    finally:
        _retain_harness(export, process, stdout, stderr, timed_out, completion, mfile, candidate_reuse)


def validate_oracle(values, perf_dir=None):
    """Require common function and the union of both existing reference domains."""
    try:
        function = evaluate_function(values, perf_dir)
        measured = validate_metrics(values, perf_dir)
    except MeasurementContractError as error:
        raise InvalidPerfError('Oracle common measurement is incomplete: ' + str(error)) from error
    if not function['passed']:
        raise InvalidPerfError('Oracle failed the common BG functional gates: ' + json.dumps(function))
    for key, domain in contract(perf_dir)['oracle_reference_domains'].items():
        if domain not in ('positive', 'nonnegative'):
            raise InvalidPerfError('Unsupported oracle reference domain: ' + domain)
        # Required metrics were checked above; derived axes come from derive_metrics.
        value = measured.get(key, values.get(key))
        if type(value) not in (int, float) or not math.isfinite(value):
            raise InvalidPerfError('Oracle requires a finite ' + domain + ' reference metric: ' + key)
        if value < 0 or domain == 'positive' and value == 0:
            raise InvalidPerfError('Oracle requires a ' + domain + ' reference metric: ' + key)
    return function


def run(gds, perf_dir=None, *, tag='pex', candidate_reuse=None):
    """Acquire the full common output from one GDS; tag only names evidence."""
    pdir = Path(perf_dir) if perf_dir is not None else Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='bg_measurement_') as work:
        return _run(gds, pdir, work, tag=tag, candidate_reuse=candidate_reuse)


def measure_pair(candidate, oracle, perf_dir=None):
    """Return vals,bvals,log,blog,identity with no cross-job measurement cache."""
    pdir = Path(perf_dir) if perf_dir is not None else Path(__file__).resolve().parent
    identity = gds_content_identity(candidate, oracle)
    if identity is not None:
        bvals, blog = run(oracle, pdir, tag='bench', candidate_reuse=identity)
        validate_oracle(bvals, pdir)
        vals, log = dict(bvals), ''
    else:
        # Distinct inputs: the two legs share nothing (own process session,
        # temporary directory, evidence archive and per-leg limit), so they run
        # concurrently. Both legs finish before either result is used.
        # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as legs:
            candidate_leg = legs.submit(run, candidate, pdir, tag='pex')
            oracle_leg = legs.submit(run, oracle, pdir, tag='bench')
        bvals, blog = oracle_leg.result()
        vals, log = candidate_leg.result()
        validate_oracle(bvals, pdir)
    try:
        validate_metrics(vals, pdir)
    except MeasurementContractError as error:
        raise InvalidPerfError('Candidate common measurement is incomplete: ' + str(error)) from error
    return vals, bvals, log, blog, identity
