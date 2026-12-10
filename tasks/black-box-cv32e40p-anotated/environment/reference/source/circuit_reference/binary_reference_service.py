"""Private public-pin service over one qualified cached cell model.

Only the reference runtime and public request data are read. Sessions and batch
runs share the same official model and fixed-cell pin/time driver; no hidden case selector,
expected output, scorer, source-RTL fallback, or storage initialization exists.
"""
import hashlib
from single_instance import GATE, InstanceBusy, SessionAdmission, require_one
import itertools
import json
import os
from pathlib import Path
import secrets
import selectors
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

from netlist_sim import EventSimulation, schema

REQUEST_LINE_BYTES = 16 * 1024 * 1024
STREAM_CHUNK_BYTES = 65536
RUN_MAX_CONCURRENT = 1
DEFAULT_MAX_SESSIONS = 1


def sha(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


_start_cpu = itertools.count()
_start_cpu_lock = threading.Lock()


def start_session_model(model, interface, initial_pins, diagnostics, execution_slots=None, on_construct=None):
    """Sessions retain public pin history; settled snapshots use the cached model."""
    return EventSimulation(model, interface, initial_pins, diagnostic_directory=diagnostics,
                           execution_slots=execution_slots, on_construct=on_construct)


def dispatch_events(simulation, request):
    batch = request.get('events') if request['op'] == 'events' else [request]
    if not isinstance(batch, list):
        raise ValueError('events must be a list')
    total = simulation.time_fs
    allowed = {'drive': {'op', 'pins'}, 'advance': {'op', 'fs'}, 'read': {'op'}}
    for event in batch:
        if (not isinstance(event, dict) or not isinstance(event.get('op'), str)
                or event['op'] not in allowed):
            raise ValueError('event must be drive, advance or read')
        extra = set(event) - allowed[event['op']]
        if request['op'] != 'events':
            extra.discard('session')
        if extra:
            raise ValueError('unexpected event field')
        if event['op'] == 'drive':
            simulation.validate_pins(event.get('pins'))
        elif event['op'] == 'advance':
            delay = event.get('fs')
            if type(delay) is not int or delay < 0:
                raise ValueError('delay must be a nonnegative integer fs')
            total += delay
            if total > simulation.MAX_TIME_FS:
                raise ValueError('simulation time exceeds its representation')
    samples = SpoolArray() if request['op'] == 'events' else []
    for event in batch:
        if event['op'] == 'drive':
            samples.append(simulation.drive(event['pins']))
        elif event['op'] == 'advance':
            samples.append(simulation.advance_fs(event['fs']))
        else:
            samples.append(simulation.read())
    if request['op'] == 'events':
        return dict(samples=samples, outputs=simulation.snapshot['outputs'], time_fs=simulation.time_fs)
    return samples[0]


def qualified_model(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory/'reference.json').read_text())
    if manifest.get('format') != 'chip-private-pin-reference-v1':
        raise ValueError('unsupported private reference manifest')
    required = {'interface.json', 'model-profile.json', 'model.vvp', 'named_settle.vpi',
                'netlist_sim.py', 'binary_reference_service.py', 'replay_worker.py', 'chipprobe.py', 'single_instance.py',
                'session_io.c', 'session_io.so'}
    if set(manifest.get('files', {})) != required:
        raise ValueError('reference runtime whitelist differs')
    for relative, digest in manifest['files'].items():
        path = directory/relative
        if (path.is_symlink() or not path.resolve().is_relative_to(directory)
                or not path.is_file() or sha(path) != digest):
            raise ValueError('qualified private runtime artifact changed')
    for absolute, digest in manifest.get('native_runtime_files', {}).items():
        path = Path(absolute)
        if (not path.is_absolute() or not path.resolve().is_relative_to('/opt/ppa-cad')
                or not path.is_file() or sha(path) != digest):
            raise ValueError('qualified native model runtime changed')
    interface = schema(json.loads((directory/'interface.json').read_text()))
    from netlist_sim import load_profile
    model = directory/'model-profile.json'
    profile = load_profile(model)
    if any(list(interface[group].items()) != list(profile['interface'][group].items())
           for group in ('inputs', 'outputs')):
        raise ValueError('reference pin order differs from compiled model')
    return model, interface, dict(worker=directory/'replay_worker.py', model=model)


