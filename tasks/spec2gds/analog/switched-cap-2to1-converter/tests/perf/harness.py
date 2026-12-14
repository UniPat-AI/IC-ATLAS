"""One invocation boundary for both input variants, with bounded actual evidence."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from .audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256
from .errors import InvalidPEXError, InvalidPerfError
from .execution_budget import HARNESS_TIMEOUT_SECONDS, NATIVE_SECONDS, CLEANUP_SECONDS
from .process_tree import run_bounded
from .science_contract import validate_metrics

TIMEOUT = HARNESS_TIMEOUT_SECONDS

def _execute_harness(command, *, timeout, cwd, env):
    return run_bounded(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, timeout=timeout, cleanup_seconds=CLEANUP_SECONDS, cwd=cwd, env=env)

def _retain_harness(export, process, stdout, stderr, timed_out, completion, metrics, command, started, candidate_reuse=None):
    error = sys.exc_info()[1]
    analysis_complete = None
    if completion.is_file():
        try:
            analysis_complete = json.loads(completion.read_text()).get('complete')
        except (ValueError, AttributeError):
            pass
    record = {'schema': 'sc2-harness-process-v1', 'command': command,
              'started_unix': started, 'ended_unix': time.time(),
              'returncode': process.returncode if process is not None else None,
              'timed_out': timed_out, 'required_analysis_complete': analysis_complete,
              'descendant_cleanup': getattr(process, 'descendant_cleanup', None),
              'exception': None if error is None else {'type': type(error).__name__, 'message': str(error)[-8192:]}}
    try:
        export.json(record, 'process.json')
        export.file(completion, 'sc2_completion.json', required=error is None)
        export.file(metrics, 'metrics.txt', required=error is None)
        if candidate_reuse is not None:
            export.file(metrics, 'candidate.metrics.txt', required=error is None)
            export.json({'role': 'candidate', 'independent_measurement': False,
                         'measurement_source': 'live_oracle_observation',
                         'input_identity': candidate_reuse, 'analysis_complete': analysis_complete}, 'candidate-reuse.json')
        export.text(stdout, 'stdout.log')
        export.text(stderr, 'stderr.log')
        export.finish(state='complete' if error is None else 'failed', **record)
    except EvidenceError as audit_error:
        raise InvalidPerfError('Required SC2 harness evidence could not be retained: ' + str(audit_error)) from audit_error

def _run(gds, perf_dir, work, tag='pex', candidate_reuse=None):
    mfile = Path(work) / f'metrics_{tag}.txt'
    completion = Path(work) / f'sc2_completion_{tag}.json'
    mfile.unlink(missing_ok=True)
    completion.unlink(missing_ok=True)
    archive = archive_directory(tag)
    if archive.resolve().is_relative_to(Path(work).resolve()):
        raise InvalidPerfError('Evidence archive must persist outside the grading temporary directory')
    export = AuditArchive(archive / 'harness', limit_bytes=4*1024**2,
                          file_limit_bytes=4*1024**2, manifest_bytes=64*1024, reserve_bytes=0)
    env = dict(os.environ, PERF_METRICS=str(mfile), PERF_SC2_COMPLETION=str(completion),
               PERF_EVIDENCE_RUN_DIR=str(archive), PERF_AUDIT_ROLE='oracle' if tag == 'bench' else 'candidate')
    env['PERF_TIMEOUT'] = str(NATIVE_SECONDS)
    env.pop('PERF_SCORE_TIMEOUT', None)
    env['PERF_AUDIT_FILE'] = str(Path(work) / f'port_audit_{tag}.json')
    command = ['bash', str(Path(perf_dir) / 'run_perf.sh'), '--pex', str(Path(gds).resolve())]
    process = None
    stdout, stderr, timed_out = '', '', False
    started = time.time()
    try:
        export.json({'role': env['PERF_AUDIT_ROLE'], 'input': str(Path(gds).resolve()),
                     'input_sha256': file_sha256(gds)}, 'input.json')
        try:
            process = _execute_harness(command, timeout=TIMEOUT, cwd=work, env=env)
            stdout, stderr = process.stdout or '', process.stderr or ''
        except subprocess.TimeoutExpired as error:
            timed_out = True
            stdout = error.output.decode(errors='replace') if isinstance(error.output, bytes) else error.output or ''
            stderr = error.stderr.decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
            export.json({'timed_out': True, 'descendant_cleanup': getattr(error, 'cleanup', None)}, 'timeout.json')
            raise InvalidPerfError(f'{tag}: performance harness timed out; evidence={archive}') from error
        except OSError as error:
            raise InvalidPerfError(f'{tag}: could not start performance harness: {error}') from error
        log = stdout + stderr
        errors = [line.strip() for line in log.splitlines() if line.strip().startswith('PEX_ERROR:')]
        if errors:
            raise InvalidPEXError(f'{tag}: invalid extraction\n' + '\n'.join(errors))
        perf_errors = [line.strip() for line in log.splitlines() if line.strip().startswith('PERF_ERROR:')]
        if perf_errors:
            raise InvalidPerfError(f'{tag}: invalid electrical measurement\n' + '\n'.join(perf_errors))
        if process.returncode != 0:
            raise InvalidPerfError(f'{tag}: performance harness exited {process.returncode}\n' + log[-3000:])
        try:
            receipt = json.loads(completion.read_text())
            if receipt.get('schema') != 'sc2-performance-completion-v1' or receipt.get('complete') is not True:
                raise ValueError('SC2 native refinement completion was not established')
        except (OSError, ValueError, AttributeError) as error:
            raise InvalidPerfError(f'{tag}: invalid SC2 completion receipt: {error}') from error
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
        validate_metrics(vals)
        return vals, log
    finally:
        _retain_harness(export, process, stdout, stderr, timed_out, completion, mfile, command, started, candidate_reuse)
