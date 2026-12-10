"""Reference-only persistent daemon; control requests are bounded, experiments are not."""
from netlist_backend import EventSimulation, dispatch_native, INTERFACE, PROFILE, QUALIFIER, validate_installation
from single_instance import GATE, SessionAdmission, InstanceBusy, require_one, watch_disconnect
from native_pin_protocol import validate_native
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import tempfile
import threading
import time
import replay

MAX_SESSIONS = require_one('PROBE_MAX_SESSIONS')
REQUEST_LIMIT = 16 * 1024 * 1024
SOCKET = Path(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))


def binary_pins(pins, complete):
    if not isinstance(pins, dict):
        raise ValueError('pins must be an object')
    for pin, value in pins.items():
        width = INTERFACE['inputs'].get(pin)
        if width is None:
            raise ValueError('only public input pins may be driven')
        if type(value) is int and 0 <= value < 1 << width:
            continue
        if isinstance(value, str) and len(value) == width and not set(value) - set('01xz'):
            continue
        raise ValueError('input must be a width-fitting integer or full-width 01xz string')
    if complete and set(pins) != set(INTERFACE['inputs']):
        raise ValueError('open requires an explicit initial value for every public input')
    return pins


def read_request(client):
    """One JSON line (at most 16 MiB, including newline), then any streamed batch bytes."""
    data = bytearray()
    while True:
        end = data.find(b'\n')
        if end >= 0:
            if end + 1 > REQUEST_LIMIT:
                raise ValueError('control request exceeds 16777216 bytes')
            return bytes(data[:end]), bytes(data[end + 1:])
        if len(data) >= REQUEST_LIMIT:
            raise ValueError('control request exceeds 16777216 bytes')
        chunk = client.recv(min(65536, REQUEST_LIMIT - len(data)))
        if not chunk:
            raise ValueError('incomplete request')
        data.extend(chunk)


class EventResponse:
    """Preserve the events JSON response while spooling its samples to disk."""
    def __init__(self):
        self.stream = tempfile.TemporaryFile()
        self.stream.write(b'{"ok":true,"samples":[')
        self.count = 0

    def sample(self, value):
        if self.count:
            self.stream.write(b',')
        self.stream.write(json.dumps(value).encode())
        self.count += 1

    def finish(self, result):
        self.stream.write(b'],' + json.dumps(result).encode()[1:] + b'\n')
        self.stream.seek(0)
        return self

    def send(self, client):
        while block := self.stream.read(65536):
            client.sendall(block)

    def close(self):
        self.stream.close()


def cancel_operation(cancelled, sim, close, force=False):
    """Cancel this request's event; never take a following request's model."""
    cancelled.set()
    if not force or sim is None or not sim.operation_lock.acquire(blocking=False):
        return
    try:
        if sim.transport.cancel_event is cancelled:
            close()
    finally:
        sim.operation_lock.release()


