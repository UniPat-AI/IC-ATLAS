"""Stateful four-state pins and time on the fixed mapped netlist."""
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess
import tempfile
import time
from output_view import mask_values

FORMAT = 'fixed-cell-native-public-pins-v1'
MAX_TIME_FS = (1 << 64) - 1
IO_TIMEOUT_SECONDS = None


class TrustedModelError(RuntimeError):
    def __init__(self, message, execution):
        self.execution_result = execution
        super().__init__(message)


def enable_subreaper():
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'cannot enable owned-descendant reaping')


def stop_owned(process):
    errors = []
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass
        except OSError as error:
            errors.append('group signal: ' + str(error))
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            if sig == signal.SIGKILL:
                errors.append('model leader reap deadline')
        except OSError as error:
            errors.append('leader reap: ' + str(error))
    deadline = time.monotonic() + 3
    while True:
        try:
            pid, _ = os.waitpid(-process.pid, os.WNOHANG)
        except ChildProcessError:
            break
        except OSError as error:
            errors.append('descendant reap: ' + str(error))
            break
        if pid:
            continue
        if time.monotonic() >= deadline:
            errors.append('model descendant reap deadline')
            break
        time.sleep(0.02)
    return errors


def pipe_write(fd, data):
    with selectors.DefaultSelector() as selector:
        selector.register(fd, selectors.EVENT_WRITE)
        while data:
            selector.select()
            try:
                count = os.write(fd, data)
                if count == 0:
                    raise RuntimeError('binary native command pipe closed')
                data = data[count:]
            except BlockingIOError:
                pass


def pipe_line(fd, pending, limit):
    with selectors.DefaultSelector() as selector:
        selector.register(fd, selectors.EVENT_READ)
        while b'\n' not in pending:
            selector.select()
            try:
                chunk = os.read(fd, min(65536, limit + 1))
            except BlockingIOError:
                continue
            if not chunk:
                raise RuntimeError('binary native response pipe closed')
            pending.extend(chunk)
            if len(pending) > limit:
                raise RuntimeError('binary native reply exceeds interface width')
    line, _, rest = pending.partition(b'\n')
    pending[:] = rest
    return line.decode('ascii')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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


from gate_transport import packed, vvp_argv

