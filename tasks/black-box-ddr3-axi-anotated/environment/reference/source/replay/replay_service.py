"""Reference-only batch runs ("probe run"): replay whole stimulus files in the grading row timing.

A run is the request line {"op":"run","rows":N} followed by exactly N stimulus rows. Each stimulus
row is the line the grader writes for one row: the decimal values of every input except clk, in
interface order, separated by single spaces. Every run gets a fresh process of the model built by
build_replay.py (the qualified row driver around the verified oracle netlist), so it starts from
time zero exactly like a graded case. Output rows stream back as they are sampled: the binary value
of every output in interface order, separated by single spaces, with x for every bit the reference
leaves unknown (z is reported as x, as the grader treats both as unknown). A final JSON status line
ends every run. Runs execute on their own threads; the session service keeps answering meanwhile.
"""
import hashlib
import json
from single_instance import GATE, require_one, watch_disconnect
from output_qualification import qualify_row
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
PREFIX = HERE.parent  # /opt in the reference image
CONFIG = json.loads((HERE / 'replay.json').read_text())
MODEL_DIR = HERE / 'model'
CAD = PREFIX / 'cad'
RUNTIME = PREFIX / 'ref_runtime'
INTERFACE = json.loads((RUNTIME / 'interface.json').read_text())
INPUTS = [name for name in INTERFACE['inputs'] if name != 'clk']
OUTPUTS = list(INTERFACE['outputs'])
IN_LIMITS = [1 << INTERFACE['inputs'][name] for name in INPUTS]
OUT_WIDTHS = [INTERFACE['outputs'][name] for name in OUTPUTS]
LIMITS = CONFIG['limits']
MAX_ACTIVE, MAX_ADMITTED = require_one('replay.max_active', LIMITS['max_active']), require_one('replay.max_admitted', LIMITS['max_admitted'])
FINISH = re.compile(rb'\S+:[0-9]+: \$finish called at [0-9]+ \([0-9]*[a-z]*s\)')
OUTPUT_DIGITS = re.compile(rb'[01xzXZ]+')
STIMULUS_FORMAT = 'hex-and-four-state-input-rows-v1'
OUTPUT_FORMAT = 'binary-four-state-output-rows-v1'

_lock = threading.Lock()
_runs = {}  # recovery token -> admitted upload/execution/cleanup owner
_receipt = None


class RunRejected(Exception):
    """The caller's run request or stimulus is invalid, or the run exceeded a limit."""


class ClientGone(Exception):
    pass


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_installation():
    """Fail closed unless the built model and its receipt match every pin; run at service start."""
    global _receipt
    receipt = json.loads((MODEL_DIR / 'receipt.json').read_text())
    native = json.loads((RUNTIME / 'native_backend-runtime.json').read_text())
    problems = []
    if receipt.get('format') != 'chip-verified-netlist-batch-replay-build-v2':
        problems.append('receipt format')
    if receipt.get('driver_sha256') != CONFIG['driver_sha256'] or _sha(HERE / 'driver.v') != CONFIG['driver_sha256']:
        problems.append('boundary row driver pin')
    if receipt.get('toolchain') != CONFIG['toolchain']:
        problems.append('toolchain pins')
    if _sha(RUNTIME / 'native_backend-runtime.json') != CONFIG['native_backend_config_sha256'] or \
            receipt.get('native_backend_config_sha256') != CONFIG['native_backend_config_sha256']:
        problems.append('native backend config')
    if receipt.get('sources') != native['original_files'] or receipt.get('ordered_sources') != native['ordered_sources']:
        problems.append('reference source pins')
    call = receipt.get('compiler_call', {})
    if call.get('exit') != 0 or '-s' not in call.get('argv', []) or str(HERE / 'driver.v') not in call.get('argv', []):
        problems.append('compiler call record')
    for name, expected in native['original_files'].items():
        if _sha(PREFIX / 'oracle' / name) != expected:
            problems.append('verified oracle input ' + name)
    for name, expected in CONFIG['toolchain'].items():
        if _sha(CAD / name) != expected:
            problems.append('toolchain file ' + name)
    if _sha(MODEL_DIR / receipt.get('artifact', {}).get('path', 'replay.vvp')) != receipt.get('artifact', {}).get('sha256'):
        problems.append('model artifact')
    if problems:
        raise RuntimeError('batch replay integrity check failed: ' + ', '.join(problems))
    _receipt = receipt
    return receipt


