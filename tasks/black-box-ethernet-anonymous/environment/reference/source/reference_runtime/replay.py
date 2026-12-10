"""Streaming, cancellable row transport of the pinned, verified gate executable."""
import json
from single_instance import GATE, require_one, watch_disconnect
import os
from pathlib import Path
import secrets
import select
import signal
import socket
import subprocess
import tempfile
import threading
import time

from netlist_backend import CODEC, PROFILE, INPUTS, OUTPUTS, BATCH_FIELDS, QUALIFIER, reap
from netlist_ref_adapter import batch

MAX_ACTIVE_RUNS = 1
MAX_RUNS = 1
SCRATCH = Path(os.environ.get('REFERENCE_DIAGNOSTICS', tempfile.gettempdir()))
_lock = threading.Lock()
_slots = threading.BoundedSemaphore(MAX_ACTIVE_RUNS)
_runs = {}
_controls = {}
_pending_cleanup = {}
_stopping = threading.Event()


class ClientGone(Exception):
    pass


def status():
    with _lock:
        active = sum(proc is not None for proc in _runs.values())
        return dict(max_rows=None, timeout_sec=None, input_idle_timeout_sec=None,
                    output_idle_timeout_sec=None, max_file_bytes=None, max_output_bytes=None,
                    max_concurrent=MAX_ACTIVE_RUNS,
                    max_accepted=MAX_RUNS, running=active, accepted=len(_runs),
                    input_fields=len(INPUTS), output_fields=len(BATCH_FIELDS),
                    input_order=list(INPUTS), output_order=[name for name, _ in BATCH_FIELDS])


def pending_sessions():
    """Recoverable cleanup records share the ordinary public session listing."""
    with _lock:
        now = time.monotonic()
        pending = [dict(session=token, cleanup_pending=True, operation='run', time_fs=0,
                     idle_seconds=round(now - item['created'], 1))
                for token, item in _pending_cleanup.items()]
        return pending + [dict(session=token, operation='run', status=item['status'], time_fs=0,
                               idle_seconds=round(now-item['created'], 1))
                          for token, item in _controls.items() if token not in _pending_cleanup]


def _cleanup_run(token, lease, proc, slot):
    """Keep every ownership handle and the lease until the exact child is reaped."""
    try:
        if proc is not None:
            reap(proc)
            if proc.poll() is None:
                raise RuntimeError('owned reference process was not reaped')
    except Exception as error:
        _record_failure(token, error)
        with _lock:
            previous = _pending_cleanup.get(token)
            _pending_cleanup[token] = dict(proc=proc, lease=lease, slot=slot,
                    created=previous['created'] if previous is not None else time.monotonic(),
                    lock=previous['lock'] if previous is not None else threading.Lock())
        return False
    with _lock:
        _pending_cleanup.pop(token, None)
        _runs.pop(token, None)
        _controls.pop(token, None)
    if slot:
        _slots.release()
    lease.release()
    return True


def close_pending(token):
    with _lock:
        item = _pending_cleanup.get(token)
        control = _controls.get(token)
    if item is None:
        if control is None:
            return False
        control['cancelled'].set()
        try:
            control['conn'].shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        return True  # The owning worker retains admission until confirmed reap.
    with item['lock']:
        with _lock:
            if _pending_cleanup.get(token) is not item:
                return False
        if not _cleanup_run(token, item['lease'], item['proc'], item['slot']):
            raise RuntimeError('reference cleanup is incomplete; instance remains busy')
        return True


def close_all_pending():
    with _lock:
        tokens = list(set(_pending_cleanup) | set(_controls))
    closed = 0
    for token in tokens:
        if close_pending(token):
            closed += 1
    return closed


def canonical_row(line, number):
    try:
        values = CODEC.input_row(line.decode('ascii'))
    except (ValueError, UnicodeError):
        raise ValueError('invalid typed input row %d' % number) from None
    return ' '.join(values).encode('ascii') + b'\n'


def start(conn, rest, rows, _unused_sources=None):
    if type(rows) is not int or rows < 1:
        raise ValueError('rows must be a positive integer')
    lease = GATE.acquire("run")
    with _lock:
        if _stopping.is_set():
            lease.release()
            raise ValueError('reference is stopping')
        if len(_runs) >= MAX_RUNS:
            lease.release()
            raise ValueError('busy: %d batch runs are already accepted; retry when one finishes' % MAX_RUNS)
        token = secrets.token_hex(8)
        _runs[token] = None
        _controls[token] = dict(conn=conn, cancelled=threading.Event(), status='uploading',
                                created=time.monotonic())
    try:
        threading.Thread(target=_serve, args=(conn, rest, rows, token, lease), daemon=True).start()
    except BaseException:
        with _lock:
            _runs.pop(token, None)
            _controls.pop(token, None)
        lease.release()
        raise