class EventSimulation:
    MAX_TIME_FS = MAX_TIME_FS

    def __init__(self, executable, interface, initial_pins, *, diagnostic_directory=None, uid=None):
        self.interface = schema(interface)
        self.proc = None
        self.directory = None
        self.response = None
        self.diagnostics = None
        self.pending = bytearray()
        self.cleanup_errors = []
        self.execution_result = None
        self.diagnostic_directory = (Path(diagnostic_directory).resolve()
                                     if diagnostic_directory is not None else None)
        if self.diagnostic_directory is not None:
            self.diagnostic_directory.mkdir(parents=True, exist_ok=True)
        self.time_fs = self.time_ps = self.cycles = 0
        self.inputs = self.validate_pins(initial_pins)
        if set(self.inputs) != set(self.interface['inputs']):
            raise ValueError('binary simulation requires explicit initial values for every public input')
        self.directory = tempfile.TemporaryDirectory(prefix='fixed-cell-reference-', dir=os.environ.get('TMPDIR', '/scratch'))
        if uid is not None:
            # Keep the parent-owned directory read-only to the model. Its stdout
            # descriptor is inherited; the child cannot replace the log path.
            Path(self.directory.name).chmod(0o755)
        self.diagnostics = (Path(self.directory.name) / 'diagnostics.log').open('w+b')
        read_fd, write_fd = os.pipe()
        try:
            enable_subreaper()
            credentials = {} if uid is None else dict(user=uid, group=uid, extra_groups=[])
            self.proc = subprocess.Popen(vvp_argv(Path(executable).resolve()) + ['+INITIAL=' + packed([int(self.inputs[p], 2) for p in self.interface['inputs']]), '+OUTPUT=/proc/self/fd/%d' % write_fd],
                                         cwd=self.directory.name, stdin=subprocess.PIPE,
                                         stdout=self.diagnostics, stderr=self.diagnostics,
                                         pass_fds=(write_fd,), bufsize=0, start_new_session=True, **credentials)
            self.response = os.fdopen(read_fd, 'rb', buffering=0)
            read_fd = None
            os.set_blocking(self.proc.stdin.fileno(), False)
            os.set_blocking(self.response.fileno(), False)
        except BaseException as error:
            self._close_after_failure(error)
            raise
        finally:
            os.close(write_fd)
            if read_fd is not None:
                os.close(read_fd)
        try:
            if getattr(self, 'cancel_requested', None) is not None and self.cancel_requested.is_set():
                raise RuntimeError('session was closed while opening')
            self._command('D ' + ' '.join(self.inputs[p] for p in self.interface['inputs']))
        except BaseException as error:
            self._close_after_failure(error)
            raise

    def _close_after_failure(self, error):
        try:
            self.close()
        except BaseException as cleanup:
            error.add_note('reference cleanup failure: ' + repr(cleanup))

    def check_alive(self):
        code = self.proc.poll()
        if code is not None:
            self.execution_result = dict(raw_exit_code=code, failure='tool_signal' if code < 0 else
                                         'loader_failure' if code in (126, 127) else 'model_terminated',
                                         pid=self.proc.pid, cleanup_errors=[])
            raise TrustedModelError('fixed-cell native responder terminated: ' + str(code), self.execution_result)

    def validate_pins(self, pins):
        if not isinstance(pins, dict):
            raise ValueError('pins must be an object')
        values = {}
        for pin, value in pins.items():
            if pin not in self.interface['inputs']:
                raise ValueError('only public input pins may be driven')
            width = self.interface['inputs'][pin]
            if type(value) is int and 0 <= value < 1 << width:
                values[pin] = format(value, f'0{width}b')
            elif isinstance(value, str) and len(value) == width and not set(value) - set('01'):
                values[pin] = value
            else:
                raise ValueError('binary input must be a width-fitting integer or full-width 0/1 string')
        return values

    def _command(self, command):
        operation, *arguments = command.split()
        if operation == 'D':
            encoded = '0 %d %s' % (self.time_fs, packed([int(value, 2) for value in arguments]))
        elif operation == 'A':
            encoded = '1 %d 0' % (self.time_fs + int(arguments[0]))
        elif operation == 'R':
            encoded = '1 %d 0' % self.time_fs
        else:
            raise ValueError('unsupported native event')
        try:
            self.check_alive()
            pipe_write(self.proc.stdin.fileno(), (encoded + '\n').encode())
            limit = sum(self.interface['outputs'].values()) + len(self.interface['outputs']) + 128
            fields = pipe_line(self.response.fileno(), self.pending, limit).split()
            self.check_alive()
            if len(fields) != 2 + len(self.interface['outputs']) or fields[0] != 'O':
                raise RuntimeError('fixed-cell native simulation ended or returned an invalid response')
            if not re.fullmatch(r'[0-9]{1,20}', fields[1]):
                raise RuntimeError('invalid native simulation timestamp')
            timestamp = int(fields[1])
            if timestamp < self.time_fs or timestamp > self.MAX_TIME_FS:
                raise RuntimeError('invalid native simulation time')
            outputs = {}
            for (pin, width), bits in zip(self.interface['outputs'].items(), fields[2:]):
                bits = bits.lower()
                if len(bits) != width or set(bits) - set('01xz'):
                    raise RuntimeError('invalid fixed-cell native output')
                outputs[pin] = bits if set(bits) & set('xz') else int(bits, 2)
            self.check_alive()
        except TrustedModelError:
            raise
        except (RuntimeError, OSError, ValueError) as error:
            code = self.proc.poll()
            failure = ('tool_signal' if code is not None and code < 0 else
                       'loader_failure' if code in (126, 127) else
                       'model_timeout' if isinstance(error, TimeoutError) else 'model_protocol_failure')
            self.execution_result = dict(raw_exit_code=code, pid=self.proc.pid,
                                         failure=failure, error=repr(error), cleanup_errors=[])
            raise TrustedModelError(str(error), self.execution_result) from error
        self.time_fs, self.time_ps = timestamp, timestamp // 1000
        self.snapshot = dict(outputs=mask_values(outputs), time_fs=timestamp, time_ps=self.time_ps)
        return self.snapshot

    def drive(self, pins):
        changes = self.validate_pins(pins)
        inputs = {**self.inputs, **changes}
        result = self._command('D ' + ' '.join(inputs[p] for p in self.interface['inputs']))
        self.inputs = inputs
        return result

    def advance_fs(self, fs):
        if type(fs) is not int or fs < 0 or fs > self.MAX_TIME_FS - self.time_fs:
            raise ValueError('delay must fit the nonnegative 64-bit fs time representation')
        return self._command('A ' + str(fs))

    def advance(self, ps):
        if type(ps) is not int or ps < 0:
            raise ValueError('delay must be a nonnegative integer number of ps')
        return self.advance_fs(ps * 1000)

    def read(self):
        return self._command('R')

    def close(self):
        # A prior failed cleanup retained the exact process handle. Retry it;
        # never release capacity solely because the streams are already closed.
        if all(value is None for value in (self.proc, self.directory, self.response, self.diagnostics)):
            return
        errors = []
        pid = self.proc.pid if self.proc is not None else 'startup'
        if self.proc is not None:
            try:
                owned_errors = stop_owned(self.proc)
                errors.extend(owned_errors)
                self._owned_cleanup_failed = bool(owned_errors)
            except BaseException as error:
                self._owned_cleanup_failed = True
                errors.append('model cleanup: ' + repr(error))
            if self.proc.stdin:
                try:
                    self.proc.stdin.close()
                except BaseException as error:
                    errors.append('command close: ' + repr(error))
            if self.execution_result is not None:
                self.execution_result['raw_exit_code_after_cleanup'] = self.proc.returncode
        if self.diagnostics is not None and self.diagnostic_directory is not None:
            try:
                self.diagnostics.flush()
                log = Path(self.diagnostics.name)
                if log.is_file():
                    shutil.copyfile(log, self.diagnostic_directory / f'model-{pid}.log')
            except BaseException as error:
                errors.append('diagnostic save: ' + repr(error))
        for name in ('response', 'diagnostics'):
            stream = getattr(self, name)
            if stream is not None:
                try:
                    stream.close()
                except BaseException as error:
                    errors.append(name + ' close: ' + repr(error))
                setattr(self, name, None)
        if self.directory is not None:
            try:
                self.directory.cleanup()
            except BaseException as error:
                errors.append('scratch cleanup: ' + repr(error))
            self.directory = None
        if not getattr(self, '_owned_cleanup_failed', False):
            self.proc = None
        self.cleanup_errors.extend(errors)
        if self.execution_result is not None:
            self.execution_result['cleanup_errors'].extend(errors)
            if self.diagnostic_directory is not None:
                try:
                    (self.diagnostic_directory / f'model-{pid}.json').write_text(
                        json.dumps(self.execution_result, indent=2) + '\n')
                except BaseException as error:
                    detail = 'execution diagnostic save: ' + repr(error)
                    errors.append(detail)
                    self.cleanup_errors.append(detail)
                    self.execution_result['cleanup_errors'].append(detail)
        if errors:
            raise RuntimeError('reference cleanup errors: ' + '; '.join(errors))