def _check_model():
    """Per-run check of the executed artifact and simulator files against the verified receipt."""
    if _receipt is None:
        raise RuntimeError('batch replay installation was not verified')
    if _sha(MODEL_DIR / _receipt['artifact']['path']) != _receipt['artifact']['sha256']:
        raise RuntimeError('batch replay model changed')
    for name in CONFIG['run_time_tools']:
        if _sha(CAD / name) != CONFIG['toolchain'][name]:
            raise RuntimeError('batch replay simulator changed: ' + name)


def runs():
    with _lock:
        entries = list(_runs.values())
    return [{'run': state.token, 'phase': state.phase, 'rows': state.rows,
             'sampled_rows': state.sent, 'cleanup_pending': state.phase == 'cleanup_pending'}
            for state in entries]


def info():
    with _lock:
        active = sum(state.proc is not None and state.proc.poll() is None for state in _runs.values())
        admitted = len(_runs)
    return {'stimulus_format': STIMULUS_FORMAT, 'output_format': OUTPUT_FORMAT,
            'input_order': INPUTS, 'output_order': OUTPUTS, 'max_rows': None, 'timeout_sec': None,
            'max_input_bytes': None, 'max_output_bytes': None, 'max_log_bytes': None,
            'diagnostic_buffer_bytes': 65536,
            'max_concurrent': MAX_ACTIVE, 'max_admitted': MAX_ADMITTED, 'queue_wait_sec': None,
            'admission_policy': 'reject-while-instance-reserved', 'io_timeout_sec': None,
            'executing': active, 'admitted': admitted, 'runs': runs()}


class RunState:
    def __init__(self, conn, rows, lease):
        self.conn, self.rows, self.lease = conn, rows, lease
        self.token = secrets.token_hex(16)
        self.phase, self.sent, self.proc, self.worker = 'upload', 0, None, None
        self.cancelled = threading.Event()
        self.cleanup = threading.Lock()

    def interrupt(self):
        self.cancelled.set()
        try:
            self.conn.shutdown(__import__('socket').SHUT_RDWR)
        except OSError:
            pass
        proc = self.proc
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def release(self):
        with self.cleanup:
            if self.proc is not None and _kill(self.proc) is None:
                self.phase = 'cleanup_pending'
                return False
            with _lock:
                _runs.pop(self.token, None)
            self.lease.release()
            return True


def has_run(token):
    with _lock:
        return token in _runs


def cancel(token):
    with _lock:
        state = _runs.get(token)
    if state is None:
        raise ValueError('unknown run')
    state.interrupt()
    # Explicit cancellation has a bounded cleanup wait, never an operation deadline.
    if state.worker is not threading.current_thread():
        state.worker.join(timeout=5)
    if state.worker.is_alive():
        return {'ok': True, 'cancelled': True, 'cleanup_pending': True, 'run': token}
    complete = state.release()
    return {'ok': True, 'cancelled': True, 'cleanup_pending': not complete, 'run': token}


def start(conn, request, rest):
    if set(request) != {'op', 'rows'}:
        raise ValueError('a run request has exactly the fields op and rows')
    rows = request['rows']
    if type(rows) is not int or rows < 1:
        raise ValueError('rows must be a positive integer')
    lease = GATE.acquire('run')
    state = RunState(conn, rows, lease)
    state.worker = threading.Thread(target=_serve, args=(state, rest), daemon=True)
    try:
        with _lock:
            _runs[state.token] = state
            state.worker.start()
    except BaseException:
        state.release()
        raise


