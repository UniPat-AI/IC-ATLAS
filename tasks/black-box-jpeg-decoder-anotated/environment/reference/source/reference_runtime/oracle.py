"""Isolated native service: one shared model, bounded control requests."""
from native_backend_runtime import EventSimulation
from native_pin_protocol import validated_events, iter_snapshots
import json
import os
from pathlib import Path
import secrets
import select
import signal
import socket
import threading
import time
import replay
from instance_quota import INSTANCE_QUOTA, InstanceBusy, close_confirmed

INTERFACE = json.loads(Path(__file__).with_name('interface.json').read_text())
SUBMISSION = json.loads(Path(__file__).with_name('submission-interface.json').read_text())
DIRECTORY = Path(os.environ.get('ORACLE_DIR', '/opt/oracle'))
SOCKET = Path(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
MAX_REQUEST_BYTES = 16777216
ENCODER = json.JSONEncoder(ensure_ascii=True, allow_nan=False, separators=(',', ':'))


def read_request(client):
    data = bytearray()
    while True:
        end = data.find(b'\n')
        if end >= 0:
            if end + 1 > MAX_REQUEST_BYTES:
                raise ValueError('control request exceeds 16777216 bytes')
            return bytes(data[:end]), bytes(data[end + 1:])
        if len(data) >= MAX_REQUEST_BYTES:
            raise ValueError('control request exceeds 16777216 bytes')
        chunk = client.recv(min(65536, MAX_REQUEST_BYTES + 1 - len(data)))
        if not chunk:
            raise ValueError('incomplete request')
        data.extend(chunk)


def parse_request(line):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate request field')
            result[key] = value
        return result
    def nonfinite(value):
        raise ValueError('nonfinite request number')
    return json.loads(line, object_pairs_hook=unique, parse_constant=nonfinite)


def send_json(client, value, newline=True):
    buffer = bytearray()
    for chunk in ENCODER.iterencode(value):
        encoded = chunk.encode('ascii')
        for start in range(0, len(encoded), 65536):
            part = encoded[start:start + 65536]
            if len(buffer) + len(part) > 65536:
                client.sendall(buffer)
                buffer.clear()
            buffer.extend(part)
    if newline:
        if len(buffer) == 65536:
            client.sendall(buffer)
            buffer.clear()
        buffer.extend(b'\n')
    if buffer:
        client.sendall(buffer)


class Sessions:
    def __init__(self, sources):
        self.sources, self.items, self.used = sources, {}, 0
        self.lock = threading.RLock()

    def mark_cancelled(self, entry, expected_client=None):
        with entry['state_lock']:
            if expected_client is not None and entry.get('active_client') is not expected_client:
                return
            entry['closing'] = entry['cleanup_pending'] = True
            sim = entry['sim']
            client = entry.get('active_client')
        if client is not None:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if sim is not None:
            sim.cancel()

    def close_entry(self, token, entry):
        self.mark_cancelled(entry)
        if not entry['operation_lock'].acquire(timeout=10):
            raise RuntimeError('session cleanup is pending; retry close')
        try:
            with self.lock:
                if self.items.get(token) is not entry:
                    return
            if entry['sim'] is not None:
                close_confirmed(entry['sim'])
                entry['sim'] = None
            with self.lock:
                self.items.pop(token, None)
            entry['lease'].release()
        finally:
            entry['operation_lock'].release()

    def close_all(self):
        with self.lock:
            entries = list(self.items.items())
        for token, entry in entries:
            self.close_entry(token, entry)
        return len(entries) + replay.close_all_pending()

    def metadata(self, op):
        with self.lock:
            entries, used = list(self.items.items()), self.used
        if op == 'info':
            return {'ok': True, 'interface': INTERFACE, 'submission_interface': SUBMISSION['interface'], 'srams': SUBMISSION['srams'],
                    'simple_probe_policy': 'simple-pin-time-v1',
                    'native_probe_policy': 'native-public-pins-v1', 'native_time_unit': 'fs',
                    'start_policy': 'explicit-input-start-v1',
                    'initial_input_policy': 'all-public-inputs-explicit-four-state-v1',
                    'input_value_policy': 'four-state-0-1-x-z-v1', 'logic_state_model': 'four-state-functional-v1',
                    'automatic_input_cycles': 0, 'query_policy': 'unrestricted-probe-v1',
                    'queries_so_far': used, 'max_sessions': 1, 'session_idle_timeout_sec': None,
                    'session_lifetime_sec': None, 'operation_timeout_sec': None,
                    'request_receive_timeout_sec': None, 'max_request_bytes': MAX_REQUEST_BYTES,
                    'query_budget': None, 'open_sessions': len(entries),
                    'batch_run': replay.info(), **INSTANCE_QUOTA.info()}
        now = time.monotonic()
        rows = []
        for token, entry in sorted(entries, key=lambda pair: pair[1]['opened']):
            with entry['state_lock']:
                rows.append({'session': token, 'opened_seconds_ago': round(now - entry['opened'], 1),
                    'idle_seconds': round(now - entry['used'], 1),
                    'time_fs': getattr(entry['sim'], 'time_fs', None), 'opening': not entry['ready'],
                    'operation_active': entry['operation_lock'].locked(),
                    'cleanup_pending': entry['cleanup_pending']})
        return {'ok': True, 'sessions': rows + replay.pending_sessions() + replay.active_sessions()}

    def _watch(self, client, entry, stopped):
        poller = select.poll()
        poller.register(client, select.POLLHUP | select.POLLERR)
        while not stopped.wait(.05):
            if poller.poll(0):
                self.mark_cancelled(entry, expected_client=client)
                return

    def respond(self, request, client):
        if not isinstance(request, dict):
            raise ValueError('request must be an object')
        op = request.get('op')
        fields = {'info': {'op'}, 'open': {'op', 'initial_pins'}, 'drive': {'op', 'session', 'pins'},
            'advance': {'op', 'session', 'fs'}, 'read': {'op', 'session'},
            'close': {'op', 'session'}, 'cancel': {'op', 'session'},
            'events': {'op', 'session', 'events'}, 'events_stream': {'op', 'session', 'events'},
            'sessions': {'op'}, 'close_all': {'op'}}
        if not isinstance(op, str) or op not in fields:
            raise ValueError('unknown operation')
        if set(request) - fields[op]:
            raise ValueError('unexpected request field')
        if op in ('info', 'sessions'):
            send_json(client, self.metadata(op))
            return
        if op == 'close_all':
            send_json(client, {'ok': True, 'closed': self.close_all()})
            return
        token = request.get('session')
        if op in ('close', 'cancel') and isinstance(token, str):
            if replay.close_pending(token):
                send_json(client, {'ok': True})
                return
            if op == 'cancel' and replay.cancel_run(token):
                send_json(client, {'ok': True, 'cancelling': True})
                return
        if op == 'open':
            lease = INSTANCE_QUOTA.acquire('session')
            token, now = secrets.token_hex(16), time.monotonic()
            entry = {'sim': None, 'opened': now, 'used': now, 'lease': lease,
                'operation_lock': threading.Lock(), 'state_lock': threading.RLock(),
                'closing': False, 'cleanup_pending': False, 'ready': False, 'active_client': None}
            with self.lock:
                self.items[token] = entry
        else:
            with self.lock:
                entry = self.items.get(token) if isinstance(token, str) else None
            if entry is None:
                raise ValueError('unknown session (probe sessions lists the open sessions)')
        if op in ('close', 'cancel'):
            self.close_entry(token, entry)
            send_json(client, {'ok': True})
            return
        if not entry['operation_lock'].acquire(blocking=False):
            raise InstanceBusy('busy: this session already has an operation executing')
        with entry['state_lock']:
            entry['active_client'] = client
        stopped, watcher = threading.Event(), None
        cleanup = False
        released = False
        def complete():
            nonlocal released
            stopped.set()
            with entry['state_lock']:
                if entry['active_client'] is client:
                    entry['active_client'] = None
            if watcher is not None:
                watcher.join()
            with self.lock:
                self.used += 1
            released = True
            entry['operation_lock'].release()
        try:
            if op == 'open':
                from pin_alias import AliasSimulation
                AliasSimulation.validate_initial(request.get('initial_pins'))
            else:
                if entry['closing'] or entry['sim'] is None:
                    raise ValueError('session cleanup is pending; retry close')
                events = validated_events(entry['sim'], request)
            watcher = threading.Thread(target=self._watch, args=(client, entry, stopped), daemon=True)
            watcher.start()
            with entry['state_lock']:
                entry['used'] = time.monotonic()
            if op == 'open':
                def register(sim):
                    with entry['state_lock']:
                        entry['sim'] = sim
                        closing = entry['closing']
                    if closing:
                        sim.cancel()
                entry['sim'] = EventSimulation(self.sources, initial_pins=request.get('initial_pins'), on_construct=register)
                with entry['state_lock']:
                    entry['ready'] = True
                result = {'ok': True, 'session': token, 'time_fs': entry['sim'].time_fs}
                complete()
                send_json(client, result)
            elif op in ('events', 'events_stream'):
                count = 0
                if op == 'events':
                    client.sendall(b'{"samples":[')
                try:
                    for sample in iter_snapshots(entry['sim'], events):
                        if op == 'events':
                            if count:
                                client.sendall(b',')
                            send_json(client, sample, newline=False)
                        else:
                            send_json(client, {'sample': sample})
                        count += 1
                except Exception:
                    cleanup = True
                    stopped.set()
                    if op == 'events':
                        client.sendall(b'],"ok":false,"error":"model operation failed","samples_returned":' + str(count).encode() + b'}\n')
                    else:
                        send_json(client, {'ok': False, 'error': 'model operation failed', 'samples_returned': count})
                    return
                result = {'ok': True, 'time_fs': entry['sim'].time_fs, 'outputs': entry['sim'].snapshot['outputs']}
                complete()
                if op == 'events':
                    client.sendall(b'],')
                    # Strip only the opening brace; never collect the samples.
                    text = json.dumps(result, ensure_ascii=True, separators=(',', ':'))
                    client.sendall(text[1:].encode('ascii') + b'\n')
                else:
                    send_json(client, dict(result, events=count))
            else:
                result = next(iter_snapshots(entry['sim'], events))
                complete()
                send_json(client, {'ok': True, **result})
        except (ValueError, KeyError, TypeError) as error:
            if op == 'open':
                cleanup = not released
            if watcher is not None:
                cleanup = not released
                raise RuntimeError('native operation failed') from error
            raise
        except BaseException:
            cleanup = not released
            raise
        finally:
            stopped.set()
            if watcher is not None:
                watcher.join()
            if not released:
                with entry['state_lock']:
                    if cleanup:
                        entry['closing'] = entry['cleanup_pending'] = True
                    if entry['active_client'] is client:
                        entry['active_client'] = None
                entry['operation_lock'].release()
            if cleanup or entry['closing']:
                self.close_entry(token, entry)


def handle(client, sessions):
    handed_off = False
    try:
        try:
            client.settimeout(None)
            line, rest = read_request(client)
            request = parse_request(line)
            if isinstance(request, dict) and request.get('op') == 'run':
                replay.start(client, request, rest)
                handed_off = True
                return
            if rest:
                raise ValueError('send one request line per connection')
            sessions.respond(request, client)
        except InstanceBusy as error:
            send_json(client, {'ok': False, 'busy': True, 'error': str(error)})
        except (ValueError, KeyError, TypeError) as error:
            send_json(client, {'ok': False, 'error': str(error)[:300]})
        except Exception:
            send_json(client, {'ok': False, 'error': 'model operation failed; use sessions and close', 'infrastructure_failure': True})
    except OSError:
        pass
    finally:
        if not handed_off:
            client.close()


def main():
    sessions = Sessions([DIRECTORY / name for name in replay.CONFIG['ordered_sources']])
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
                threading.Thread(target=handle, args=(client, sessions), daemon=True).start()
    finally:
        replay.stop_all()
        sessions.close_all()


if __name__ == '__main__':
    main()