class Session:
    def __init__(self, simulation):
        self.simulation = simulation
        self.lock = threading.Lock()
        self.opened = self.used = time.time()
        self.closed = False
        self.ready = False


class ReferenceService:
    def __init__(self, model, interface, diagnostics=None, replay=None, max_sessions=DEFAULT_MAX_SESSIONS):
        self.model, self.interface = model, interface
        self.diagnostics = diagnostics
        self.replay = replay
        self.max_sessions = require_one("max_sessions", max_sessions)
        self.sessions = {}
        self.table = threading.Lock()
        self.queries = 0
        self.runs = {}
        self.run_slots = threading.BoundedSemaphore(RUN_MAX_CONCURRENT)
        self.admission = SessionAdmission(lambda token: token in self.sessions, lambda token: self.sessions[token].simulation if self.sessions.get(token) is not None else None)

    def info(self):
        with self.table:
            open_sessions, active_runs = len(self.sessions), len(self.runs)
            active_run_tokens = list(self.runs)
        return dict(ok=True, interface=self.interface, simple_probe_policy='simple-pin-time-v1',
                    native_probe_policy='binary-native-public-pins-v1',
                    logic_state_model='four-state-public-pins-v1', native_time_unit='fs',
                    initial_pins_required=True, automatic_clock_edges=0, automatic_reset=False,
                    query_policy='unrestricted-probe-v1', queries_so_far=self.queries,
                    query_budget=None, max_sessions=self.max_sessions, open_sessions=open_sessions,
                    max_control_request_bytes=REQUEST_LINE_BYTES,
                    request_receive_timeout_sec=None, operation_timeout_sec=None,
                    session_idle_timeout_sec=None, session_lifetime_sec=None,
                    batch_run=dict(format='event-lines-v1', engine='reference-model',
                                   max_events=None, max_bytes=None, max_line_bytes=None,
                                   max_concurrent_runs=RUN_MAX_CONCURRENT, active_runs=active_runs,
                                   active_run_tokens=active_run_tokens,
                                   run_timeout_sec=None, upload_idle_timeout_sec=None, send_idle_timeout_sec=None))

    def dispatch(self, request):
        return self.admission.dispatch(request, self._dispatch)

    def _dispatch(self, request):
        if not isinstance(request, dict):
            raise ValueError('request must be an object')
        operation = request.get('op')
        fields = {'cancel': {'op', 'run'}, 'info': {'op'}, 'open': {'op', 'initial_pins'},
                  'drive': {'op', 'session', 'pins'}, 'advance': {'op', 'session', 'fs'},
                  'read': {'op', 'session'}, 'events': {'op', 'session', 'events'},
                  'close': {'op', 'session'}, 'sessions': {'op'}, 'close_all': {'op'}}
        if not isinstance(operation, str) or operation not in fields or set(request)-fields[operation]:
            raise ValueError('unsupported operation or request field')
        if operation == 'cancel':
            return self.cancel_run(request.get('run'))
        if operation == 'info':
            return self.info()
        if operation == 'sessions':
            now = time.time()
            with self.table:
                listed = [dict(session=token, open_seconds=round(now - s.opened, 1) if s is not None else 0,
                               idle_seconds=round(now - s.used, 1) if s is not None else 0,
                               time_fs=s.simulation.time_fs if s is not None else 0,
                               constructing=s is None or not s.ready) for token, s in self.sessions.items()]
            return dict(ok=True, sessions=listed, max_sessions=self.max_sessions)
        if operation == 'close_all':
            with self.table:  # sessions still starting (placeholders) are left to their opener
                victims = list(self.sessions)
                victims = [self.sessions.pop(token) for token in victims]
            for session in victims:
                if session is not None:
                    self._close(session)
            return dict(ok=True, closed=len(victims))
        if operation == 'open':
            with self.table:
                if len(self.sessions) >= self.max_sessions:
                    raise ValueError('session capacity reached: %d sessions are open (the maximum). Close sessions '
                                     'you no longer need (probe close SESSION); list them with probe sessions, or '
                                     'close every session with probe close-all' % len(self.sessions))
                token = secrets.token_hex(16)
                self.sessions[token] = None  # reserve the slot while the model starts
            try:
                def constructing(simulation):
                    with self.table:
                        if token not in self.sessions:
                            raise ValueError('session construction cancelled')
                        self.sessions[token] = Session(simulation)
                simulation = start_session_model(self.model, self.interface, request.get('initial_pins'),
                                                 self.diagnostics, execution_slots=self.run_slots,
                                                 on_construct=constructing)
            except (ValueError, TypeError, KeyError):
                with self.table:
                    self.sessions.pop(token, None)
                raise
            except Exception:
                with self.table:
                    self.sessions.pop(token, None)
                    still_open = len(self.sessions)
                raise ValueError('could not start a new reference session (%d sessions are open): the reference '
                                 'ran out of resources. Close sessions you no longer need (probe close SESSION, '
                                 'probe close-all) and retry' % still_open)
            except BaseException:
                with self.table:
                    self.sessions.pop(token, None)
                raise
            with self.table:
                session = self.sessions.get(token)
                if session is None:
                    cancelled = True
                else:
                    cancelled = False
                    session.ready = True
            if cancelled:
                simulation.close()
                raise ValueError('session construction cancelled')
            return dict(ok=True, session=token, time_fs=simulation.time_fs)
        token = request.get('session')
        with self.table:
            present = isinstance(token, str) and token in self.sessions
            session = self.sessions.get(token) if isinstance(token, str) else None
            if operation == 'close' and present and session is None:
                del self.sessions[token]
                return dict(ok=True)
        if session is None:
            if present:
                raise InstanceBusy('busy: reference session is still opening')
            raise ValueError('unknown session')
        if operation == 'close':
            with self.table:
                if self.sessions.get(token) is not session:
                    raise ValueError('unknown session')
                del self.sessions[token]
            self._close(session)
            return dict(ok=True)
        if not session.ready:
            raise InstanceBusy('busy: reference session is still opening')
        with session.lock:
            if session.closed:
                raise ValueError('unknown session')
            result = dispatch_events(session.simulation, request)
            session.used = time.time()
        with self.table:
            self.queries += 1
        return dict(ok=True, **result)

    @staticmethod
    def _close(session):
        session.simulation.cancel()
        with session.lock:
            if not session.closed:
                session.closed = True
                session.simulation.close()


    def close(self):
        with self.table:
            victims = [s for s in self.sessions.values() if s is not None]
            self.sessions.clear()
            runs = list(self.runs)
        for session in victims:
            self._close(session)
        for token in runs:
            self.cancel_run(token)

    def cancel_run(self, token):
        if type(token) is not str:
            raise ValueError('run token required')
        with self.table:
            entry = self.runs.get(token)
        if entry is None:
            raise ValueError('unknown run')
        entry['cancelled'].set()
        try:
            entry['client'].shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        if entry['process'] is not None:
            kill_group(entry['process'])
        if entry['owner_done'].is_set():
            self._finish_run(token, entry)
        return dict(ok=True, cancelling=True, run=token)

    def _finish_run(self, token, entry):
        with entry['cleanup_lock']:
            if entry['finished']:
                return
            process = entry['process']
            if process is not None:
                kill_group(process)
            if entry['workdir'] is not None:
                shutil.rmtree(entry['workdir'])
            with self.table:
                self.runs.pop(token, None)
            self.run_slots.release()
            entry['lease'].release()
            entry['finished'] = True

    def run(self, client, request, pending):
        """The original counted-lines wire protocol, with streaming disk upload.

        The complete run holds the same single-chip lease, including upload,
        output backpressure, cancellation and confirmation of child cleanup.
        """
        if set(request) - {'op', 'lines'}:
            raise ValueError('unsupported operation or request field')
        lines = request.get('lines')
        if type(lines) is not int or lines < 1:
            raise ValueError('run needs "lines": a positive number of event lines to follow')
        lease = GATE.acquire('run')
        if not self.run_slots.acquire(blocking=False):
            lease.release()
            raise ValueError('reference execution capacity is busy')
        token = secrets.token_hex(8)
        entry = dict(lease=lease, client=client, cancelled=threading.Event(), owner_done=threading.Event(),
                     cleanup_lock=threading.Lock(), finished=False, process=None, workdir=None)
        with self.table:
            self.runs[token] = entry
        try:
            entry['workdir'] = Path(tempfile.mkdtemp(prefix='run-'))
            stimulus = entry['workdir'] / 'stimulus'
            send_line(client, dict(ok=True, ready=True, run=token, max_line_bytes=None, max_bytes=None))
            error = receive_lines(client, pending, stimulus, lines)
            if error:
                send_line(client, dict(ok=False, kind='invalid_upload', error=error))
                return
            if not entry['cancelled'].is_set():
                self._replay(client, stimulus, lines, token, entry)
        finally:
            entry['owner_done'].set()
            # If cleanup fails, this entry and lease remain visible/busy so
            # cancel can be retried. Never make room for a second live model.
            self._finish_run(token, entry)

    def _replay(self, client, stimulus, lines, token, entry):
        began = time.monotonic()
        workdir = entry['workdir']
        with (workdir / 'stderr').open('wb') as stderr:
            process = subprocess.Popen([sys.executable, '-I', '-B', str(self.replay['worker']),
                                        str(self.replay['model']), str(stimulus)],
                                       cwd=workdir, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=stderr, start_new_session=True,
                                       env=dict(os.environ, TMPDIR=str(workdir)))
        entry['process'] = process
        if entry['cancelled'].is_set():
            kill_group(process)
            return
        samples, status = stream(client, process, entry['cancelled'])
        if status in ('disconnected', 'cancelled'):
            return
        code = process.wait()
        with (workdir / 'stderr').open('rb') as diagnostic:
            diagnostic.seek(0, 2)
            diagnostic.seek(max(0, diagnostic.tell() - STREAM_CHUNK_BYTES))
            detail = diagnostic.read(STREAM_CHUNK_BYTES).decode(errors='replace').strip().splitlines()
        detail = detail[-1][:300] if detail else ''
        seconds = round(time.monotonic() - began, 3)
        if code == 0:
            send_line(client, dict(ok=True, done=True, samples=samples, events=lines, seconds=seconds))
        elif code == 2:
            send_line(client, dict(ok=False, kind='invalid_stimulus', samples=samples, error=detail))
        elif code == 3:
            send_line(client, dict(ok=False, kind='simulation_failure', samples=samples,
                                   error='reference simulation failed'))
        else:
            send_line(client, dict(ok=False, kind='internal', samples=samples,
                                   error='reference replay stopped unexpectedly (%s)' % code))