class StimulusValidator:
    """Validate fields incrementally; even redundant leading hexadecimal zeroes need no line buffer."""
    def __init__(self, rows):
        self.rows, self.received, self.field = rows, 0, 0
        self.digits, self.value = 0, 0

    def feed(self, block):
        for char in block:
            if self.received == self.rows:
                raise RunRejected('stimulus has more than the declared rows')
            name = INPUTS[self.field]
            if char in (32, 10):
                if not self.digits:
                    raise RunRejected('empty stimulus field at row %d' % self.received)
                if name in INTERFACE['four_state_inputs'] and self.digits != INTERFACE['inputs'][name]:
                    raise RunRejected('invalid four-state input width at row %d' % self.received)
                self.field += 1
                self.digits, self.value = 0, 0
                if char == 10:
                    if self.field != len(INPUTS):
                        raise RunRejected('stimulus row %d has the wrong number of fields' % self.received)
                    self.received += 1
                    self.field = 0
                elif self.field == len(INPUTS):
                    raise RunRejected('stimulus row %d has the wrong number of fields' % self.received)
            elif name in INTERFACE['four_state_inputs']:
                if char not in b'01xz' or self.digits >= INTERFACE['inputs'][name]:
                    raise RunRejected('invalid four-state input field at row %d' % self.received)
                self.digits += 1
            else:
                lower = char + 32 if 65 <= char <= 70 else char
                if 48 <= lower <= 57:
                    digit = lower - 48
                elif 97 <= lower <= 102:
                    digit = lower - 87
                else:
                    raise RunRejected('invalid hexadecimal input at row %d' % self.received)
                self.value = (self.value << 4) | digit
                if self.value >= IN_LIMITS[self.field]:
                    raise RunRejected('input exceeds its width at row %d' % self.received)
                self.digits += 1


def _validate_line(line, index):
    fields = line.split(b' ')
    if len(fields) != len(INPUTS):
        raise RunRejected('stimulus row %d has the wrong number of fields' % index)
    for name, limit, field in zip(INPUTS, IN_LIMITS, fields):
        if name in INTERFACE['four_state_inputs']:
            if len(field) != INTERFACE['inputs'][name] or set(field) - set(b'01xz'):
                raise RunRejected('invalid four-state input field at row %d' % index)
        elif not field or set(field.lower()) - set(b'0123456789abcdef') or int(field, 16) >= limit:
            raise RunRejected('invalid width-fitting hexadecimal input at row %d' % index)


class RowStreamValidator:
    def __init__(self, rows):
        self.rows, self.received, self.pending, self.slow = rows, 0, b'', None

    def feed(self, block):
        parts = block.split(b'\n')
        for part in parts[:-1]:
            if self.received == self.rows:
                raise RunRejected('stimulus has more than the declared rows')
            if self.slow is None and len(self.pending) + len(part) <= 65536:
                _validate_line(self.pending + part, self.received)
                self.received += 1
            else:
                if self.slow is None:
                    self.slow = StimulusValidator(self.rows)
                    self.slow.received = self.received
                    self.slow.feed(self.pending)
                self.slow.feed(part + b'\n')
                self.received = self.slow.received
                self.slow = None
            self.pending = b''
        part = parts[-1]
        if part and self.received == self.rows:
            raise RunRejected('stimulus has more than the declared rows')
        if self.slow is not None:
            self.slow.feed(part)
        elif len(self.pending) + len(part) > 65536:
            self.slow = StimulusValidator(self.rows)
            self.slow.received = self.received
            self.slow.feed(self.pending)
            self.slow.feed(part)
            self.pending = b''
        else:
            self.pending += part


def _receive(state, rest, sink):
    validator = RowStreamValidator(state.rows)
    pending = rest
    while True:
        if state.cancelled.is_set():
            raise ClientGone('cancelled')
        if pending:
            validator.feed(pending)
            sink.write(pending)
        if validator.received == state.rows:
            return
        try:
            pending = state.conn.recv(65536)
        except OSError as error:
            raise ClientGone(repr(error)) from error
        if not pending:
            raise ClientGone('stimulus ended after %d of %d rows' % (validator.received, state.rows))


def _convert(line):
    fields = line.split(b' ')
    if len(fields) != len(OUTPUTS):
        raise RuntimeError('reference row has the wrong number of outputs')
    for field, width in zip(fields, OUT_WIDTHS):
        if len(field) != width or not OUTPUT_DIGITS.fullmatch(field):
            raise RuntimeError('reference row has a malformed output value')
    return qualify_row(b' '.join(fields).lower())


def _send(conn, data):
    try:
        conn.sendall(data)
    except OSError as error:
        raise ClientGone(repr(error)) from error


