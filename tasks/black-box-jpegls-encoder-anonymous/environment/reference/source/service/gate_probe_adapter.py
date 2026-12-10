"""Reference-only adapters for an installed gate row model and pin process.

No compilation, source fallback, hidden cases, gold, grader, or scorer. The
installer supplies verified artifacts and a stateful launcher whose input reg
initializers are the supplied bits before time-zero initial processes.
"""
import hashlib
import json
import os
from pathlib import Path
import select
import secrets
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time

import row_codec
from instance_quota import INSTANCE_QUOTA, cleanup_construction
from output_qualification import load_spec, qualify_line, qualify_snapshot

OUTPUT_SPEC = load_spec()
if OUTPUT_SPEC['probe_fields'] != list(map(list, row_codec.OUTPUTS.items())):
    raise RuntimeError('reference qualification output schema differs')


class ReferenceFailure(RuntimeError):
    """Infrastructure failure; never a candidate verdict or numerical score."""


def checked(ref):
    if set(ref) != {'path', 'sha256'}:
        raise ValueError('exact artifact path and sha256 required')
    path = Path(ref['path']).resolve(strict=True)
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != ref['sha256']:
        raise ReferenceFailure('installed reference artifact changed')
    return path


def stop_owned(proc):
    """The launcher must use start_new_session=True for this direct child."""
    if proc is None:
        return
    if proc.poll() is None:
        try:
            grouped = os.getpgid(proc.pid) == proc.pid
        except ProcessLookupError:
            grouped = False
        try:
            os.killpg(proc.pid, signal.SIGTERM) if grouped else proc.terminate()
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=0.25)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL) if grouped else proc.kill()
            except ProcessLookupError:
                pass
            proc.wait(timeout=1)
    else:
        proc.wait()
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        if pipe is not None:
            pipe.close()


def require_owned(proc):
    if proc.poll() is None and os.getpgid(proc.pid) != proc.pid:
        raise ReferenceFailure('reference launcher must create its own process group')


