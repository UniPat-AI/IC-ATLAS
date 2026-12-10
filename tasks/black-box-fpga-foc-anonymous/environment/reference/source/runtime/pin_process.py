"""Transport for a precompiled private netlist model's public pin protocol.

This module starts only the explicitly supplied executable. It has no source
selection, synthesis, compilation, hidden stimulus, gold or scoring path.
"""
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import tempfile
import time
import threading
import shutil
import secrets

MAX_TIME_FS = (1 << 64) - 1
COMMAND_TIMEOUT_SEC = None

class CleanupError(RuntimeError):
    def __init__(self, failures):
        self.failures = failures
        super().__init__(json.dumps(dict(cleanup_failures=failures)))


class RequestError(ValueError):
    pass


class TrustedReplyError(RuntimeError):
    pass


def cleanup_process(process, group=False):
    failures = []
    for sig, timeout in ((signal.SIGTERM, 3), (signal.SIGKILL, 3)):
        try:
            if group:
                os.killpg(process.pid, sig)
            elif process.poll() is None:
                process.send_signal(sig)
        except ProcessLookupError:
            pass
        except OSError as error:
            failures.append(dict(operation='signal', signal=int(sig), error=str(error)))
        if group and sig == signal.SIGTERM:
            deadline = time.monotonic() + 0.05
            while time.monotonic() < deadline:
                time.sleep(min(0.01, max(0, deadline - time.monotonic())))
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            failures.append(dict(operation='wait', timeout=timeout, error='timeout'))
    return failures


def schema(interface):
    if not isinstance(interface, dict):
        raise ValueError('interface must be an object')
    result = {}
    seen = set()
    for direction in ('inputs', 'outputs'):
        pins = interface.get(direction)
        if not isinstance(pins, dict) or not pins:
            raise ValueError('interface requires nonempty input and output maps')
        for name, width in pins.items():
            if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name)
                    or name in seen or type(width) is not int or width <= 0):
                raise ValueError('invalid public port schema')
            seen.add(name)
        result[direction] = dict(pins)
    return result