def main():
    validate_installation()
    sessions, opening = {}, {}
    state_lock = threading.RLock()
    queried = 0
    clients = set()
    clients_lock = threading.Lock()

    def close_session(token):
        with state_lock:
            item = sessions.pop(token, None)
        if item is not None:
            item[0].close()

    def active(token):
        with state_lock:
            return token in sessions

    def model(token):
        with state_lock:
            return sessions[token][0] if token in sessions else None

    admission = SessionAdmission(active, model)

    def dispatch(request, cancelled):
        # Cancellation of construction must reach its pipe before taking the
        # lifecycle lock that protects its final registration and cleanup.
        closing_open = False
        if (isinstance(request, dict) and
                ((request.get('op') == 'close' and set(request) == {'op', 'session'} and isinstance(request.get('session'), str)) or
                 (request.get('op') == 'close_all' and set(request) == {'op'}))):
            with state_lock:
                targets = list(opening.values()) if request['op'] == 'close_all' else [opening.get(request.get('session'))]
                closing_open = request['op'] == 'close' and targets[0] is not None
            for event in targets:
                if event is not None:
                    event.set()
        try:
            return admission.dispatch(request, lambda req: dispatch_inner(req, cancelled))
        except ValueError:
            if closing_open:
                return dict(ok=True, cancelled=True)
            raise

    def dispatch_inner(request, cancelled):
        nonlocal queried
        if not isinstance(request, dict):
            raise ValueError('request must be an object')
        op = request.get('op')
        fields = {'info': {'op'}, 'open': {'op', 'initial_pins'}, 'drive': {'op', 'session', 'pins'},
                  'advance': {'op', 'session', 'fs'}, 'read': {'op', 'session'}, 'close': {'op', 'session'},
                  'events': {'op', 'session', 'events'}, 'sessions': {'op'}, 'close_all': {'op'}}
        if not isinstance(op, str) or op not in fields:
            raise ValueError('operation must be info, open, drive, advance, read, close, events, sessions, close_all or run')
        if set(request) - fields[op]:
            raise ValueError('unexpected request field')
        if op == 'info':
            with state_lock:
                active_count, queries = len(sessions) + len(opening), queried
            return dict(ok=True, interface=INTERFACE, simple_probe_policy='simple-pin-time-v1',
                        native_probe_policy='native-public-pins-v1', native_time_unit='fs',
                        start_policy='explicit-fourstate-input-start-v1', logic_state_model='four-state-native-pins-v1',
                        initial_pins_required=True, automatic_input_cycles=0, query_policy='unrestricted-probe-v1',
                        queries_so_far=queries, max_sessions=MAX_SESSIONS, active_sessions=active_count,
                        run_cleanup_pending=sum(bool(row.get('cleanup_pending')) for row in replay.pending_sessions()),
                        session_idle_timeout_sec=None, session_lifetime_sec=None, operation_timeout_sec=None,
                        request_receive_timeout_sec=None, connection_idle_timeout_sec=None, query_budget=None,
                        request_limit_bytes=REQUEST_LIMIT, log_buffer_limit_bytes=REQUEST_LIMIT,
                        log_total_limit_bytes=None, batch_run=replay.status(),
                        submission_interface=PROFILE['black_box']['submission_interface'],
                        srams=PROFILE['black_box']['srams'],
                        batch_output_fields=PROFILE['batch_output_fields'],
                        output_masks=QUALIFIER.rules)
        if op == 'sessions':
            now = time.monotonic()
            with state_lock:
                rows = [dict(session=token, idle_seconds=round(now-used, 1), time_fs=sim.time_fs)
                        for token, (sim, used) in sessions.items()]
                rows += [dict(session=token, status='opening', time_fs=0) for token in opening]
            return dict(ok=True, max_sessions=MAX_SESSIONS, sessions=rows + replay.pending_sessions())
        if op == 'close_all':
            with state_lock:
                closed = list(sessions)
            for token in closed:
                close_session(token)
            return dict(ok=True, closed=len(closed) + replay.close_all_pending())
        if op == 'open':
            pins = binary_pins(request.get('initial_pins'), True)
            token = secrets.token_hex(16)
            with state_lock:
                opening[token] = cancelled
            try:
                sim = EventSimulation(initial_pins=pins, cancel_event=cancelled)
                with state_lock:
                    if cancelled.is_set():
                        sim.close()
                        raise RuntimeError('reference opening cancelled')
                    sessions[token] = (sim, time.monotonic())
                    cancelled.session_token = token
                return dict(ok=True, session=token, time_fs=sim.time_fs)
            finally:
                with state_lock:
                    opening.pop(token, None)
        token = request.get('session')
        if not isinstance(token, str):
            raise ValueError('unknown session')
        if op == 'close' and replay.close_pending(token):
            return dict(ok=True)
        with state_lock:
            item = sessions.get(token)
        if item is None:
            # A cancelled opening may already have completed its cleanup.
            if op == 'close' and cancelled.is_set():
                return dict(ok=True)
            raise ValueError('unknown session')
        sim, _ = item
        if op == 'close':
            close_session(token)
            return dict(ok=True)
        if not sim.operation_lock.acquire(blocking=False):
            raise InstanceBusy('busy: an operation is already running on this session')
        try:
            with state_lock:
                if token not in sessions or sessions[token][0] is not sim:
                    raise ValueError('unknown session')
                sessions[token] = (sim, time.monotonic())
            if op == 'drive':
                binary_pins(request.get('pins'), False)
            elif op == 'events' and isinstance(request.get('events'), list):
                for event in request['events']:
                    if isinstance(event, dict) and event.get('op') == 'drive':
                        binary_pins(event.get('pins'), False)
            validate_native(sim, request)
            sim.transport.cancel_event = cancelled
            cancelled.session_token = token
            if op == 'events':
                response = EventResponse()
                try:
                    result = dispatch_native(sim, request, sample_sink=response.sample)
                    response.finish(result)
                except BaseException:
                    response.close()
                    raise
            else:
                response = dict(ok=True, **dispatch_native(sim, request))
            with state_lock:
                queried += 1
            return response
        finally:
            sim.operation_lock.release()

    def handle(client):
        handed_off, request, response = False, None, None
        cancelled = threading.Event()

        def cancel(force=False):
            token = getattr(cancelled, 'session_token', None)
            with state_lock:
                sim = sessions[token][0] if token in sessions else None
            try:
                cancel_operation(cancelled, sim,
                    lambda: dispatch({'op': 'close', 'session': token}, threading.Event()), force)
            except Exception:
                pass  # Admission retains any failed cleanup for recovery.

        try:
            line, rest = read_request(client)
            request = json.loads(line)
            if isinstance(request, dict) and request.get('op') == 'run':
                if set(request) - {'op', 'rows'}:
                    raise ValueError('unexpected request field')
                replay.start(client, rest, request.get('rows'))
                handed_off = True
                return
            with watch_disconnect(client, cancel):
                try:
                    response = dispatch(request, cancelled)
                except (ValueError, KeyError, TypeError) as error:
                    response = dict(ok=False, error=str(error)[:300], **({'busy': True} if getattr(error, 'busy', False) else {}))
                except Exception:
                    response = dict(ok=False, error='simulation failed or cancelled')
                if isinstance(response, EventResponse):
                    response.send(client)
                else:
                    client.sendall(json.dumps(response).encode() + b'\n')
        except (ValueError, KeyError, TypeError) as error:
            try:
                client.sendall(json.dumps(dict(ok=False, error=str(error)[:300],
                    **({'busy': True} if getattr(error, 'busy', False) else {}))).encode() + b'\n')
            except OSError:
                pass
        except OSError:
            cancel(force=True)
        finally:
            if isinstance(response, EventResponse):
                response.close()
            with clients_lock:
                clients.discard(client)
            if not handed_off:
                client.close()

    def interrupted(signum, frame):
        raise SystemExit(128 + signum)

    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, interrupted)
    if SOCKET.exists():
        SOCKET.unlink()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(SOCKET))
            os.chmod(SOCKET, 0o666)
            server.listen(64)
            while True:
                client, _ = server.accept()
                with clients_lock:
                    clients.add(client)
                threading.Thread(target=handle, args=(client,), daemon=True).start()
    finally:
        with clients_lock:
            current = list(clients)
        for client in current:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        with state_lock:
            for event in opening.values():
                event.set()
            tokens = list(sessions)
        replay.stop_all()
        for token in tokens:
            try:
                close_session(token)
                admission.release(token)
            except Exception:
                pass


if __name__ == '__main__':
    main()
