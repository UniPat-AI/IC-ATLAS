"""Private fixed-cell reference service; no dependency on verifier files or code."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

SOCKET_TIMEOUT_SECONDS = None
MAX_REQUEST_BYTES = 16 * 1024 * 1024

# Batch runs replay a whole stimulus file in the grading cycle timing on a fresh replay model: the
# reference hardware compiled with the grader's own pin driver and compile command. One process per
# run, started from time zero; output is streamed while it runs. Limits are reported by `info`.
MAX_RUNS = 1
MAX_RUN_BYTES = None
MAX_RUN_CYCLES = None
RUN_TIMEOUT_SECONDS = None
RUN_IO_TIMEOUT_SECONDS = None
RUN_LOG_LIMIT_BYTES = None
LOG_MEMORY_BUFFER_BYTES = 16 * 1024 * 1024
SAMPLE_LINES = re.compile(rb'(?:[0-9]+ [LH] [01xz] [0-9a-fxz]{8} [01xz] [0-9a-fxz]{8} [0-9a-fxz]{8} [01xz] [01xz] [0-9a-fxz]{8} [0-9a-fxz]{8} [0-9a-fxz]{8} [01xz] [01xz] [0-9a-fxz]{8} [0-9a-fxz]{8}\n)*')
DRIVER_INPUT_ERRORS = {'invalid binary input cycle': 'is not seven fields: RST (decimal 0 or 1) and six hexadecimal unsigned 32-bit words',
                       'extra cycle field': 'has more than seven fields',
                       'simulation time exceeds its representation': 'exceeds the unsigned 64-bit fs time representation'}
_configured_sessions = int(os.environ.get('PROBE_MAX_SESSIONS', '1'))
if _configured_sessions < 1:
    raise ValueError('positive PROBE_MAX_SESSIONS required')
MAX_SESSIONS = 1  # Environment values cannot enlarge the shared public chip pool.
RUN_LOCK = threading.Lock()
RUNS = {}  # run token -> replay process (None until it starts)


class RunLimit(Exception):
    pass


class ClientGone(Exception):
    pass


def socket_line(client):
    """One request line, and any bytes the client already sent after it (a batch run's stimulus)."""
    client.settimeout(None)
    data = bytearray()
    while b'\n' not in data:
        chunk = client.recv(65536)
        if not chunk:
            raise ValueError('incomplete request')
        data.extend(chunk)
        if data.find(b'\n', 0, MAX_REQUEST_BYTES + 1) < 0 and len(data) > MAX_REQUEST_BYTES:
            raise ValueError('request exceeds transport size')
    end = data.index(b'\n') + 1
    if end > MAX_REQUEST_BYTES:
        raise ValueError('request exceeds transport size')
    return bytes(data[:end]), bytes(data[end:])


class SampleSpool:
    """Keep a large events reply off the reference's RAM."""
    def __init__(self):
        self.file = tempfile.TemporaryFile(dir=os.environ.get('TMPDIR', '/scratch'))
        self.file.write(b'[')
        self.count = 0

    def append(self, sample):
        if self.count:
            self.file.write(b',')
        self.file.write(json.dumps(sample).encode())
        self.count += 1

    def finish(self):
        self.file.write(b']')
        self.file.seek(0)

    def close(self):
        self.file.close()


def socket_reply(client, response):
    client.settimeout(None)
    spools = [v for v in response.values() if isinstance(v, SampleSpool)]
    try:
        client.sendall(b'{')
        for index, (key, value) in enumerate(response.items()):
            client.sendall(((',' if index else '') + json.dumps(key) + ':').encode())
            if isinstance(value, SampleSpool):
                while block := value.file.read(65536):
                    client.sendall(block)
            else:
                for part in json.JSONEncoder().iterencode(value):
                    client.sendall(part.encode())
        client.sendall(b'}\n')
    finally:
        for spool in spools:
            spool.close()


def default_diagnostics():
    return os.environ.get('REFERENCE_DIAGNOSTICS', str(Path(os.environ.get('TMPDIR', '/scratch')) / 'reference-diagnostics'))

from gate_sim import EventSimulation, schema, enable_subreaper, stop_owned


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
    spool = SampleSpool() if request['op'] == 'events' else None
    try:
        for event in batch:
            if event['op'] == 'drive':
                sample = simulation.drive(event['pins'])
            elif event['op'] == 'advance':
                sample = simulation.advance_fs(event['fs'])
            else:
                sample = simulation.read()
            if spool is not None:
                spool.append(sample)
        if spool is not None:
            spool.finish()
            return dict(samples=spool, outputs=simulation.snapshot['outputs'], time_fs=simulation.time_fs)
        return sample
    except BaseException:
        if spool is not None:
            spool.close()
        raise


def qualified_model(directory):
    directory = Path(directory).resolve()
    profile = json.loads((directory/'reference.json').read_text())
    if profile.get('format') != 'fixed-cell-netlist-reference-v1' or profile.get('logic_state_model') != 'fixed-cell-four-state-v1':
        raise ValueError('unsupported reference profile')
    required = {'interface.json', 'gate_sim.py', 'gate_transport.py', 'binary_reference_service.py', profile.get('model'),
                profile.get('replay_model')}
    if None in required or not required <= profile.get('files', {}).keys():
        raise ValueError('reference profile does not bind all required runtime files')
    for relative, digest in profile['files'].items():
        path = directory/relative
        if (path.is_symlink() or not path.resolve().is_relative_to(directory)
                or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError('qualified reference artifact changed')
    for relative, digest in profile.get('dependencies', {}).items():
        path = directory.parent/relative
        if (path.is_symlink() or not path.resolve().is_relative_to(directory.parent)
                or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError('qualified reference dependency changed')
    interface = schema(json.loads((directory/'interface.json').read_text()))
    model = directory/profile['model']
    replay = directory/profile['replay_model']
    for executable in (model, replay):
        if not executable.is_file() or not executable.resolve().is_relative_to(directory):
            raise ValueError('qualified reference executable missing')
    return model, interface, (replay, profile['files'][profile['replay_model']])


def kill_group(process):
    """Reap the whole owned process group, including an exited leader's children."""
    errors = stop_owned(process)
    return '; '.join(errors) if errors else None


class ProbeBusy(ValueError):
    pass


class SingleInstance:
    """One reservation shared by session construction, live sessions and batch runs."""
    BUSY = ('chip instance busy; use {listing} and close the selected session, '
            'or wait for the active batch run to finish/disconnect before retrying')

    def __init__(self, listing):
        self.lock = threading.Lock()
        self.owner = None
        self.listing = listing

    def claim(self, kind, token):
        with self.lock:
            if self.owner is not None:
                raise ProbeBusy(self.BUSY.format(listing=self.listing))
            self.owner = (kind, token)

    def release(self, kind, token):
        with self.lock:
            if self.owner == (kind, token):
                self.owner = None

    def describe(self):
        with self.lock:
            owner = self.owner
        return dict(max_instances=1, active_instances=int(owner is not None),
                    active_kind=None if owner is None else owner[0],
                    capacity_scope='sessions-and-batch-runs',
                    release_policy='after-model-cleanup')


class SessionLifecycle:
    """Short registry locks keep metadata and explicit close independent of model I/O."""
    def init_sessions(self, listing):
        self.instance = SingleInstance(listing)
        self.sessions = {}
        self.sessions_lock = threading.Lock()
        self.session_workers = set()
        self.session_cleanup_errors = []
        self.shutting_down = False

    def session_snapshot(self):
        with self.sessions_lock:
            return {token: dict(state=entry['state'], time_fs=getattr(entry['model'], 'time_fs', 0),
                                opened=entry['opened'], touched=entry['touched'])
                    for token, entry in self.sessions.items()}

    def open_session(self, factory, *args, **kwargs):
        token = secrets.token_hex(16)
        entry = dict(model=None, lock=threading.Lock(), state='opening', cancel=threading.Event(),
                     opened=time.monotonic(), touched=time.monotonic(), worker=None)
        entry['lock'].acquire()
        try:
            with self.sessions_lock:
                if self.shutting_down:
                    raise RuntimeError('reference service is closing')
                self.instance.claim('session', token)
                self.sessions[token] = entry
            try:
                # Retain partial construction so startup failure has the same cleanup path.
                model = factory.__new__(factory)
                entry['model'] = model
                model.cancel_requested = entry['cancel']
                factory.__init__(model, *args, **kwargs)
                with self.sessions_lock:
                    if entry['state'] == 'closing':
                        raise ValueError('session was closed while opening; retry after cleanup')
                    entry['state'] = 'ready'
                return dict(ok=True, session=token, time_fs=model.time_fs)
            except BaseException:
                self.close_session(token)
                raise
        finally:
            entry['lock'].release()

    def close_session(self, token):
        with self.sessions_lock:
            entry = self.sessions.get(token)
            if entry is None:
                raise ValueError('unknown session')
            if entry['worker'] is not None:
                # A previous signal may have failed while the worker waits
                # for the operation lock. Retry cancellation, not cleanup.
                was_running = entry['state'] == 'closing' and entry['lock'].locked()
            else:
                was_running = entry['state'] in ('opening', 'running')
                entry['cancel'].set()
                entry['state'] = 'closing'
                worker = threading.Thread(target=self.finish_session, args=(token, entry), daemon=True,
                                          name='session-close-' + token)
                entry['worker'] = worker
                self.session_workers.add(worker)
                try:
                    worker.start()
                except BaseException:
                    entry['worker'] = None
                    entry['state'] = 'cleanup_failed'
                    self.session_workers.discard(worker)
                    raise
        if was_running:
            # Only an explicit close/failure cancels its own operation. Capacity never evicts.
            self.interrupt_session(entry['model'])
        return dict(ok=True, closing=True)

    def finish_session(self, token, entry):
        error = None
        try:
            with entry['lock']:
                with self.sessions_lock:
                    entry['state'] = 'cleaning'
                if entry['model'] is not None:
                    entry['model'].close()
        except BaseException as failure:
            error = repr(failure)
        finally:
            with self.sessions_lock:
                self.session_workers.discard(threading.current_thread())
                entry['worker'] = None
                if error is None:
                    self.session_cleanup_errors = [x for x in self.session_cleanup_errors if not x.startswith(token + ': ')]
                    self.sessions.pop(token, None)
                    self.instance.release('session', token)
                else:
                    # Unknown cleanup state must not admit a second hardware instance.
                    entry['state'] = 'cleanup_failed'
                    self.session_cleanup_errors.append(token + ': ' + error)

    def session_command(self, token, request):
        with self.sessions_lock:
            entry = self.sessions.get(token)
            if entry is None:
                raise ValueError('unknown session')
            if entry['state'] != 'ready' or not entry['lock'].acquire(blocking=False):
                raise ProbeBusy('session is busy or closing; retry, or close this session to cancel it')
            entry['state'] = 'running'
            entry['touched'] = time.monotonic()
        try:
            result = self.operate_session(entry['model'], request)
            self.queries += 1
            return dict(ok=True, **result)
        except BaseException as error:
            if self.fatal_session_error(error):
                self.close_session(token)
            raise
        finally:
            with self.sessions_lock:
                if entry['state'] == 'running':
                    entry['state'] = 'ready'
            entry['lock'].release()

    def reap_failed_sessions(self):
        with self.sessions_lock:
            candidates = [(token, entry['model']) for token, entry in self.sessions.items()
                          if entry['state'] == 'ready']
        for token, model in candidates:
            process = getattr(model, 'process', getattr(model, 'proc', None))
            if process is not None and process.poll() is not None:
                try:
                    self.close_session(token)
                except ValueError:
                    pass

    def shutdown_sessions(self, timeout):
        with self.sessions_lock:
            self.shutting_down = True
            tokens = list(self.sessions)
        for token in tokens:
            try:
                self.close_session(token)
            except ValueError:
                pass
        deadline = time.monotonic() + timeout
        with self.sessions_lock:
            workers = list(self.session_workers)
        for worker in workers:
            worker.join(max(0, deadline-time.monotonic()))
        with self.sessions_lock:
            if self.sessions:
                raise RuntimeError('reference session cleanup incomplete; capacity remains reserved')


class ReferenceService(SessionLifecycle):
    def __init__(self, model, interface, diagnostics=None, replay=None):
        self.model, self.interface = model, interface
        self.replay_model, self.replay_sha256 = replay if replay is not None else (None, None)
        self.diagnostics = diagnostics if diagnostics is not None else default_diagnostics()
        self.init_sessions('sessions')
        self.queries = 0
        self.runs_started = 0
        self.cleanup_errors = []
        self.run_clients = {}
        self.run_workers = {}
        self.run_created = {}
        self.runs_closing = False
        self.batch_pending = {}
        enable_subreaper()

    def pending_batch_sessions(self):
        with RUN_LOCK:
            now = time.monotonic()
            return [dict(session=token, time_fs=0, state='cleanup_failed',
                         operation='run', cleanup_pending=True,
                         opened_seconds_ago=round(now-row['created'], 3))
                    for token, row in self.batch_pending.items()]

    def retry_batch_cleanup(self, token):
        with RUN_LOCK:
            entry = self.batch_pending.get(token)
        if entry is None:
            return False
        if not entry['lock'].acquire(blocking=False):
            raise ValueError('cleanup already in progress')
        try:
            if entry['process'] is not None:
                problem = kill_group(entry['process'])
                if problem:
                    raise RuntimeError('reference cleanup incomplete; token remains available')
            if entry['work'] is not None:
                entry['work'].cleanup()
            with RUN_LOCK:
                self.batch_pending.pop(token, None)
                RUNS.pop(token, None)
                self.run_created.pop(token, None)
            self.instance.release('batch', token)
            return True
        finally:
            entry['lock'].release()

    def active_batch_sessions(self):
        with RUN_LOCK:
            now = time.monotonic()
            return [dict(session=token, time_fs=0, state='running' if process else 'receiving',
                         operation='run', cleanup_pending=False,
                         opened_seconds_ago=round(now-self.run_created[token], 3))
                    for token, process in RUNS.items() if token not in self.batch_pending]

    def close_batch(self, token):
        with RUN_LOCK:
            client = self.run_clients.get(token)
        if client is None:
            return False
        # Wake blocked transfers; the owner retains the slot until full reap.
        try:
            client.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        return True

    def batch_limits(self):
        with RUN_LOCK:
            active = len(RUNS)
        return dict(stimulus_format='native-pin-rows-v1', max_bytes=MAX_RUN_BYTES, max_cycles=MAX_RUN_CYCLES,
                    timeout_sec=RUN_TIMEOUT_SECONDS, io_timeout_sec=RUN_IO_TIMEOUT_SECONDS,
                    message_limit_bytes=RUN_LOG_LIMIT_BYTES,
                    log_memory_buffer_bytes=LOG_MEMORY_BUFFER_BYTES,
                    max_concurrent=MAX_RUNS, active=active, runs_started=self.runs_started)

    def interrupt_session(self, simulation):
        try:
            # Cancellation must also interrupt an unresponsive simulator after
            # normal operation deadlines have been removed.
            if simulation.proc is not None and simulation.proc.poll() is None:
                os.killpg(simulation.proc.pid, signal.SIGKILL)
        except (AttributeError, ProcessLookupError):
            pass

    def operate_session(self, simulation, request):
        result = dispatch_events(simulation, request)
        try:
            simulation.check_alive()
        except BaseException:
            if isinstance(result.get('samples'), SampleSpool):
                result['samples'].close()
            raise
        return result

    def fatal_session_error(self, error):
        return not isinstance(error, ValueError)

    def dispatch(self, request):
        if not isinstance(request, dict):
            raise ValueError('request must be an object')
        operation = request.get('op')
        fields = {'info': {'op'}, 'open': {'op','initial_pins'},
                  'drive': {'op','session','pins'}, 'advance': {'op','session','fs'},
                  'read': {'op','session'}, 'events': {'op','session','events'},
                  'close': {'op','session'}, 'sessions': {'op'}, 'close_all': {'op'}}
        if not isinstance(operation, str) or operation not in fields or set(request)-fields[operation]:
            raise ValueError('unsupported operation or request field')
        if operation == 'info':
            return dict(ok=True, interface=self.interface, simple_probe_policy='simple-pin-time-v1',
                        native_probe_policy='fixed-cell-native-public-pins-v1',
                        logic_state_model='fixed-cell-four-state-v1', native_time_unit='fs',
                        initial_pins_required=True, automatic_clock_edges=0, automatic_reset=False,
                        query_policy='unrestricted-probe-v1', queries_so_far=self.queries,
                        query_budget=None, max_sessions=1, session_idle_timeout_sec=None,
                        max_request_bytes=MAX_REQUEST_BYTES, request_timeout_sec=None,
                        operation_timeout_sec=None, session_lifetime_sec=None,
                        active_sessions=len(self.session_snapshot()), batch_run=self.batch_limits(),
                        session_recovery='sessions then close selected token; wait until cleanup completes',
                        **self.instance.describe())
        if operation == 'sessions':
            now = time.monotonic()
            return dict(ok=True, sessions=[dict(session=token, time_fs=row['time_fs'], state=row['state'],
                        opened_seconds_ago=round(now-row['opened'], 3),
                        idle_seconds=round(now-row['touched'], 3))
                        for token, row in self.session_snapshot().items()]
                        + self.active_batch_sessions() + self.pending_batch_sessions())
        if operation == 'close_all':
            tokens = list(self.session_snapshot())
            for token in tokens:
                try:
                    self.close_session(token)
                except ValueError:
                    pass
            pending = self.pending_batch_sessions()
            for row in pending:
                self.retry_batch_cleanup(row['session'])
            batches = self.active_batch_sessions()
            for row in batches:
                self.close_batch(row['session'])
            return dict(ok=True, closing=len(tokens) + len(pending) + len(batches))
        if operation == 'open':
            return self.open_session(EventSimulation, self.model, self.interface,
                                     request.get('initial_pins'), diagnostic_directory=self.diagnostics)
        token = request.get('session')
        if not isinstance(token, str):
            raise ValueError('unknown session')
        if operation == 'close':
            if self.retry_batch_cleanup(token):
                return dict(ok=True, closing=False)
            if self.close_batch(token):
                return dict(ok=True, closing=True)
            return self.close_session(token)
        return self.session_command(token, request)

    def start_run(self, client, rest, request):
        """Validate a batch-run request and hand its connection to a run thread."""
        if set(request) - {'op', 'bytes'}:
            raise ValueError('unsupported operation or request field')
        size = request.get('bytes')
        if type(size) is not int or size < 0:
            raise ValueError('bytes must be a nonnegative integer')
        if len(rest) > size:
            raise ValueError('the request carried more stimulus bytes than declared')
        if self.replay_model is None:
            raise ValueError('batch runs are not available')
        with RUN_LOCK:
            if self.runs_closing:
                raise RuntimeError('reference batch service is closing')
            token = secrets.token_hex(8)
            self.instance.claim('batch', token)
            RUNS[token] = None
            self.run_created[token] = time.monotonic()
            thread = threading.Thread(target=self.run_batch, args=(client, rest, size, token), daemon=True,
                                      name='run-' + token)
            self.run_clients[token] = client
            self.run_workers[token] = thread
            try:
                thread.start()
            except BaseException:
                RUNS.pop(token, None)
                self.run_created.pop(token, None)
                self.run_clients.pop(token, None)
                self.run_workers.pop(token, None)
                self.instance.release('batch', token)
                raise
        self.runs_started += 1

    def run_batch(self, client, rest, size, token):
        """One batch run: receive the stimulus, replay it on a fresh model, stream the sample lines, end with a status."""
        started = time.monotonic()
        process = work = log = None
        read_fd = None
        samples = 0
        final = failure = None

        def send(data):
            try:
                client.sendall(data)
            except OSError as error:
                raise ClientGone(repr(error)) from error
        try:
            client.settimeout(RUN_IO_TIMEOUT_SECONDS)
            work = tempfile.TemporaryDirectory(prefix='batch-run-', dir=os.environ.get('TMPDIR', '/scratch'))
            stimulus = Path(work.name) / 'input.cycles'
            with stimulus.open('wb') as sink:
                sink.write(rest)
                received = len(rest)
                while received < size:
                    try:
                        block = client.recv(min(1 << 20, size - received))
                    except OSError as error:
                        raise ClientGone(repr(error)) from error
                    if not block:
                        raise ClientGone('stimulus ended after %d of %d bytes' % (received, size))
                    sink.write(block)
                    received += len(block)
            if hashlib.sha256(self.replay_model.read_bytes()).hexdigest() != self.replay_sha256:
                raise RuntimeError('qualified replay model changed')
            log = (Path(work.name) / 'replay.log').open('w+b')
            read_fd, write_fd = os.pipe()
            try:
                process = subprocess.Popen([str(self.replay_model), str(stimulus), '/proc/self/fd/%d' % write_fd],
                                           cwd=work.name, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                           pass_fds=(write_fd,), start_new_session=True,
                                           env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'TMPDIR': work.name})
            finally:
                os.close(write_fd)
            with RUN_LOCK:
                RUNS[token] = process
            pending = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(read_fd, selectors.EVENT_READ)
                selector.register(client, selectors.EVENT_READ)
                while True:
                    ready = selector.select(1.0)
                    if not ready:
                        continue
                    if any(key.fileobj is client for key, _ in ready):
                        if not client.recv(1, socket.MSG_PEEK):
                            raise ClientGone('connection closed after stimulus upload')
                        raise RunLimit('unexpected bytes after the declared stimulus')
                    if not any(key.fileobj == read_fd for key, _ in ready):
                        continue
                    block = os.read(read_fd, 1 << 20)
                    if not block:
                        break
                    pending.extend(block)
                    cut = pending.rfind(b'\n') + 1
                    if cut:
                        chunk = bytes(pending[:cut])
                        del pending[:cut]
                        if not SAMPLE_LINES.fullmatch(chunk):
                            raise RuntimeError('invalid replay output after %d samples' % samples)
                        send(chunk)
                        samples += chunk.count(b'\n')
            # Keep observing disconnection even if the sample pipe closes
            # before the process exits.
            with selectors.DefaultSelector() as selector:
                selector.register(client, selectors.EVENT_READ)
                while process.poll() is None:
                    if selector.select(0.1):
                        if not client.recv(1, socket.MSG_PEEK):
                            raise ClientGone('connection closed before model completion')
                        raise RunLimit('unexpected bytes after the declared stimulus')
            code = process.wait()
            log.flush()
            log.seek(max(0, os.fstat(log.fileno()).st_size - 65536))
            text = log.read(65536).decode(errors='replace').strip()
            last = text.splitlines()[-1] if text else ''
            if pending:
                raise RuntimeError('replay output ended inside a sample line')
            cycles = samples // 2
            if code == 0 and samples % 2 == 0 and last == 'cycles=%d samples=%d' % (cycles, samples):
                final = dict(ok=True, cycles=cycles, samples=samples,
                             elapsed_seconds=round(time.monotonic() - started, 3))
            elif code == 3 and samples % 2 == 0 and last in DRIVER_INPUT_ERRORS:
                final = dict(ok=False, cycles=cycles, samples=samples, driver_error=last,
                             error='stimulus row %d (counting rows that are not blank or # comments, from 0) %s'
                                   % (cycles, DRIVER_INPUT_ERRORS[last]))
            else:
                raise RuntimeError('replay model exit %s: %s' % (code, text[-300:]))
        except RunLimit as error:
            final = dict(ok=False, error=str(error), samples=samples, cycles=samples // 2)
        except ClientGone as error:
            failure = 'client disconnected: ' + str(error)
        except Exception as error:
            failure = repr(error)
            final = dict(ok=False, error='reference run failed', infrastructure_failure=True,
                         samples=samples, cycles=samples // 2)
            print('reference batch run failed: ' + failure, file=sys.stderr)
        finally:
            cleanup = []
            if process is not None:
                problem = kill_group(process)
                if problem:
                    cleanup.append(problem)
            if read_fd is not None:
                os.close(read_fd)
            if log is not None:
                log.close()
            if final is not None and not final.get('ok') or failure or cleanup:
                try:
                    Path(self.diagnostics).mkdir(parents=True, exist_ok=True)
                    (Path(self.diagnostics) / ('run-%s.json' % token)).write_text(json.dumps(dict(
                        bytes=size, samples=samples, status=final, failure=failure, cleanup=cleanup,
                        model_exit=None if process is None else process.returncode,
                        elapsed_seconds=round(time.monotonic() - started, 3))) + '\n')
                except OSError as error:
                    print('run diagnostic save failed: ' + repr(error), file=sys.stderr)
            if work is not None and not cleanup:
                try:
                    work.cleanup()
                except OSError as error:
                    cleanup.append('run scratch cleanup failed: ' + repr(error))
            with RUN_LOCK:
                self.run_clients.pop(token, None)
                self.run_workers.pop(token, None)
                if cleanup:
                    # Preserve process/work handles and the shared slot for explicit recovery.
                    self.batch_pending[token] = dict(process=process, work=work,
                            created=started, lock=threading.Lock())
                else:
                    RUNS.pop(token, None)
                    self.run_created.pop(token, None)
            if not cleanup:
                self.instance.release('batch', token)
            else:
                final = dict(ok=False, error='reference cleanup incomplete; use sessions and close',
                             infrastructure_failure=True, cleanup_pending=token,
                             samples=samples, cycles=samples // 2)
            try:
                if final is not None:
                    client.settimeout(SOCKET_TIMEOUT_SECONDS)
                    client.sendall(json.dumps(final).encode() + b'\n')
            except OSError:
                pass
            finally:
                client.close()

    def close(self):
        with RUN_LOCK:
            self.runs_closing = True
            running = [process for process in RUNS.values() if process is not None]
            clients = list(self.run_clients.values())
            workers = list(self.run_workers.values())
        for client in clients:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        for process in running:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.shutdown_sessions(15)
        for row in self.pending_batch_sessions():
            self.retry_batch_cleanup(row['session'])
        deadline = time.monotonic() + 15
        for worker in workers:
            worker.join(max(0, deadline-time.monotonic()))
        while True:
            with RUN_LOCK:
                if not RUNS:
                    break
            if time.monotonic() >= deadline:
                raise RuntimeError('batch cleanup did not finish')
            time.sleep(0.01)
        if self.cleanup_errors:
            raise RuntimeError('reference cleanup errors: ' + '; '.join(self.cleanup_errors))


def handle_client(service, client):
    """A request has its own transport worker; only model admission shares the slot."""
    handed_off = False
    response = None
    try:
        try:
            data, rest = socket_line(client)
            request = json.loads(data)
            if isinstance(request, dict) and request.get('op') == 'run':
                service.start_run(client, rest, request)
                handed_off = True
                return
            if rest:
                raise ValueError('unexpected bytes after the request line')
            response = service.dispatch(request)
        except (ValueError, TypeError, KeyError, TimeoutError) as error:
            response = dict(ok=False, error=str(error)[:300])
        except Exception as error:
            print('reference operation failed: ' + repr(error), file=sys.stderr)
            response = dict(ok=False, error='reference simulation failed')
        try:
            socket_reply(client, response)
        except OSError:
            if response and response.get('ok') and request.get('op') == 'open':
                # A token that could not be delivered must not strand a live instance.
                try:
                    service.close_session(response['session'])
                except ValueError:
                    pass
    finally:
        if not handed_off:
            client.close()


def serve(service, path, stop_event=None):
    """Serve real Unix sockets; stop_event is also used by lifecycle-only tests."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    workers = {}
    lock = threading.Lock()

    def worker(client):
        try:
            handle_client(service, client)
        finally:
            with lock:
                workers.pop(threading.current_thread(), None)

    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(path))
            os.chmod(path, 0o666)
            server.listen(128)
            server.settimeout(0.1)
            while stop_event is None or not stop_event.is_set():
                service.reap_failed_sessions()
                try:
                    client, _ = server.accept()
                except socket.timeout:
                    continue
                thread = threading.Thread(target=worker, args=(client,), daemon=True)
                with lock:
                    workers[thread] = client
                try:
                    thread.start()
                except BaseException:
                    with lock:
                        workers.pop(thread, None)
                    client.close()
                    raise
    finally:
        with lock:
            remaining = list(workers.items())
        for _, client in remaining:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        try:
            service.close()
        finally:
            for thread, _ in remaining:
                thread.join(1)
            path.unlink(missing_ok=True)


def main():
    root = Path(__file__).resolve().parent
    model, interface, replay = qualified_model(root)
    service = ReferenceService(model, interface, replay=replay)
    path = Path(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))

    def shutdown(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    serve(service, path)


if __name__ == '__main__':
    main()