def _peer_gone(conn, control):
    if _stopping.is_set() or control['cancelled'].is_set():
        return True
    ready, _, _ = select.select([conn], [], [], 0)
    if ready:
        try:
            return conn.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b''
        except BlockingIOError:
            return False
        except OSError:
            return True
    return False


def _serve(conn, rest, rows, token, lease):
    began, sent, slot, proc, final = time.monotonic(), 0, False, None, None
    with _lock:
        control = _controls[token]
    try:
        conn.settimeout(None)
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='row-', dir=SCRATCH) as temp:
            work = Path(temp)
            stimulus = work / 'input.rows'
            with stimulus.open('wb') as stream:
                received, pending = 0, rest
                max_line = sum(CODEC.inputs[n] if CODEC.formats[n] == 'b' else
                               (CODEC.inputs[n] + 3) // 4 for n in INPUTS) + len(INPUTS)
                while received < rows:
                    if control['cancelled'].is_set() or _stopping.is_set():
                        raise ClientGone()
                    lines = pending.split(b'\n')
                    pending = lines.pop()
                    for line in lines:
                        if received == rows:
                            raise ValueError('input has more than the declared rows')
                        stream.write(canonical_row(line, received))
                        received += 1
                    if received == rows:
                        if pending:
                            raise ValueError('input has more than the declared rows')
                        break
                    if len(pending) > max_line:
                        raise ValueError('input row is too long')
                    block = conn.recv(1 << 20)
                    if not block:
                        raise ClientGone()
                    pending += block
            while not _slots.acquire(timeout=0.25):
                if _peer_gone(conn, control):
                    raise ClientGone()
            slot = True

            def run_process(argv, cwd, timeout, stem):
                nonlocal proc
                code, timed_out = None, False
                with (work / 'stdout').open('wb') as stdout, (work / 'stderr').open('wb') as stderr:
                    if _peer_gone(conn, control):
                        raise ClientGone()
                    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                            cwd=cwd, start_new_session=True)
                    with _lock:
                        _runs[token] = proc
                        control['status'] = 'running'
                    try:
                        while proc.poll() is None:
                            if _peer_gone(conn, control):
                                raise ClientGone()
                            # Also waits for peer closure, without busy polling.
                            select.select([conn], [], [], .1)
                        code = proc.poll()
                    finally:
                        reap(proc)
                    code = proc.returncode if code is None else code
                return dict(exit_code=code, timed_out=timed_out, cleanup_errors=[], cleanup={'owned_remaining': []})

            actual = batch(PROFILE, stimulus, work, run_process)
            if actual['rows'] != rows:
                raise RuntimeError('reference row count changed')
            with Path(actual['path']).open('rb') as stream:
                with _lock:
                    control['status'] = 'delivering'
                for line in stream:
                    if control['cancelled'].is_set() or _stopping.is_set():
                        raise ClientGone()
                    conn.sendall((QUALIFIER.row(line.decode('ascii')) + '\n').encode('ascii'))
                    sent += 1
        final = dict(ok=True, rows=sent, elapsed_seconds=round(time.monotonic() - began, 3))
    except ValueError as error:
        final = dict(ok=False, error=str(error)[:300], rows=sent)
    except (ClientGone, BrokenPipeError, ConnectionResetError):
        final = None
    except Exception as error:
        _record_failure(token, error)
        final = dict(ok=False, error='reference run failed', infrastructure_failure=True, rows=sent)
    finally:
        if not _cleanup_run(token, lease, proc, slot):
            final = dict(ok=False, error='reference cleanup failed; use sessions to recover',
                         infrastructure_failure=True, cleanup_pending=token, rows=sent)
    try:
        if final is not None:
            conn.sendall(json.dumps(final).encode() + b'\n')
    except OSError:
        pass
    finally:
        conn.close()


def _record_failure(token, error):
    try:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        log = SCRATCH / 'replay-failures.log'
        with log.open('a') as stream:
            stream.write(json.dumps(dict(time=time.time(), run=token, error=repr(error)[:4000])) + '\n')
    except OSError:
        pass


def stop_all():
    _stopping.set()
    close_all_pending()
    with _lock:
        running = [proc for proc in _runs.values() if proc is not None]
    for proc in running:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