class TypedReplay:
    """One reserved model; payload and rowfiles are disk streams without deadlines."""
    def __init__(self, model, vvp, plugin, *, scratch, diagnostics, max_runs=1):
        if max_runs != 1:
            raise ValueError('max_runs is fixed at 1')
        self.model, self.vvp, self.plugin = map(checked, (model, vvp, plugin))
        self.refs = (model, vvp, plugin)
        self.scratch, self.diagnostics = Path(scratch), Path(diagnostics)
        self.scratch.mkdir(parents=True, exist_ok=True)
        self.diagnostics.mkdir(parents=True, exist_ok=True)
        self.max_runs = 1
        self.slots = threading.BoundedSemaphore(1)
        self.lock, self.active, self.processes = threading.Lock(), 0, set()
        self.runs, self.pending_cleanup = {}, {}
        self.closed = False

    def info(self):
        with self.lock:
            return {'max_concurrent': 1, 'active': self.active,
                    'max_rows': None, 'max_seconds': None,
                    'cleanup_pending': sum(item['cleanup_pending'] for item in self.runs.values()),
                    'inputs': list(row_codec.INPUTS), 'outputs': list(row_codec.OUTPUTS)}

    def recovery_sessions(self):
        with self.lock:
            now = time.monotonic()
            return [{'session': token, 'cleanup_pending': item.get('cleanup_pending', False),
                     'operation': 'run', 'phase': item['phase'],
                     'idle_sec': round(now - item['created'], 1)}
                    for token, item in self.runs.items()]

    def _cleanup_run(self, token, item):
        """Caller holds item.lock; release each reservation once, after actual reap."""
        if item['released']:
            return True
        proc = item['proc']
        try:
            stop_owned(proc)
            if proc is not None and proc.poll() is None:
                raise ReferenceFailure('owned reference process remains live')
            if item.get('directory'):
                try:
                    shutil.rmtree(item['directory'])
                except FileNotFoundError:
                    pass
        except Exception:
            item['cleanup_pending'] = True
            item['phase'] = 'cleanup_pending'
            with self.lock:
                self.pending_cleanup[token] = item
            return False
        with self.lock:
            item['released'] = True
            self.pending_cleanup.pop(token, None)
            self.runs.pop(token, None)
            self.processes.discard(proc)
            self.active -= 1
        self.slots.release()
        item['lease'].release()
        return True

    def close_run(self, token):
        with self.lock:
            item = self.runs.get(token) if isinstance(token, str) else None
        if item is None:
            return None
        item['cancel'].set()
        item['cleanup_pending'] = True
        item['phase'] = 'cancelling'
        try:
            item['client'].shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        with item['lock']:
            try:
                stop_owned(item['proc'])
            except Exception as error:
                with self.lock:
                    self.pending_cleanup[token] = item
                raise ReferenceFailure('reference cleanup remains pending; retry close') from error
        # This is an explicit-cancellation cleanup grace, never an operation limit.
        if not item['done'].wait(2):
            return {'ok': True, 'cancel_requested': True, 'closed': False,
                    'cleanup_pending': True}
        with item['lock']:
            if not self._cleanup_run(token, item):
                raise ReferenceFailure('reference cleanup remains pending; retry close')
        return {'ok': True, 'cancel_requested': True, 'closed': True}

    def close_recovery(self, token):
        result = self.close_run(token)
        return result is not None

    def close_all_recoveries(self):
        with self.lock:
            tokens = list(self.runs)
        closed = 0
        for token in tokens:
            result = self.close_run(token)
            if result:
                closed += bool(result.get('closed'))
        return closed

    def close(self):
        with self.lock:
            self.closed = True
        self.close_all_recoveries()

    @staticmethod
    def disconnected(client):
        poller = select.poll()
        poller.register(client.fileno(), select.POLLHUP | select.POLLERR)
        return any(flags & (select.POLLHUP | select.POLLERR | select.POLLNVAL)
                   for _, flags in poller.poll(0))

    def run(self, client, reader, rows):
        if rows is not None and (type(rows) is not int or rows <= 0):
            raise ValueError('rows must be a positive integer or null for streaming')
        lease = INSTANCE_QUOTA.acquire('batch')
        if not self.slots.acquire(blocking=False):
            lease.release()
            raise ReferenceFailure('reference reservation is inconsistent')
        token = 'run-' + secrets.token_hex(16)
        item = {'proc': None, 'lease': lease, 'directory': None, 'client': client,
                'created': time.monotonic(), 'lock': threading.Lock(),
                'cancel': threading.Event(), 'done': threading.Event(),
                'released': False, 'cleanup_pending': False, 'phase': 'receiving'}
        started = time.monotonic()
        with self.lock:
            if self.closed:
                self.slots.release()
                lease.release()
                raise ReferenceFailure('reference service is closing')
            self.active += 1
            self.runs[token] = item
        try:
            client.settimeout(None)
            if rows is None:
                client.sendall(json.dumps({'ok': True, 'ready': True, 'session': token}).encode() + b'\n')
            directory = tempfile.mkdtemp(prefix='gate-run-', dir=self.scratch)
            item['directory'] = directory
            work = Path(directory)
            stimulus, observed = work/'input.rows', work/'output.rows'
            for path in (stimulus, observed):
                if not str(path).isascii() or len(os.fsencode(path)) > 1023:
                    raise ReferenceFailure('reference scratch path exceeds native row representation')
            count = 0
            with stimulus.open('wb') as target:
                while rows is None or count < rows:
                    if item['cancel'].is_set():
                        raise ReferenceFailure('reference run cancelled')
                    values = row_codec.read_native_row(reader)
                    if item['cancel'].is_set():
                        raise ReferenceFailure('reference run cancelled')
                    if values is None:
                        if rows is None:
                            break
                        raise ValueError('stimulus ended before the declared row count')
                    target.write((row_codec.encode_values(values) + '\n').encode('ascii'))
                    count += 1
            if count == 0:
                raise ValueError('stimulus has no rows')
            if item['cancel'].is_set() or self.disconnected(client):
                raise ReferenceFailure('reference client disconnected or cancelled')
            for ref in self.refs:
                checked(ref)
            argv = [str(self.vvp), '-n', '-M', str(self.plugin.parent), '-m',
                    self.plugin.stem, str(self.model), '+INPUT='+str(stimulus),
                    '+OUTPUT='+str(observed)]
            # Native diagnostics are streamed to this private disk directory.
            with (work/'stdout').open('wb') as stdout, (work/'stderr').open('wb') as stderr:
                with self.lock:
                    if self.closed or item['cancel'].is_set():
                        raise ReferenceFailure('reference service is closing or cancelled')
                    proc = subprocess.Popen(argv, cwd=work, stdin=subprocess.DEVNULL,
                                            stdout=stdout, stderr=stderr, start_new_session=True)
                    item['proc'] = proc
                    item['phase'] = 'running'
                    self.processes.add(proc)
                require_owned(proc)
                while proc.poll() is None:
                    if item['cancel'].is_set() or self.disconnected(client):
                        raise ReferenceFailure('reference client disconnected or cancelled')
                    item['cancel'].wait(0.02)
                if proc.wait() != 0:
                    raise ReferenceFailure('reference model process failed')
            if not observed.is_file():
                raise ReferenceFailure('reference model produced no rowfile')
            item['phase'] = 'output'
            widths = list(row_codec.OUTPUTS.values())
            frame_bytes = sum(widths) + len(widths)
            with observed.open('rb') as source:
                for _ in range(count):
                    if item['cancel'].is_set():
                        raise ReferenceFailure('reference run cancelled')
                    raw = source.readline(frame_bytes + 1)
                    fields = raw.rstrip(b'\n').split()
                    if (not raw.endswith(b'\n') or [len(v) for v in fields] != widths
                            or any(set(v)-set(b'01xz') for v in fields)):
                        raise ReferenceFailure('reference output row is missing or malformed')
                    client.sendall(b'C ' + qualify_line(raw.decode('ascii'), OUTPUT_SPEC).encode('ascii'))
                if source.read(1):
                    raise ReferenceFailure('reference model produced extra rows')
            return {'ok': True, 'rows': count, 'seconds': round(time.monotonic()-started, 3)}
        except BaseException:
            if 'work' in locals():
                diagnostic = self.diagnostics/work.name
                diagnostic.mkdir(exist_ok=True)
                for name in ('stdout', 'stderr'):
                    path = work/name
                    if path.exists():
                        with path.open('rb') as stream:
                            stream.seek(max(0, path.stat().st_size - 65536))
                            (diagnostic/name).write_bytes(stream.read(65536))
                (diagnostic/'error.txt').write_text('reference operation failed\n')
            raise
        finally:
            try:
                with item['lock']:
                    if not self._cleanup_run(token, item):
                        raise ReferenceFailure('batch cleanup is pending; use sessions and close to recover')
            finally:
                item['done'].set()