class EventSimulation:
    MAX_TIME_FS = MAX_TIME_FS

    def __init__(self, executable, interface, initial_pins, *, diagnostic_directory=None, uid=None,
                 command_timeout_sec=COMMAND_TIMEOUT_SEC, on_started=None):
        self.interface = schema(interface)
        self.proc = None
        self.directory = None
        self.response = None
        self.diagnostics = None
        self.command_timeout_sec = command_timeout_sec
        self.close_lock = threading.RLock()
        self.reply_buffer = bytearray()
        self.cleanup_failures = []
        self.closed = False
        self.diagnostic_directory = (Path(diagnostic_directory).resolve()
                                     if diagnostic_directory is not None else None)
        if self.diagnostic_directory is not None:
            self.diagnostic_directory.mkdir(parents=True, exist_ok=True)
        self.time_fs = self.time_ps = self.cycles = 0
        self.inputs = self.validate_pins(initial_pins)
        if set(self.inputs) != set(self.interface['inputs']):
            raise RequestError('simulation requires explicit binary initial values for every public input')
        self.directory = tempfile.TemporaryDirectory(prefix='binary-native-reference-',
                                                    dir=os.environ.get('TMPDIR', '/scratch'))
        if uid is not None:
            # Keep the parent-owned directory read-only to the model. Its stdout
            # descriptor is inherited; the child cannot replace the log path.
            Path(self.directory.name).chmod(0o755)
        self.diagnostics = (Path(self.directory.name) / 'diagnostics.log').open('w+b')
        read_fd, write_fd = os.pipe()
        try:
            credentials = {} if uid is None else dict(user=uid, group=uid, extra_groups=[])
            self.proc = subprocess.Popen([str(Path(executable).resolve()), str(write_fd)],
                                         cwd=self.directory.name, stdin=subprocess.PIPE,
                                         stdout=self.diagnostics, stderr=self.diagnostics,
                                         pass_fds=(write_fd,), bufsize=0, start_new_session=True, **credentials)
            if on_started is not None:
                on_started(self)
            os.set_blocking(self.proc.stdin.fileno(), False)
            os.set_blocking(read_fd, False)
            self.response = os.fdopen(read_fd, 'rb', buffering=0)
            read_fd = None
        except BaseException as primary:
            self.close(primary=primary)
            raise
        finally:
            os.close(write_fd)
            if read_fd is not None:
                os.close(read_fd)
        try:
            self._command('D ' + ' '.join(self.inputs[p] for p in self.interface['inputs']))
        except BaseException as primary:
            self.close(primary=primary)
            raise

    def validate_pins(self, pins):
        if not isinstance(pins, dict):
            raise RequestError('pins must be an object')
        values = {}
        for pin, value in pins.items():
            if pin not in self.interface['inputs']:
                raise RequestError('only public input pins may be driven')
            width = self.interface['inputs'][pin]
            if type(value) is int and 0 <= value < 1 << width:
                values[pin] = format(value, f'0{width}b')
            elif isinstance(value, str) and len(value) == width and not set(value) - set('01'):
                values[pin] = value
            else:
                raise RequestError('binary input must be a width-fitting integer or full-width 0/1 string')
        return values

    def _command(self, command):
        pending = memoryview((command + '\n').encode())
        reply_bound = 32 + sum(width + 1 for width in self.interface['outputs'].values())
        def ready(selector):
            while True:
                if self.closed:
                    raise RuntimeError('native operation was cancelled')
                events = selector.select(0.1)
                if events:
                    return
                if self.proc.poll() is not None:
                    raise RuntimeError('native process exited before its complete reply')
        with selectors.DefaultSelector() as selector:
            selector.register(self.proc.stdin, selectors.EVENT_WRITE)
            while pending:
                ready(selector)
                try:
                    count = os.write(self.proc.stdin.fileno(), pending)
                    pending = pending[count:]
                except BlockingIOError:
                    continue
            selector.unregister(self.proc.stdin)
            selector.register(self.response, selectors.EVENT_READ)
            while b'\n' not in self.reply_buffer:
                ready(selector)
                try:
                    chunk = os.read(self.response.fileno(), 65536)
                except BlockingIOError:
                    continue
                if not chunk:
                    raise RuntimeError('binary native reply pipe closed; raw exit=' + str(self.proc.poll()))
                self.reply_buffer.extend(chunk)
                if len(self.reply_buffer) > reply_bound:
                    raise RuntimeError('native sample does not fit the fixed pin/time schema')
        line, _, tail = self.reply_buffer.partition(b'\n')
        self.reply_buffer = bytearray(tail)
        try:
            fields = line.decode('ascii').split()
        except UnicodeDecodeError as error:
            raise TrustedReplyError('non-ASCII native reply') from error
        if len(fields) != 2 + len(self.interface['outputs']) or fields[0] != 'O':
            raise TrustedReplyError('binary native simulation ended or returned an invalid response')
        if not re.fullmatch('[0-9]{1,20}', fields[1]):
            raise TrustedReplyError('invalid native simulation timestamp: ' + fields[1][:80])
        timestamp = int(fields[1])
        if timestamp < self.time_fs or timestamp > self.MAX_TIME_FS:
            raise TrustedReplyError('invalid native simulation time')
        outputs = {}
        for (pin, width), bits in zip(self.interface['outputs'].items(), fields[2:]):
            if len(bits) != width or set(bits) - set('01xz'):
                raise TrustedReplyError('invalid native output')
            outputs[pin] = int(bits, 2) if not set(bits) - set('01') else bits
        self.time_fs, self.time_ps = timestamp, timestamp // 1000
        self.snapshot = dict(outputs=outputs, time_fs=timestamp, time_ps=self.time_ps)
        return self.snapshot

    def drive(self, pins):
        changes = self.validate_pins(pins)
        inputs = {**self.inputs, **changes}
        result = self._command('D ' + ' '.join(inputs[p] for p in self.interface['inputs']))
        self.inputs = inputs
        return result

    def advance_fs(self, fs):
        if type(fs) is not int or fs < 0 or fs > self.MAX_TIME_FS - self.time_fs:
            raise RequestError('delay must fit the nonnegative 64-bit fs time representation')
        return self._command('A ' + str(fs))

    def advance(self, ps):
        if type(ps) is not int or ps < 0:
            raise RequestError('delay must be a nonnegative integer number of ps')
        return self.advance_fs(ps * 1000)

    def read(self):
        return self._command('R')

    def close(self, primary=None):
        with self.close_lock:
            return self._close(primary=primary)

    def _close(self, primary=None):
        if self.closed:
            # Retry an earlier failed process cleanup without reusing closed
            # transport descriptors. The service retains the chip slot until
            # this child is actually reaped.
            if self.proc is not None:
                failures = cleanup_process(self.proc, group=True) if self.proc.poll() is None else []
                self.reaped_raw_exit_code = self.proc.returncode
                if failures:
                    if primary is not None:
                        primary.add_note(str(CleanupError(failures)))
                    else:
                        raise CleanupError(failures)
            return
        self.closed = True
        failures = []
        def attempt(operation, action):
            try:
                action()
            except Exception as error:
                failures.append(dict(operation=operation, type=type(error).__name__,
                                     errno=getattr(error, 'errno', None), error=str(error)))
        if self.proc is not None:
            self.original_raw_exit_code = self.proc.poll()
            if self.proc.poll() is None and self.proc.stdin is not None:
                # Explicit close/cancel may interrupt a simulator blocked in
                # its command reader. Ask it to finish before signal escalation;
                # this is a reap grace period, never an operation deadline.
                try:
                    os.write(self.proc.stdin.fileno(), b'Q\n')
                    self.proc.wait(timeout=0.5)
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    pass
            failures.extend(cleanup_process(self.proc, group=True))
            self.reaped_raw_exit_code = self.proc.returncode
            if self.proc.stdin:
                attempt('stdin.close', self.proc.stdin.close)
        if self.diagnostics is not None and self.diagnostic_directory is not None:
            attempt('diagnostics.flush', self.diagnostics.flush)
            # Open a separate descriptor: seeking the shared stdout descriptor
            # could change where a running child writes its next diagnostic.
            log = Path(self.diagnostics.name)
            def save_diagnostics():
                if not log.is_file():
                    return
                pid = self.proc.pid if self.proc is not None else 'startup'
                fd, name = tempfile.mkstemp(prefix=f'.model-{pid}-', dir=self.diagnostic_directory)
                try:
                    with os.fdopen(fd, 'wb') as target, log.open('rb') as source:
                        shutil.copyfileobj(source, target, length=1024 * 1024)
                    os.replace(name, self.diagnostic_directory / f'model-{pid}-{secrets.token_hex(8)}.log')
                finally:
                    Path(name).unlink(missing_ok=True)
            attempt('diagnostics.save', save_diagnostics)
        if self.response is not None:
            attempt('response.close', self.response.close)
        if self.diagnostics is not None:
            attempt('diagnostics.close', self.diagnostics.close)
        if self.directory is not None:
            attempt('tempdir.cleanup', self.directory.cleanup)
        self.cleanup_failures.extend(failures)
        if failures:
            if primary is not None:
                primary.add_note(str(CleanupError(failures)))
            else:
                raise CleanupError(failures)
