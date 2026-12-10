"""Run the unchanged native executable, with streamed files and bounded diagnostics."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from bounded_log import BoundedLog
from pin_codec import FIXED_CONFIGURATION, StimulusError, normalize_file

BINDING_PATH = os.environ.get('REFERENCE_BINDING', '/opt/oracle/model/runtime-binding.json')

class BackendError(RuntimeError):
    pass

def file_sha256(path):
    with open(path, 'rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()

def load_binding(path=BINDING_PATH):
    value = json.loads(Path(path).read_text())
    if value.get('format') != 'chip-fixed-gate-runtime-v1':
        raise BackendError('invalid reference runtime binding')
    for item in [value.get(name) for name in ('model', 'runtime')] + list(value.get('support_files', [])):
        if not isinstance(item, dict) or not Path(item.get('path', '')).is_absolute():
            raise BackendError('invalid reference runtime identity')
        if file_sha256(item['path']) != item.get('sha256'):
            raise BackendError('reference runtime identity mismatch')
    if value.get('configuration') != FIXED_CONFIGURATION:
        raise BackendError('reference configuration mismatch')
    return value

def kill_group(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

def run_native_file(native, out, *, cwd, binding=None, popen_hook=None, cancelled=None):
    """One original +STIM/+OUT invocation; no normal-operation deadline."""
    binding = load_binding() if binding is None else binding
    argv = [binding['runtime']['path'], binding['model']['path'],
            '+STIM=' + str(native), '+OUT=' + str(out)]
    started, proc, log, status = time.monotonic(), None, None, 'error'
    try:
        if cancelled is not None and cancelled():
            return dict(status='cancelled', returncode=None, seconds=0, log_tail='')
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, cwd=cwd, start_new_session=True)
        log = BoundedLog(proc.stdout)
        if popen_hook is not None:
            popen_hook(proc)
        while proc.poll() is None:
            if cancelled is not None and cancelled():
                status = 'cancelled'
                break
            if log.error is not None:
                raise BackendError('reference diagnostic reader failed')
            time.sleep(.01)
        else:
            status = 'ok' if proc.returncode == 0 else 'error'
    finally:
        if proc is not None:
            kill_group(proc); proc.wait(timeout=5)
        if log is not None:
            log.close()
    return dict(status=status, returncode=proc.returncode,
        seconds=round(time.monotonic()-started, 3), log_tail=log.tail(),
        diagnostic_bytes=log.total_bytes, diagnostic_buffer_peak_bytes=log.peak_bytes)

def run_native_rows(rows, out, timeout=None, *, cwd, **kwargs):
    """Legacy convenience API; the obsolete timeout has no execution effect."""
    native = Path(cwd) / 'input.rows'
    with native.open('wb') as target:
        for row in rows:
            target.write(row.encode('ascii') + b'\n')
    return run_native_file(native, out, cwd=cwd, **kwargs)

def run_replay(libdir, top, stim, out, cfg, timeout=None, mem_bytes=0,
               user_prefix=(), cwd=None, popen_hook=None, binding=None):
    if mem_bytes or user_prefix:
        raise BackendError('reference process configuration differs')
    if cfg != FIXED_CONFIGURATION:
        raise StimulusError('configuration mismatch')
    native = Path(cwd) / 'input.rows'
    with Path(stim).open('rb') as source, native.open('wb') as target:
        normalize_file(source, target)
    return run_native_file(native, out, cwd=cwd, popen_hook=popen_hook, binding=binding)
