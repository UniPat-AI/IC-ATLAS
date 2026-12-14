"""Single shared LDO acquisition and live-oracle reuse; no scoring policy."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .audit_export import AuditArchive, archive_directory, file_sha256
from .execution_budget import PERFORMANCE_SECONDS, CLEANUP_SECONDS
from .process_tree import run_bounded
from .gds_identity import gds_content_identity
from .contract import validate_values, qualify_oracle, NATIVE_PHASES

TIMEOUT = PERFORMANCE_SECONDS
HERE = Path(__file__).resolve().parent


class InvalidPEXError(RuntimeError):
    """The extractor could not preserve the supported physical circuit."""


class InvalidPerfError(RuntimeError):
    """The shared measurement or live reference cannot support grading."""


def _retain_harness(export, process_record, stdout, stderr, completion, metrics_file,
                    audit_file, require_port_audit, candidate_reuse=None):
    error = sys.exc_info()[1]
    actual = None
    if completion.is_file():
        try:
            actual = json.loads(completion.read_text()).get('complete')
        except (ValueError, AttributeError):
            pass
    process_record.update(required_analysis_complete=actual,
                          exception=None if error is None else {'type': type(error).__name__, 'message': str(error)[-8192:]})
    retention_issue = None
    try:
        export.json(process_record, 'process.json')
        export.file(completion, 'measurement.actual.json', required=error is None)
        export.file(metrics_file, 'metrics.txt', required=error is None)
        if require_port_audit:
            export.file(audit_file, 'port_audit.json', required=error is None)
        if candidate_reuse is not None:
            export.file(metrics_file, 'candidate.metrics.txt', required=error is None)
            export.json({'role': 'candidate', 'independent_measurement': False,
                         'measurement_source': 'same validated live-oracle observation',
                         'input_identity': candidate_reuse}, 'candidate-reuse.json')
        export.text(stdout, 'stdout.log')
        export.text(stderr, 'stderr.log')
    except Exception as failure:
        retention_issue = f'{type(failure).__name__}: {failure}'
        raise
    finally:
        export.finish(state='complete' if error is None and retention_issue is None else 'failed',
                      required_analysis_complete=actual, process=process_record,
                      retention_issue=retention_issue)

def run(gds, perf_dir, work, tag='pex', candidate_reuse=None):
    mfile = Path(work) / f'metrics_{tag}.txt'
    completion = Path(work) / f'ldo_completion_{tag}.json'
    audit_file = Path(work) / f'port_audit_{tag}.json'
    for path in (mfile, completion, audit_file):
        path.unlink(missing_ok=True)
    invocation = archive_directory('ldo-' + tag)
    export = AuditArchive(invocation / 'harness', limit_bytes=4*1024**2,
                          file_limit_bytes=4*1024**2, manifest_bytes=64*1024, reserve_bytes=0)
    env = dict(os.environ, PERF_METRICS=str(mfile), PERF_LDO_COMPLETION_FILE=str(completion),
               PERF_AUDIT_FILE=str(audit_file), PERF_EVIDENCE_DIR=str(invocation),
               PERF_AUDIT_ROLE='oracle' if tag == 'bench' else 'candidate',
               PERF_TIMEOUT='1800')
    env.pop('PERF_DATA_DIR', None)  # No unbounded legacy raw/copy retention.
    argv = ['bash', str(Path(perf_dir) / 'run_perf.sh'), '--pex', str(Path(gds).resolve())]
    process_record = {'argv': argv, 'cwd': str(work), 'limit_seconds': TIMEOUT,
                      'cleanup_limit_seconds': CLEANUP_SECONDS,
                      'launched': False, 'exit_code': None, 'timed_out': False}
    stdout, stderr = '', ''
    try:
        input_sha = file_sha256(gds)
        export.json({'input': str(Path(gds).resolve()), 'input_sha256': input_sha,
                     'role': env['PERF_AUDIT_ROLE']}, 'input.json')
        try:
            process_record['launched'] = True
            completed = run_bounded(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=TIMEOUT, cleanup_seconds=CLEANUP_SECONDS, cwd=work, env=env)
            process_record['exit_code'] = completed.returncode
            stdout, stderr = completed.stdout, completed.stderr
            process_record['descendant_cleanup'] = getattr(completed, 'descendant_cleanup', None)
        except subprocess.TimeoutExpired as error:
            process_record.update(timed_out=True, descendant_cleanup=getattr(error, 'cleanup', None))
            stdout = error.output.decode(errors='replace') if isinstance(error.output, bytes) else error.output or ''
            stderr = error.stderr.decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr or ''
            raise InvalidPerfError(f'{tag}: performance harness timed out; evidence={invocation}') from error
        except OSError as error:
            process_record['launched'] = False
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
            native = receipt['native']
            if (receipt.get('complete') is not True or receipt.get('input_sha256') != input_sha
                    or set(native) != set(NATIVE_PHASES)
                    or any(item.get('exit_code') != 0 or item.get('passed') is not True
                           or item.get('diagnostic_issue_count') != 0 for item in native.values())):
                raise ValueError('Actual LDO native/completion record is not complete')
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            raise InvalidPerfError(f'{tag}: missing or invalid LDO completion evidence: {error}') from error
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
            validate_values(vals)
        except ValueError as error:
            raise InvalidPerfError(f'{tag}: invalid shared metric set: {error}') from error
        return vals, log
    finally:
        _retain_harness(export, process_record, stdout, stderr, completion, mfile,
                        audit_file, True, candidate_reuse)


def measure_pair(gds, bench, perf_dir=None):
    """Return vals,bvals,log,blog,identity from this invocation's live evidence."""
    pdir = Path(perf_dir) if perf_dir is not None else HERE
    if not (pdir / 'run_perf.sh').is_file() or not Path(bench).is_file():
        raise InvalidPerfError('The shared acquisition requires its harness and actual oracle GDS')
    try:
        identity = gds_content_identity(gds, bench)
    except (OSError, ValueError) as error:
        raise InvalidPerfError(f'Could not inspect actual GDS identity: {error}') from error
    with tempfile.TemporaryDirectory(prefix='ldo-pair-') as work:
        if identity is not None:
            bvals, blog = run(bench, pdir, work, tag='bench', candidate_reuse=identity)
            vals, log = dict(bvals), ''
        else:
            # Independent legs: separate metric/completion/audit files, evidence
            # archives, environments and process trees. Both legs finish before
            # the shared work directory is removed.
            # The oracle leg is read first, so a candidate error is raised only after the oracle leg completed.
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix='ldo-leg') as pool:
                candidate = pool.submit(run, gds, pdir, work)
                oracle = pool.submit(run, bench, pdir, work, tag='bench')
            bvals, blog = oracle.result()
            vals, log = candidate.result()
    try:
        qualify_oracle(bvals)
    except ValueError as error:
        raise InvalidPerfError(str(error)) from error
    return vals, bvals, log, blog, identity
