from gate_runtime import EventSimulation, dispatch_native, Replay
from row_codec import parse_row, encode_values, FORMATS, CONTROL_MAX_BYTES
'Isolated reference-only oracle: pin/time sessions and stateless batch replay runs.'
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import signal
import subprocess
import threading
import time
from instance_quota import INSTANCE_QUOTA, InstanceBusy, single_limit, close_confirmed

SOCKET = Path(os.environ.get('ORACLE_SOCKET', '/run/oracle/oracle.sock'))
HERE = Path(__file__).resolve().parent
INTERFACE = json.loads((HERE / 'interface.json').read_text())
RUN_INPUTS = [name for name in INTERFACE['inputs'] if name != 'clk']
RUN_WIDTHS = [INTERFACE['inputs'][name] for name in RUN_INPUTS]


MAX_SESSIONS = single_limit('PROBE_MAX_SESSIONS')
IDLE_SEC = None
MAX_RUNS = single_limit('PROBE_MAX_RUNS')
SCRATCH = Path(os.environ.get('TMPDIR', '/scratch'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


BINARY_MESSAGE = ('binary edition: input values must be 0/1, given as an integer that fits the pin width or as a '
                  'full-width string of 0 and 1; X and Z are not accepted')


def binary_pins(pins, require_all):
    """Validate each input against its explicit public encoding; open sets every input."""
    if not isinstance(pins, dict):
        raise ValueError('open requires initial_pins: an object with a 0/1 value for every input (%s)'
                         % ', '.join(INTERFACE['inputs']) if require_all else 'pins must be an object')
    if require_all:
        missing = [name for name in INTERFACE['inputs'] if name not in pins]
        if missing:
            raise ValueError('open requires an initial value for every input; missing: ' + ', '.join(missing))
    for name,value in pins.items():
        width=INTERFACE['inputs'].get(name)
        if width is None:raise ValueError('unknown public input pin')
        if FORMATS.get(name) == 'b':
            if type(value)is int and 0<=value<(1<<width):continue
            if isinstance(value,str) and len(value)==width and not(set(value)-set('01xz')):continue
            raise ValueError('input requires a fitting integer or full-width lowercase 01xz word')
        if type(value)is int and 0<=value<(1<<width):continue
        if isinstance(value,str) and len(value)==width and not(set(value)-set('01')):continue
        raise ValueError(BINARY_MESSAGE)
    return pins




class Sessions:
    def __init__(self, sources):
        self.sources, self.items = sources, {}
        self.lock = threading.Lock()
        self.used = 0
        self.closed = False

    def info(self):
        with self.lock:
            return {'max_sessions': MAX_SESSIONS, 'open_sessions': len(self.items),
                    'session_idle_timeout_sec': None, **INSTANCE_QUOTA.info()}

    def get(self, token):
        with self.lock:
            item = self.items.get(token) if isinstance(token, str) else None
        if item is None:
            raise ValueError('unknown session')
        return item

    def _finish_close(self, token, item):
        with item['cleanup_lock']:
            if item['released']:
                return
            item['cleanup_pending'] = True
            if item['sim'] is not None:
                close_confirmed(item['sim'])
            with self.lock:
                if self.items.get(token) is item:
                    self.items.pop(token)
                item['released'] = True
            item['lease'].release()

    def open(self, initial_pins, client=None):
        lease = INSTANCE_QUOTA.acquire('session')
        token = secrets.token_hex(16)
        item = {'sim': None, 'lease': lease, 'last': time.monotonic(), 'opened': time.time(),
                'operation_lock': threading.Lock(), 'cleanup_lock': threading.Lock(),
                'cancel': threading.Event(), 'done': threading.Event(), 'active_client': client,
                'released': False, 'cleanup_pending': False}
        item['operation_lock'].acquire()
        with self.lock:
            if self.closed:
                lease.release()
                raise ValueError('reference service is closing')
            self.items[token] = item
        error = None
        try:
            sim = EventSimulation.__new__(EventSimulation)
            item['sim'] = sim
            EventSimulation.__init__(sim, self.sources, initial_pins=initial_pins,
                cancel_event=item['cancel'],
                cancel_check=(lambda: Replay.disconnected(client)) if client else None)
            if item['cancel'].is_set():
                raise RuntimeError('reference opening was cancelled')
            sim.cancel_check = None
            result = {'ok': True, 'session': token, 'time_fs': sim.time_fs}
        except BaseException as caught:
            error = caught
            item['cleanup_pending'] = True
        finally:
            item['active_client'] = None
            item['last'] = time.monotonic()
            item['done'].set()
            item['operation_lock'].release()
        if error is not None:
            self._finish_close(token, item)
            raise error
        return result

    def close(self, token):
        item = self.get(token)
        item['cleanup_pending'] = True
        item['cancel'].set()
        client = item.get('active_client')
        if client:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        sim = item.get('sim')
        if sim is not None:
            from gate_probe_adapter import stop_owned
            # Interrupt native I/O without waiting on the operation mutex.
            stop_owned(getattr(sim, 'proc', None))
        # This grace is solely for explicit cancellation/reap, never model work.
        if not item['done'].wait(2):
            return {'ok': True, 'cancel_requested': True, 'closed': False, 'cleanup_pending': True}
        self._finish_close(token, item)
        return {'ok': True, 'closed': True}

    def close_all(self):
        with self.lock:
            tokens = list(self.items)
        closed = 0
        for token in tokens:
            try:
                result = self.close(token)
            except ValueError:
                continue
            closed += bool(result.get('closed'))
        return {'ok': True, 'closed': closed}

    def shutdown(self):
        with self.lock:
            self.closed = True
        return self.close_all()

    def listing(self):
        now = time.monotonic()
        with self.lock:
            rows = [{'session': token, 'idle_sec': round(now - item['last'], 1),
                     'opened_at': item['opened'], 'cleanup_pending': item['cleanup_pending'],
                     'operation_active': not item['done'].is_set()}
                    for token, item in self.items.items()]
        return {'ok': True, 'sessions': rows, 'max_sessions': 1, 'session_idle_timeout_sec': None}

    def operate(self, request, client=None, sample_sink=None):
        token = request.get('session')
        item = self.get(token)
        if not item['operation_lock'].acquire(blocking=False):
            raise InstanceBusy('busy: a model operation is in progress')
        fatal = None
        try:
            if item['released'] or item['cleanup_pending']:
                raise ValueError('session cleanup is pending; retry close')
            item['done'].clear()
            item['active_client'] = client
            sim = item['sim']
            sim.cancel_check = (lambda: Replay.disconnected(client)) if client else None
            try:
                result = dispatch_native(sim, request, sample_sink=sample_sink)
            except (ValueError, KeyError, TypeError):
                raise
            except BaseException as error:
                fatal = error
                item['cleanup_pending'] = True
                item['cancel'].set()
                raise
            finally:
                sim.cancel_check = None
                item['active_client'] = None
                item['last'] = time.monotonic()
                item['done'].set()
            with self.lock:
                self.used += 1
            return {'ok': True, **result}
        finally:
            item['operation_lock'].release()
            if fatal is not None:
                self._finish_close(token, item)


class EventReply:
    """Encode each sample immediately; never accumulate an event result list."""
    def __init__(self, client, ndjson):
        self.client, self.ndjson, self.count = client, ndjson, 0
        self.started = False

    def sample(self, snapshot):
        if self.ndjson:
            payload = {'ok': True, 'sample': snapshot}
            self.client.sendall(json.dumps(payload).encode() + b'\n')
        else:
            self.client.sendall(b',' if self.started else b'{"samples":[')
            self.client.sendall(json.dumps(snapshot).encode())
        self.started = True
        self.count += 1

    def finish(self, metadata):
        metadata = dict(metadata)
        metadata.pop('samples', None)
        if self.ndjson:
            metadata['samples_count'] = self.count
            self.client.sendall(json.dumps(metadata).encode() + b'\n')
        else:
            if not self.started:
                self.client.sendall(b'{"samples":[')
            self.client.sendall(b'],' + json.dumps(metadata).encode()[1:] + b'\n')


FIELDS = {'info': {'op'}, 'open': {'op', 'initial_pins'}, 'drive': {'op', 'session', 'pins'},
          'advance': {'op', 'session', 'fs'}, 'read': {'op', 'session'}, 'close': {'op', 'session'},
          'events': {'op', 'session', 'events', 'stream'}, 'sessions': {'op'}, 'close_all': {'op'}, 'run': {'op', 'rows'}}


def serve(client, sessions, replay):
    with client, client.makefile('rb') as reader:
        event_reply = None
        try:
            line = reader.readline(CONTROL_MAX_BYTES + 1)
            if len(line) > CONTROL_MAX_BYTES:
                raise ValueError('control request exceeds 16777216 bytes')
            if not line.endswith(b'\n'):
                raise ValueError('incomplete request')
            request = json.loads(line)
            if not isinstance(request, dict):
                raise ValueError('request must be an object')
            op = request.get('op')
            if not isinstance(op, str) or op not in FIELDS:
                raise ValueError('operation must be one of ' + ', '.join(sorted(FIELDS)))
            if set(request) - FIELDS[op]:
                raise ValueError('unexpected request field')
            if op == 'info':
                response = {'ok': True, 'interface': INTERFACE, 'simple_probe_policy': 'simple-pin-time-v1',
                            'native_probe_policy': 'native-public-pins-v1', 'native_time_unit': 'fs',
                            'start_policy': 'explicit-input-start-v1', 'automatic_input_cycles': 0,
                            'query_policy': 'unrestricted-probe-v1', 'queries_so_far': sessions.used,
                            'query_budget': None, 'max_request_bytes': CONTROL_MAX_BYTES,
                            'operation_timeout_sec': None, 'receive_timeout_sec': None,
                            'input_file_bytes_limit': None, 'output_bytes_limit': None,
                            'log_bytes_limit': None, 'event_count_limit': None,
                            **sessions.info(), 'run': replay.info()}
            elif op == 'open':
                response = sessions.open(binary_pins(request.get('initial_pins'), True), client=client)
            elif op == 'close':
                token = request.get('session')
                response = replay.close_run(token)
                if response is None:
                    response = sessions.close(token)
            elif op == 'sessions':
                response = sessions.listing()
                response['sessions'].extend(replay.recovery_sessions())
            elif op == 'close_all':
                response = sessions.close_all()
                response['closed'] += replay.close_all_recoveries()
                response['cleanup_pending'] = sum(row['cleanup_pending'] for row in
                    sessions.listing()['sessions'] + replay.recovery_sessions())
            elif op == 'run':
                response = replay.run(client, reader, request.get('rows'))
            else:
                events = [request] if op == 'drive' else request.get('events')
                for event in events if isinstance(events, list) else []:
                    if isinstance(event, dict) and event.get('op') == 'drive':
                        binary_pins(event.get('pins'), False)
                if op == 'events':
                    if type(request.get('stream', False)) is not bool:
                        raise ValueError('stream must be a boolean')
                    event_reply = EventReply(client, request.get('stream', False))
                    response = sessions.operate(request, client=client, sample_sink=event_reply.sample)
                    event_reply.finish(response)
                    return
                response = sessions.operate(request, client=client)
        except InstanceBusy as error:
            response = {'ok': False, 'busy': True, 'error': str(error)}
        except (ValueError, KeyError, TypeError) as error:
            response = {'ok': False, 'error': str(error)[:300]}
        except Exception:
            response = {'ok': False, 'error': 'simulation failed or cancelled'}
        try:
            if event_reply is not None and event_reply.started:
                event_reply.finish(response)
            else:
                client.sendall(json.dumps(response).encode() + b'\n')
        except OSError:
            pass


def main():
    sessions = Sessions(None)
    replay = Replay(scratch=SCRATCH, diagnostics=Path(os.environ.get('REFERENCE_DIAGNOSTICS', '/scratch/reference-diagnostics')),
                    max_runs=MAX_RUNS)
    if SOCKET.exists():
        SOCKET.unlink()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(SOCKET))
        os.chmod(SOCKET, 0o666)
        server.listen(64)
        stopping = threading.Event()
        def stop_service(signum, frame):
            stopping.set()
            server.close()
        signal.signal(signal.SIGTERM, stop_service)
        signal.signal(signal.SIGINT, stop_service)
        try:
            while not stopping.is_set():
                try:
                    client, _ = server.accept()
                except OSError:
                    if stopping.is_set():
                        break
                    raise
                threading.Thread(target=serve, args=(client, sessions, replay), daemon=True).start()
        finally:
            replay.close()
            sessions.shutdown()
            SOCKET.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