def group_members(group):
    found = []
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = path.read_text().rsplit(')', 1)[1].split()
            if int(fields[2]) == group:
                found.append(int(path.parent.name))
        except (OSError, ValueError, IndexError):
            continue
    return found


def kill_group(process):
    """A bounded explicit cleanup budget, never a normal replay deadline."""
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            pass
    if group_members(process.pid):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=10)
    # A worker normally reaps its vvp before exiting; after forced KILL,
    # retain admission if any group member is still waiting for its reaper.
    deadline = time.monotonic() + 5
    while group_members(process.pid):
        if time.monotonic() >= deadline:
            raise RuntimeError('reference cleanup pending; instance remains busy; retry cancel')
        time.sleep(.02)
    if process.stdout is not None:
        process.stdout.close()


class SpoolArray:
    """An events response array streamed from disk rather than kept in RAM."""
    def __init__(self):
        self.file = tempfile.TemporaryFile(mode='w+b')

    def append(self, sample):
        self.file.write(json.dumps(sample).encode('ascii') + b'\n')

    def chunks(self):
        self.file.seek(0)
        first = True
        for line in self.file:
            if not first:
                yield b','
            yield line.rstrip(b'\n')
            first = False

    def close(self):
        self.file.close()


def send_line(client, value):
    arrays = [v for v in value.values() if isinstance(v, SpoolArray)]
    try:
        client.sendall(b'{')
        for index, (key, item) in enumerate(value.items()):
            if index:
                client.sendall(b',')
            client.sendall(json.dumps(key).encode('ascii') + b':')
            if isinstance(item, SpoolArray):
                client.sendall(b'[')
                for chunk in item.chunks():
                    client.sendall(chunk)
                client.sendall(b']')
            else:
                for chunk in json.JSONEncoder().iterencode(item):
                    client.sendall(chunk.encode('ascii'))
        client.sendall(b'}\n')
    finally:
        for array in arrays:
            array.close()


