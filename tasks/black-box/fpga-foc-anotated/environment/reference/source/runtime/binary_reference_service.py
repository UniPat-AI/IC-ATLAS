"""Private pin service with persistent state and explicitly cancellable operations."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import signal
import socket
import sys
import threading

from batch_replay import (BatchRunner, ClientGone, ModelBusyError, ModelCapacity,
                          client_hung_up, public_text)
from pin_codec import RunError
from pin_process import CleanupError, EventSimulation, RequestError, schema
from pin_transport import MAX_REQUEST_BYTES

REQUEST_TIMEOUT_SEC = None


def validated_events(simulation, request):
    batch = request.get('events') if request['op'] in ('events', 'events_stream') else [request]
    if not isinstance(batch, list):
        raise RequestError('events must be a list')
    total = simulation.time_fs
    allowed = {'drive': {'op', 'pins'}, 'advance': {'op', 'fs'}, 'read': {'op'}}
    for event in batch:
        if (not isinstance(event, dict) or not isinstance(event.get('op'), str)
                or event['op'] not in allowed):
            raise RequestError('event must be drive, advance or read')
        extra = set(event) - allowed[event['op']]
        if request['op'] not in ('events', 'events_stream'):
            extra.discard('session')
        if extra:
            raise RequestError('unexpected event field')
        if event['op'] == 'drive':
            simulation.validate_pins(event.get('pins'))
        elif event['op'] == 'advance':
            delay = event.get('fs')
            if type(delay) is not int or delay < 0:
                raise RequestError('delay must be a nonnegative integer fs')
            total += delay
            if total > simulation.MAX_TIME_FS:
                raise RequestError('simulation time exceeds its representation')
    return batch


def file_sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def qualified_model(directory):
    directory = Path(directory).resolve()
    profile = json.loads((directory / 'reference.json').read_text())
    if profile.get('format') != 'official-netlist-reference-v2' or profile.get('logic_state_model') != 'four-state-native-functional-v1':
        raise ValueError('unsupported reference profile')
    required = {'interface.json', 'pin_process.py', 'pin_codec.py', 'pin_transport.py',
                'binary_reference_service.py', 'batch_replay.py', profile.get('compiled_model', 'session.vvp'), profile.get('model'), profile.get('replay_model')}
    if not required <= profile.get('files', {}).keys():
        raise ValueError('reference profile does not bind all required runtime files')
    for relative, digest in profile['files'].items():
        path = directory / relative
        if (path.is_symlink() or not path.resolve().is_relative_to(directory) or not path.is_file()
                or file_sha256(path) != digest):
            raise ValueError('qualified reference artifact changed')
    for artifact in profile.get('native_runtime_files', []):
        path = Path(artifact['path'])
        if not path.is_absolute() or not path.is_file() or path.is_symlink() or file_sha256(path) != artifact['sha256']:
            raise ValueError('qualified four-state runtime changed')
    if not any(item.get('path') == profile.get('vvp_path') for item in profile.get('native_runtime_files', [])):
        raise ValueError('four-state executable binding missing')
    interface = schema(json.loads((directory / 'interface.json').read_text()))
    return directory / profile['model'], interface, directory / profile['replay_model'], profile['files'][profile['replay_model']]


class ReferenceService:
    def __init__(self, model, interface, diagnostics=None, batch=None):
        self.model, self.interface, self.batch, self.diagnostics = model, interface, batch, diagnostics
        self.capacity = batch.capacity if batch is not None else ModelCapacity()
        self.sessions, self.session_locks, self.ready_sessions = {}, {}, set()
        self.operation_owners, self.aborting_sessions = {}, set()
        self.lock, self.closing = threading.RLock(), False
        self.closed_models_reaped, self.queries, self.cleanup_failures = 0, 0, []

    def _finish_session(self, token, simulation, primary=None):
        with self.lock:
            if self.sessions.get(token) is simulation:
                self.ready_sessions.discard(token)
                self.aborting_sessions.add(token)
        simulation.close(primary=primary)
        if simulation.proc is not None and (simulation.proc.poll() is None or
                getattr(simulation, 'reaped_raw_exit_code', None) is None):
            raise RuntimeError('closed session model was not reaped')
        with self.lock:
            if self.sessions.get(token) is simulation:
                self.sessions.pop(token)
                self.session_locks.pop(token, None)
                self.ready_sessions.discard(token)
                self.operation_owners.pop(token, None)
                self.aborting_sessions.discard(token)
                self.closed_models_reaped += 1
            self.capacity.release('session', token)

    def abort(self, token, owner=None):
        with self.lock:
            if owner is not None and self.operation_owners.get(token) is not owner:
                return
            simulation = self.sessions.get(token)
            if simulation is not None:
                # Claim cleanup before dropping the service lock. A following
                # operation cannot begin while this owner reaps the model.
                self.ready_sessions.discard(token)
                self.aborting_sessions.add(token)
        if simulation is not None:
            self._finish_session(token, simulation)

    def dispatch(self, request, emit=None, on_started=None, cancelled=None, owner=None):
        owner = object() if owner is None else owner
        if not isinstance(request, dict):
            raise RequestError('request must be an object')
        operation = request.get('op')
        fields = {'info': {'op'}, 'sessions': {'op'}, 'runs': {'op'},
                  'open': {'op', 'initial_pins'}, 'drive': {'op', 'session', 'pins'},
                  'advance': {'op', 'session', 'fs'}, 'read': {'op', 'session'},
                  'events': {'op', 'session', 'events'}, 'events_stream': {'op', 'session', 'events'},
                  'close': {'op', 'session'}, 'cancel': {'op', 'token'}}
        if not isinstance(operation, str) or operation not in fields or set(request) - fields[operation]:
            raise RequestError('unsupported operation or request field')
        if operation == 'info':
            with self.lock:
                return dict(ok=True, interface=self.interface, simple_probe_policy='simple-pin-time-v1',
                            native_probe_policy='native-public-pins-v2', logic_state_model='four-state-native-functional-v1',
                            native_time_unit='fs', output_logic_values=['0','1','x','z'], initial_pins_required=True, automatic_clock_edges=0,
                            automatic_reset=False, query_policy='unrestricted-probe-v1', queries_so_far=self.queries,
                            query_budget=None, max_sessions=1, session_idle_timeout_sec=None,
                            session_lifetime_sec=None, request_timeout_sec=None, operation_timeout_sec=None,
                            receive_timeout_sec=None, max_event_count=None, max_reply_samples=None,
                            max_request_bytes=MAX_REQUEST_BYTES, max_model_instances=1,
                            model_capacity_shared_by=['sessions', 'run'], active_sessions=len(self.sessions),
                            closed_models_reaped=self.closed_models_reaped,
                            batch_run=self.batch.info() if self.batch is not None else None)
        if operation == 'sessions':
            with self.lock:
                tokens = sorted(self.sessions)
            return dict(ok=True, sessions=tokens, count=len(tokens))
        if operation == 'runs':
            runs = self.batch.list_runs() if self.batch is not None else []
            return dict(ok=True, runs=runs, count=len(runs))
        if operation == 'cancel':
            token = request.get('token')
            if not isinstance(token, str):
                raise RequestError('cancel requires a token')
            with self.lock:
                simulation = self.sessions.get(token)
            if simulation is not None:
                self._finish_session(token, simulation)
                return dict(ok=True, cancelled=token)
            if self.batch is not None:
                try:
                    return self.batch.cancel(token)
                except RunError as error:
                    raise RequestError(str(error)) from error
            raise RequestError('unknown token')
        if operation == 'open':
            token = secrets.token_hex(16)
            with self.lock:
                if self.closing:
                    raise RuntimeError('reference is shutting down')
                self.capacity.reserve('session', token)
            def register(simulation):
                with self.lock:
                    self.sessions[token], self.session_locks[token] = simulation, threading.Lock()
                    self.operation_owners[token] = owner
                    if self.closing:
                        raise RuntimeError('reference is shutting down')
                if on_started is not None:
                    on_started(token)
                if cancelled is not None and cancelled.is_set():
                    raise ClientGone('client disconnected during open')
            try:
                simulation = EventSimulation(self.model, self.interface, request.get('initial_pins'),
                    diagnostic_directory=self.diagnostics, on_started=register)
                with self.lock:
                    if (self.sessions.get(token) is not simulation or
                            token in self.aborting_sessions):
                        raise ClientGone('session cancelled during open')
                    self.ready_sessions.add(token)
            except BaseException as primary:
                with self.lock:
                    started = self.sessions.get(token)
                if started is not None:
                    try:
                        self._finish_session(token, started, primary=primary)
                    except BaseException:
                        with self.lock:
                            self.ready_sessions.add(token)
                        raise
                else:
                    self.capacity.release('session', token)
                raise
            return dict(ok=True, session=token, time_fs=simulation.time_fs)
        token = request.get('session')
        with self.lock:
            if not isinstance(token, str) or token not in self.sessions or self.closing:
                raise RequestError('unknown session')
            simulation, session_lock = self.sessions[token], self.session_locks[token]
        if operation == 'close':
            self._finish_session(token, simulation)
            return dict(ok=True)
        if token not in self.ready_sessions or token in self.aborting_sessions:
            raise ModelBusyError('session is opening; use close or cancel to stop it')
        if not session_lock.acquire(blocking=False):
            raise ModelBusyError('session operation busy; use close or cancel to stop it')
        try:
            with self.lock:
                if self.sessions.get(token) is not simulation:
                    raise RequestError('unknown session')
                if token not in self.ready_sessions or token in self.aborting_sessions:
                    raise ModelBusyError('session is closing; use close or cancel to retry cleanup')
            events = validated_events(simulation, request)
            with self.lock:
                if self.sessions.get(token) is not simulation:
                    raise RequestError('unknown session')
                if token not in self.ready_sessions or token in self.aborting_sessions:
                    raise ModelBusyError('session is closing; use close or cancel to retry cleanup')
                if cancelled is not None and cancelled.is_set():
                    raise ClientGone('client disconnected before operation')
                # The most recent accepted operation owns any delayed reply or
                # disconnect cleanup. Invalid/busy requests never take ownership.
                self.operation_owners[token] = owner
            try:
                sample = simulation.snapshot
                for event in events:
                    if cancelled is not None and cancelled.is_set():
                        raise ClientGone('client disconnected during operation')
                    if event['op'] == 'drive':
                        sample = simulation.drive(event['pins'])
                    elif event['op'] == 'advance':
                        sample = simulation.advance_fs(event['fs'])
                    else:
                        sample = simulation.read()
                    if emit is not None:
                        emit(sample)
            except BaseException as primary:
                self._finish_session(token, simulation, primary=primary)
                raise
            with self.lock:
                self.queries += 1
            if operation in ('events', 'events_stream'):
                return dict(ok=True, outputs=simulation.snapshot['outputs'], time_fs=simulation.time_fs)
            return dict(ok=True, **sample)
        finally:
            session_lock.release()

    def close(self, primary=None):
        with self.lock:
            self.closing = True
            sessions = list(self.sessions.items())
        if self.batch is not None:
            self.batch.close()
        failures = []
        for token, simulation in sessions:
            try:
                self._finish_session(token, simulation)
            except Exception as error:
                failures.append(dict(session=token, error=str(error)))
        self.cleanup_failures.extend(failures)
        if failures and primary is None:
            raise CleanupError(failures)


class EventWriter:
    def __init__(self, client, streaming):
        self.client, self.streaming, self.begun, self.first = client, streaming, False, True

    def emit(self, sample):
        if self.streaming:
            BatchRunner.send(self.client, json.dumps(dict(sample=sample)).encode() + b'\n')
        else:
            if not self.begun:
                BatchRunner.send(self.client, b'{"samples":[')
                self.begun = True
            BatchRunner.send(self.client, (b'' if self.first else b',') + json.dumps(sample).encode())
            self.first = False

    def finish(self, response):
        if self.streaming:
            BatchRunner.send(self.client, json.dumps(dict(done=response)).encode() + b'\n')
        elif self.begun:
            BatchRunner.send(self.client, b'],' + json.dumps(response).encode()[1:] + b'\n')
        else:
            response = dict(response)
            if response.get('ok'):
                response['samples'] = []
            BatchRunner.send(self.client, json.dumps(response).encode() + b'\n')


def handle_client(client, service):
    stop, disconnected, holder = threading.Event(), threading.Event(), {}
    operation_owner = object()
    monitor = None
    writer = None
    def watch():
        while not stop.wait(0.05):
            try:
                if not client_hung_up(client):
                    continue
                disconnected.set()
                token = holder.get('session')
                if token is not None:
                    service.abort(token, owner=operation_owner)
                return
            except (OSError, ValueError):
                disconnected.set()
                return
            except Exception as error:
                print(json.dumps(dict(cleanup_error=type(error).__name__)), file=sys.stderr)
                return
    with client:
        reader = client.makefile('rb', buffering=65536)
        try:
            client.settimeout(None)
            raw = reader.readline(MAX_REQUEST_BYTES + 1)
            if len(raw) > MAX_REQUEST_BYTES:
                raise RequestError('request exceeds 16777216 bytes')
            if not raw.endswith(b'\n'):
                raise RequestError('incomplete request')
            try:
                request = json.loads(raw)
            except (ValueError, UnicodeError) as error:
                raise RequestError('malformed request JSON') from error
            if not isinstance(request, dict):
                raise RequestError('request must be an object')
            operation = request.get('op')
            if operation == 'run' and service.batch is not None:
                service.batch.serve(client, request, reader)
                return
            if operation in ('open', 'drive', 'advance', 'read', 'events', 'events_stream'):
                holder['session'] = request.get('session')
                monitor = threading.Thread(target=watch, daemon=True)
                monitor.start()
            if operation in ('events', 'events_stream'):
                writer = EventWriter(client, operation == 'events_stream')
            response = service.dispatch(request, emit=writer.emit if writer else None,
                                        on_started=lambda token: holder.update(session=token),
                                        cancelled=disconnected, owner=operation_owner)
        except ModelBusyError as error:
            response = dict(ok=False, busy=True, error=public_text(error)[:300])
        except (RequestError, RunError) as error:
            response = dict(ok=False, error=public_text(error)[:300])
        except ClientGone:
            return
        except Exception as error:
            response = dict(ok=False, error='reference simulation failed')
            print(json.dumps(dict(reference_error=type(error).__name__, detail=str(error))), file=sys.stderr)
        finally:
            stop.set()
            if monitor is not None:
                monitor.join(timeout=7)
            reader.close()
        try:
            if writer is not None:
                writer.finish(response)
            else:
                BatchRunner.send(client, json.dumps(response).encode() + b'\n')
        except ClientGone:
            token = holder.get('session')
            if token is not None:
                service.abort(token, owner=operation_owner)


def main():
    root = Path(__file__).resolve().parent
    model, interface, replay, replay_sha256 = qualified_model(root)
    diagnostics = os.environ.get('REFERENCE_DIAGNOSTICS', '/var/lib/reference/diagnostics')
    service = ReferenceService(model, interface, diagnostics,
                               batch=BatchRunner(replay, replay_sha256, diagnostics))
    path = Path(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    clients, threads, lock = set(), set(), threading.Lock()
    def shutdown(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    def worker(client):
        try:
            handle_client(client, service)
        finally:
            with lock:
                clients.discard(client)
                threads.discard(threading.current_thread())
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(path))
            os.chmod(path, 0o666)
            server.listen(16)
            while True:
                client, _ = server.accept()
                thread = threading.Thread(target=worker, args=(client,), daemon=True)
                with lock:
                    clients.add(client)
                    threads.add(thread)
                thread.start()
    finally:
        with lock:
            pending_clients, pending_threads = list(clients), list(threads)
        for client in pending_clients:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        service.close()
        for thread in pending_threads:
            thread.join(timeout=7)
        path.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