def _kill(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        return proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        return None


def _execute(state, work):
    output = work / 'samples'
    output.touch()
    # All cumulative samples/diagnostics go to disk; only bounded chunks enter memory.
    with output.open('rb') as samples, (work / 'stdout').open('w+b') as stdout, (work / 'stderr').open('w+b') as stderr:
        state.phase = 'executing'
        state.proc = subprocess.Popen([str(CAD / 'bin' / 'vvp'), '-n', str(MODEL_DIR / _receipt['artifact']['path']),
                                 '+input=' + str(work / 'stimulus'), '+output=' + str(output)],
                                stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, cwd=work,
                                env={'PATH': str(CAD / 'bin') + ':/usr/bin:/bin', 'LC_ALL': 'C', 'TMPDIR': str(work)},
                                start_new_session=True)
        if state.cancelled.is_set():
            state.interrupt()
        sent, pending = 0, b''
        exit_observed = False
        while True:
            if state.cancelled.is_set():
                raise ClientGone('cancelled')
            block = samples.read(65536)
            if block:
                lines = (pending + block).split(b'\n')
                pending = lines.pop()
                # This is the output format's exact width, not an experiment-volume limit.
                if len(pending) > sum(OUT_WIDTHS) + len(OUTPUTS) - 1:
                    raise RuntimeError('malformed reference output width')
                converted = [_convert(line) for line in lines]
                if sent + len(converted) > state.rows:
                    raise RuntimeError('reference produced more rows than its stimulus')
                if converted:
                    _send(state.conn, b''.join(converted))
                    sent += len(converted)
                    state.sent = sent
            elif state.proc.poll() is not None:
                # The producer can write its final bytes between read(EOF) and poll(exit).
                # Once exit is observed, drain again before accepting the final EOF.
                if exit_observed:
                    break
                exit_observed = True
            else:
                state.cancelled.wait(0.02)
        if pending:
            raise RuntimeError('truncated reference output sample')
        code = state.proc.wait()
        if code != 0 or sent != state.rows:
            stderr.seek(0, os.SEEK_END)
            stderr.seek(max(0, stderr.tell() - 300))
            tail = stderr.read(300).decode(errors='replace')
            raise RuntimeError('reference model exit %s after %d of %d rows %s' % (code, sent, state.rows, tail))
        stdout.seek(0)
        while True:
            diagnostic = stdout.readline(65536)
            if not diagnostic:
                break
            if not diagnostic.endswith(b'\n') or not FINISH.fullmatch(diagnostic[:-1]):
                raise RuntimeError('unexpected reference simulator diagnostic')
        return sent


def _serve(state, rest):
    started = time.monotonic()
    final = None
    try:
        state.conn.setblocking(True)
        with tempfile.TemporaryDirectory(prefix='batch-run-') as directory:
            work = Path(directory)
            with (work / 'stimulus').open('wb') as sink:
                _receive(state, rest, sink)
            _check_model()
            try:
                with watch_disconnect(state.conn, state.interrupt):
                    sent = _execute(state, work)
            finally:
                # Model completion precedes removal of its files and admission release.
                if state.proc is not None and _kill(state.proc) is None:
                    state.phase = 'cleanup_pending'
                    raise RuntimeError('owned batch child has not been reaped')
        final = {'ok': True, 'rows': sent, 'elapsed_seconds': round(time.monotonic() - started, 3)}
    except RunRejected as error:
        final = {'ok': False, 'error': str(error)[:300]}
    except ClientGone:
        final = None
    except Exception:
        import sys, traceback
        traceback.print_exc(file=sys.stderr)
        if not state.cancelled.is_set():
            final = {'ok': False, 'error': 'reference batch run failed', 'infrastructure_failure': True}
    finally:
        state.release()
    try:
        if final is not None:
            _send(state.conn, json.dumps(final).encode() + b'\n')
    except ClientGone:
        pass
    finally:
        state.conn.close()


def shutdown():
    with _lock:
        states = list(_runs.values())
    for state in states:
        state.interrupt()
    for state in states:
        if state.worker is not threading.current_thread():
            state.worker.join(timeout=5)
        if not state.worker.is_alive():
            state.release()