class PinProcess:
    """Public pin/time codec; launch(initial_bits) supplies the gate process.

    The launcher owns compilation/cache lookup and must bind these ordered bits
    in static input reg declarations. This class sends no startup command,
    performs no reset/warmup, and never chooses a different backend.
    """
    MAX_TIME_FS = (1 << 64)-1

    def __init__(self, initial_pins, interface, launch, *, startup_timeout=30,
                 cancel_event=None, cancel_check=None):
        self.interface, self.startup_timeout = interface, startup_timeout
        self.cancel_event = cancel_event or threading.Event()
        self.cancel_check = cancel_check
        self.proc, self.buffer = None, b''
        self.inputs = self.validate_pins(initial_pins)
        if set(self.inputs) != set(interface['inputs']):
            raise ValueError('initial_pins must provide every public input')
        self.inputs = {p: self.inputs[p] for p in interface['inputs']}
        try:
            self.proc = launch(dict(self.inputs))
            require_owned(self.proc)
            self.snapshot = self._read(0, startup=True)
        except BaseException:
            cleanup_construction(self)
            raise

    def validate_pins(self, pins):
        if type(pins) is not dict:
            raise ValueError('pins must be an object')
        result = {}
        for pin, value in pins.items():
            if pin not in self.interface['inputs']:
                raise ValueError('only public inputs may be driven')
            width = self.interface['inputs'][pin]
            alphabet = '01xz' if row_codec.FORMATS.get(pin) == 'b' else '01'
            if type(value) is int and 0 <= value < (1 << width):
                result[pin] = format(value, '0'+str(width)+'b')
            elif type(value) is str and len(value) == width and not set(value)-set(alphabet):
                result[pin] = value
            else:
                raise ValueError('input does not fit its public encoding')
        return result

    def _read(self, expected_fs, *, startup=False):
        deadline = time.monotonic() + self.startup_timeout if startup else None
        frame_bytes = 64 + sum(self.interface['outputs'].values()) + len(self.interface['outputs'])
        while b'\n' not in self.buffer:
            if self.cancel_event.is_set() or (self.cancel_check and self.cancel_check()):
                raise ReferenceFailure('reference operation cancelled or client disconnected')
            if deadline is not None and time.monotonic() >= deadline:
                raise ReferenceFailure('reference model startup failed')
            if not select.select([self.proc.stdout], [], [], 0.1)[0]:
                continue
            raw = os.read(self.proc.stdout.fileno(), frame_bytes + 1 - len(self.buffer))
            if not raw:
                raise ReferenceFailure('reference pin process ended before an observation')
            self.buffer += raw
            if len(self.buffer) > frame_bytes:
                raise ReferenceFailure('reference pin observation has invalid width')
        raw, self.buffer = self.buffer.split(b'\n', 1)
        try:
            fields = raw.decode('ascii').split()
        except UnicodeError as error:
            raise ReferenceFailure('reference observation is not ASCII') from error
        if (len(fields) != 3+len(self.interface['outputs']) or fields[0] != 'CPROBE'
                or fields[1] != '-15' or not fields[2].isdigit()
                or int(fields[2]) != expected_fs):
            raise ReferenceFailure('reference pin observation header differs')
        outputs = {}
        for (pin, width), word in zip(self.interface['outputs'].items(), fields[3:]):
            if len(word) != width or set(word)-set('01xz'):
                raise ReferenceFailure('reference pin observation bits differ')
            outputs[pin] = word if set(word)&set('xz') else int(word, 2)
        self.time_fs = expected_fs
        self.time_ps = expected_fs//1000
        return {'outputs': qualify_snapshot(outputs, OUTPUT_SPEC), 'time_ps': self.time_ps, 'time_fs': self.time_fs}

    def _command(self, command, expected_fs):
        try:
            self.proc.stdin.write((command+'\n').encode('ascii'))
            self.proc.stdin.flush()
            self.snapshot = self._read(expected_fs)
            return self.snapshot
        except BaseException as error:
            self.close()
            if isinstance(error, (OSError, ValueError)):
                raise ReferenceFailure('reference native I/O failed') from error
            raise

    def drive(self, pins):
        changes = self.validate_pins(pins)
        self.inputs.update(changes)
        return self._command('0 '+str(self.time_fs)+' '+''.join(self.inputs.values()), self.time_fs)

    def advance_fs(self, fs):
        if type(fs) is not int or fs < 0 or self.time_fs+fs > self.MAX_TIME_FS:
            raise ValueError('simulation time exceeds its public representation')
        absolute_fs = self.time_fs+fs
        return self._command('2 '+str(absolute_fs)+' 0', absolute_fs)

    def advance(self, ps):
        if type(ps) is not int or ps < 0:
            raise ValueError('delay must be a nonnegative integer ps')
        return self.advance_fs(ps*1000)

    def read(self):
        return self._command('1 '+str(self.time_fs)+' 0', self.time_fs)

    def close(self):
        if getattr(self, 'cancel_event', None) is not None:
            self.cancel_event.set()
        stop_owned(getattr(self, 'proc', None))