def receive_lines(client, pending, path, lines):
    """Spool without cumulative byte/line or connected idle limits."""
    client.settimeout(None)
    count = 0
    chunk = pending
    with path.open('wb') as spool:
        while True:
            if chunk:
                count += chunk.count(b'\n')
                if count > lines or (count == lines and not chunk.endswith(b'\n')):
                    return 'more data than the announced event lines'
                spool.write(chunk)
                if count == lines:
                    return None
            chunk = client.recv(STREAM_CHUNK_BYTES)
            if not chunk:
                return 'connection closed after %d of %d lines' % (count, lines)


def stream(client, process, cancelled):
    """Forward bounded chunks; a slow connected reader applies backpressure."""
    samples, carry = 0, b''
    client.settimeout(None)
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ, 'worker')
        selector.register(client, selectors.EVENT_READ, 'client')
        while True:
            if cancelled.is_set():
                kill_group(process)
                return samples, 'cancelled'
            for key, _ in selector.select(1):
                if key.data == 'client':
                    data = client.recv(STREAM_CHUNK_BYTES)
                    if not data:
                        kill_group(process)
                        return samples, 'disconnected'
                    continue
                chunk = os.read(process.stdout.fileno(), STREAM_CHUNK_BYTES)
                if not chunk:
                    if carry:
                        raise RuntimeError('incomplete reference output record')
                    return samples, 'finished'
                carry += chunk
                cut = carry.rfind(b'\n') + 1
                if not cut:
                    if len(carry) > REQUEST_LINE_BYTES:
                        raise RuntimeError('malformed reference output record')
                    continue
                complete, carry = carry[:cut], carry[cut:]
                samples += complete.count(b'\n')
                client.sendall(complete)


