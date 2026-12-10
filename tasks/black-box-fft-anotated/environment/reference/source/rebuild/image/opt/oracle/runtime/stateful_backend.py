"""Persistent native process. No idle, lifetime or cumulative quotas."""
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from batch_backend import BackendError, kill_group
from bounded_log import BoundedLog
from pin_codec import validate_output_row

class SessionError(BackendError):
    pass

class SessionBusy(SessionError):
    pass

class GateSession:
    def __init__(self, binding, scratch, timeout=None, popen_hook=None, *, cancelled=None, attach=None):
        self.started = time.monotonic()
        self.cancelled = cancelled if cancelled is not None else threading.Event()
        self.lock, self.state_lock = threading.RLock(), threading.RLock()
        self.closed = self.cleanup_unverified = False
        self.cleanup_failure = None
        self.rows = self.bytes_in = 0
        self.last = None
        self.pending = bytearray()
        self.proc = self.input_fd = self.output_fd = self.log = self.work = self.connection = None
        if attach is not None:
            attach(self)
        try:
            with self.lock:
                if self.cancelled.is_set() or self.closed:
                    raise SessionError('session is closed')
                self.work = Path(tempfile.mkdtemp(prefix='session-', dir=scratch))
                stimulus, output = self.work/'input.rows', self.work/'output.rows'
                os.mkfifo(stimulus, 0o600); os.mkfifo(output, 0o600)
                self.input_fd = os.open(stimulus, os.O_RDWR | os.O_NONBLOCK)
                self.output_fd = os.open(output, os.O_RDONLY | os.O_NONBLOCK)
                argv = [binding['runtime']['path'], binding['model']['path'],
                        '+STIM='+str(stimulus), '+OUT='+str(output)]
                if self.cancelled.is_set():
                    raise SessionError('session is closed')
                self.proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    cwd=self.work, start_new_session=True)
                self.log = BoundedLog(self.proc.stdout)
                if popen_hook is not None:
                    popen_hook(self.proc)
                if self.cancelled.is_set():
                    raise SessionError('session is closed')
        except BaseException as error:
            try:
                self.close()
            except BaseException as cleanup:
                error.add_note('session startup cleanup: '+repr(cleanup))
            raise

    def _check(self, disconnected=None):
        if self.closed or self.cancelled.is_set():
            raise SessionError('session is closed')
        if disconnected is not None and disconnected():
            raise SessionError('client disconnected')
        if self.proc.poll() is not None:
            raise SessionError('reference process stopped')
        if self.log is not None and self.log.error is not None:
            raise SessionError('reference diagnostic reader failed')

    def _write(self, data, disconnected):
        pos = 0
        while pos < len(data):
            self._check(disconnected)
            _, writable, _ = select.select([], [self.input_fd], [], .05)
            if writable:
                try:
                    pos += os.write(self.input_fd, data[pos:])
                except BlockingIOError:
                    pass

    def _row(self, disconnected):
        while b'\n' not in self.pending:
            self._check(disconnected)
            readable, _, _ = select.select([self.output_fd], [], [], .05)
            if readable:
                try:
                    chunk = os.read(self.output_fd, 65536)
                except BlockingIOError:
                    continue
                if chunk:
                    self.pending.extend(chunk)
                else:
                    time.sleep(.005)
            # A fixed output-row framing check, not a cumulative quota.
            if len(self.pending) > 640:  # one 42-field output row is 602 bytes
                raise SessionError('reference output framing failed')
        end = self.pending.index(b'\n')+1
        row = bytes(self.pending[:end]); del self.pending[:end]
        try:
            return validate_output_row(row)
        except ValueError as error:
            raise SessionError('reference output framing failed') from error

    def step_rows(self, rows, disconnected=None, connection=None):
        if not self.lock.acquire(blocking=False):
            raise SessionBusy('busy')
        try:
            self._check(disconnected)
            with self.state_lock:
                self.connection = connection
            for row in rows:
                data = row.encode('ascii')+b'\n'
                self._write(data, disconnected)
                observed = self._row(disconnected)
                with self.state_lock:
                    self.rows += 1; self.bytes_in += len(data); self.last = observed
                yield observed
        except BaseException:
            self.close()
            raise
        finally:
            with self.state_lock:
                if self.connection is connection:
                    self.connection = None
            self.lock.release()

    def step(self, rows, disconnected=None):
        # The compatibility string result is intentionally caller-sized.
        return b''.join(self.step_rows(rows, disconnected))

    def read(self):
        with self.state_lock:
            if self.closed or self.cancelled.is_set():
                raise SessionError('session is closed')
            if self.last is None:
                return dict(status='no_sample', rows=0, time_ns=0)
            return dict(status='ok', rows=self.rows, time_ns=self.rows*10,
                sample_times_ns=[(self.rows-1)*10+4,(self.rows-1)*10+9],
                sample=self.last.decode('ascii').rstrip('\n'))

    def close(self):
        self.cancelled.set()
        with self.state_lock:
            connection = self.connection
        if connection is not None:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if self.proc is not None:
            try:
                kill_group(self.proc)
            except BaseException as error:
                self.cleanup_unverified=True; self.cleanup_failure=repr(error)
                raise SessionError('session cleanup could not be confirmed; the instance slot remains reserved') from error
        with self.lock:
            if self.cleanup_unverified:
                raise SessionError('session cleanup could not be confirmed; the instance slot remains reserved')
            if self.closed:
                return
            try:
                if self.proc is not None:
                    self.proc.wait(timeout=5)
                    if self.proc.poll() is None:
                        raise RuntimeError('session process has not exited')
                for name in ('input_fd','output_fd'):
                    fd = getattr(self,name)
                    if fd is not None:
                        os.close(fd); setattr(self,name,None)
                if self.log is not None:
                    self.log.close(); self.log=None
                if self.work is not None:
                    shutil.rmtree(self.work); self.work=None
            except BaseException as error:
                self.cleanup_unverified = True; self.cleanup_failure = repr(error)
                raise SessionError('session cleanup could not be confirmed; the instance slot remains reserved') from error
            self.closed = True
