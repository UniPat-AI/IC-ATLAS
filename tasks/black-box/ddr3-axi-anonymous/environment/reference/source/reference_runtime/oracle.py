"""Isolated reference service with persistent public-pin sessions and streamed batches."""
from native_backend_runtime import EventSimulation, dispatch_native
from native_pin_protocol import validate_native, snapshot_native
from single_instance import GATE, InstanceBusy, SessionAdmission, require_one, watch_disconnect
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import sys
import threading
import time

INTERFACE = json.loads(Path(__file__).with_name('interface.json').read_text())
sys.path.append(str(Path(__file__).resolve().parent.parent / 'ref_replay'))
import replay_service
DIRECTORY = Path('/opt/oracle')
SOCKET = Path('/run/oracle/oracle.sock')
MAX_REQUEST_BYTES = 16 * 1024 * 1024
MAX_SESSIONS = require_one('PROBE_MAX_SESSIONS')


class PinSession:
    def __init__(self, model):
        self.model = model
        self.opened = self.last = time.monotonic()
        self.operation = threading.Lock()
        self.cleanup = threading.Lock()
        self.closing = False
        self.connection = None

    def interrupt(self):
        self.closing = True
        connection = self.connection
        if connection is not None:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        proc = self.model.proc
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass

    def close(self):
        # Killing the owned process first unblocks a pending pipe read/write.
        # These waits apply only to explicit cancellation/cleanup.
        self.interrupt()
        with self.cleanup:
            if not self.operation.acquire(timeout=5):
                raise RuntimeError('session cleanup pending; retry close with the same token')
            try:
                self.model.close()
                proc = self.model.proc
                if proc is not None and proc.poll() is None:
                    raise RuntimeError('session child is not reaped; retry close')
                self.model.closed = True
            finally:
                self.operation.release()


def _receive_request(client):
    data = bytearray()
    while True:
        block = client.recv(min(65536, MAX_REQUEST_BYTES - len(data)))
        if not block:
            raise ValueError('incomplete request')
        newline = block.find(b'\n')
        if newline >= 0:
            if len(data) + newline + 1 > MAX_REQUEST_BYTES:
                raise ValueError('request exceeds 16777216 bytes')
            data.extend(block[:newline])
            return json.loads(data), block[newline + 1:]
        data.extend(block)
        if len(data) >= MAX_REQUEST_BYTES:
            raise ValueError('request exceeds 16777216 bytes')