def read_request(client):
    client.settimeout(None)
    data = bytearray()
    while True:
        chunk = client.recv(STREAM_CHUNK_BYTES)
        if not chunk:
            raise ValueError('incomplete request')
        data.extend(chunk)
        newline = data.find(b'\n')
        if newline >= 0:
            if newline + 1 > REQUEST_LINE_BYTES:
                raise ValueError('control request exceeds 16777216 bytes')
            return json.loads(data[:newline]), bytes(data[newline + 1:])
        if len(data) >= REQUEST_LINE_BYTES:
            raise ValueError('control request exceeds 16777216 bytes')


def handle(service, client, inline=False):
    with client:
        try:
            try:
                request, rest = read_request(client)
                if isinstance(request, dict) and request.get('op') == 'run':
                    if inline:
                        raise ValueError('the reference cannot start a batch run now: close unused sessions and retry')
                    service.run(client, request, rest)
                    return
                response = service.dispatch(request)
            except (ValueError, TypeError, KeyError) as error:
                response = dict(ok=False, error=str(error)[:300], **({'busy': True} if getattr(error, 'busy', False) else {}))
            except OSError:
                return
            except Exception:
                response = dict(ok=False, error='reference operation failed; inspect info/list and close or retry cancel')
            send_line(client, response)
        except OSError:
            if isinstance(locals().get('response'), dict) and response.get('ok') and request.get('op') == 'open':
                service.dispatch({'op': 'close', 'session': response['session']})


def main():
    root = Path(__file__).resolve().parent
    model, interface, replay = qualified_model(root)
    limit = os.environ.get('PROBE_MAX_SESSIONS', str(DEFAULT_MAX_SESSIONS))
    require_one('PROBE_MAX_SESSIONS', limit)
    service = ReferenceService(model, interface,
                               os.environ.get('REFERENCE_DIAGNOSTICS', '/tmp/reference-diagnostics'),
                               replay=replay, max_sessions=int(limit))
    path = Path(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    def shutdown(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, shutdown)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(path))
            os.chmod(path, 0o666)
            server.listen(64)
            while True:
                client, _ = server.accept()
                try:
                    threading.Thread(target=handle, args=(service, client), daemon=True).start()
                except RuntimeError:  # no thread available: answer on this thread instead of stopping the service
                    handle(service, client, inline=True)
    finally:
        service.close()


if __name__ == '__main__':
    main()