def main():
    manifest = json.loads((DIRECTORY / 'manifest.json').read_text())
    sources = [DIRECTORY / path for path in manifest['files']]
    sessions = {}
    state_lock = threading.RLock()
    transport = threading.local()
    used = 0
    replay_service.verify_installation()

    def active(token):
        with state_lock:
            return token in sessions

    def model(token):
        with state_lock:
            entry = sessions.get(token)
            return entry.model if entry is not None else None

    admission = SessionAdmission(active, model)

    def dispatch(request, deliver=None):
        invoke = lambda value: dispatch_inner(value, deliver)
        if isinstance(request, dict) and request.get('op') == 'cancel':
            if set(request) != {'op', 'token'} or not isinstance(request.get('token'), str):
                raise ValueError('cancel needs exactly op and token')
            token = request['token']
            if replay_service.has_run(token):
                return replay_service.cancel(token)
            return admission.dispatch({'op': 'close', 'session': token}, invoke)
        return admission.dispatch(request, invoke)

    def dispatch_inner(request, deliver=None):
        nonlocal used
        if not isinstance(request, dict):
            raise ValueError('request must be an object')
        op = request.get('op')
        fields = {'info': {'op'}, 'open': {'op', 'initial_pins'}, 'drive': {'op', 'session', 'pins'},
                  'advance': {'op', 'session', 'fs'}, 'read': {'op', 'session'}, 'close': {'op', 'session'},
                  'events': {'op', 'session', 'events'}, 'sessions': {'op'}, 'close_all': {'op'}}
        if not isinstance(op, str) or op not in fields:
            raise ValueError('operation must be info, open, drive, advance, read, events, close, sessions, close_all, cancel or run')
        if set(request) - fields[op]:
            raise ValueError('unexpected request field')
        if op == 'info':
            with state_lock:
                count, queries = len(sessions), used
            return {'ok': True, 'interface': INTERFACE, 'simple_probe_policy': 'simple-pin-time-v1',
                    'native_probe_policy': 'native-public-pins-v1', 'native_time_unit': 'fs',
                    'start_policy': 'explicit-input-start-v1', 'automatic_input_cycles': 0,
                    'query_policy': 'unrestricted-probe-v1', 'queries_so_far': queries,
                    'max_request_bytes': MAX_REQUEST_BYTES, 'max_sessions': MAX_SESSIONS, 'open_sessions': count,
                    'session_idle_timeout_sec': None, 'session_lifetime_sec': None, 'operation_timeout_sec': None,
                    'request_receive_timeout_sec': None, 'connection_idle_timeout_sec': None,
                    'query_budget': None, 'max_events': None, 'max_log_bytes': None,
                    'diagnostic_buffer_bytes': 65536, 'batch_run': replay_service.info()}
        if op == 'sessions':
            now = time.monotonic()
            with state_lock:
                entries = list(sessions.items())
            return {'ok': True, 'max_sessions': MAX_SESSIONS, 'session_idle_timeout_sec': None,
                    'sessions': [{'session': token, 'opened_seconds_ago': round(now - entry.opened, 1),
                                  'idle_seconds': round(now - entry.last, 1), 'time_fs': entry.model.time_fs,
                                  'busy': entry.operation.locked(), 'cleanup_pending': entry.closing}
                                 for token, entry in entries], 'runs': replay_service.runs()}
        if op == 'close_all':
            with state_lock:
                tokens = list(sessions)
            failures = 0
            for token in tokens:
                try:
                    dispatch_inner({'op': 'close', 'session': token})
                except Exception:
                    failures += 1
            return {'ok': True, 'closed': len(tokens) - failures, 'close_failures': failures}
        if op == 'open':
            simulation = EventSimulation(sources, initial_pins=request.get('initial_pins'))
            token = secrets.token_hex(16)
            with state_lock:
                sessions[token] = PinSession(simulation)
            return {'ok': True, 'session': token, 'time_fs': simulation.time_fs}
        token = request.get('session')
        with state_lock:
            entry = sessions.get(token) if isinstance(token, str) else None
        if entry is None:
            raise ValueError('unknown session')
        if op == 'close':
            entry.close()
            with state_lock:
                if sessions.get(token) is entry:
                    del sessions[token]
            return {'ok': True}
        if entry.closing or not entry.operation.acquire(blocking=False):
            raise InstanceBusy('busy: this session has an operation or cleanup in progress; use info, sessions, close or cancel')
        try:
            if entry.closing:
                raise InstanceBusy('busy: session cleanup is in progress')
            entry.last = time.monotonic()
            entry.connection = getattr(transport, 'connection', None)
            if op == 'events' and deliver is not None:
                events = validate_native(entry.model, request)
                deliver('start', None)
                for event in events:
                    deliver('sample', snapshot_native(entry.model, event))
                deliver('end', {'time_fs': entry.model.time_fs, 'outputs': entry.model.snapshot['outputs']})
                result = None
            else:
                result = dispatch_native(entry.model, request)
            with state_lock:
                used += 1
            return None if result is None else {'ok': True, **result}
        finally:
            entry.connection = None
            entry.operation.release()

    def serve(client):
        request = None
        handed_off = False
        response = None
        streaming = False
        first_sample = True
        def deliver(kind, value):
            nonlocal streaming, first_sample
            if kind == 'start':
                streaming = True
                client.sendall(b'{"ok":true,"samples":[')
            elif kind == 'sample':
                client.sendall((b'' if first_sample else b',') + json.dumps(value).encode())
                first_sample = False
            else:
                client.sendall(b'],' + json.dumps(value).encode()[1:] + b'\n')
        try:
            client.setblocking(True)
            transport.connection = client
            request, rest = _receive_request(client)
            if isinstance(request, dict) and request.get('op') == 'run':
                replay_service.start(client, request, rest)
                handed_off = True
                return
            if rest:
                raise ValueError('unexpected data after the request line')
            op = request.get('op') if isinstance(request, dict) else None
            if op in ('drive', 'advance', 'read', 'events'):
                token = request.get('session')
                def interrupt():
                    with state_lock:
                        entry = sessions.get(token) if isinstance(token, str) else None
                    if entry is not None:
                        entry.interrupt()
                with watch_disconnect(client, interrupt):
                    response = dispatch(request, deliver)
            else:
                response = dispatch(request)
        except (ValueError, KeyError, TypeError, UnicodeError) as error:
            response = {'ok': False, 'error': str(error)[:300],
                        **({'busy': True} if getattr(error, 'busy', False) else {})}
        except (OSError, EOFError):
            response = {'ok': False, 'error': 'reference connection failed'}
        except Exception:
            import traceback
            traceback.print_exc(file=sys.stderr)
            response = {'ok': False, 'error': 'reference simulation failed', 'infrastructure_failure': True}
        finally:
            if not handed_off:
                try:
                    if response is not None and not streaming:
                        client.sendall(json.dumps(response).encode() + b'\n')
                except OSError:
                    if isinstance(response, dict) and response.get('ok') and isinstance(request, dict) and request.get('op') == 'open':
                        try:
                            dispatch({'op': 'close', 'session': response['session']})
                        except Exception:
                            pass
                client.close()

    def stop(signum, frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, stop)
    if SOCKET.exists():
        SOCKET.unlink()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(SOCKET))
            os.chmod(SOCKET, 0o666)
            server.listen(64)
            while True:
                client, _ = server.accept()
                threading.Thread(target=serve, args=(client,), daemon=True).start()
    finally:
        with state_lock:
            entries = list(sessions.values())
        for entry in entries:
            try:
                entry.close()
            except Exception:
                pass
        replay_service.shutdown()


if __name__ == '__main__':
    main()
