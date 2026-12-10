"""Isolated pin/time sessions and streaming fixed-cell batch replay."""
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import sys
import threading
import time
from native_backend_runtime import EventSimulation, dispatch_native
from single_instance import GATE, InstanceBusy, require_one, watch_disconnect
from probe_stream import FileReply, MAX_REQUEST_BYTES, read_request, reap_process
from sim import INTERFACE
import batch_replay

SOCKET = Path('/run/oracle/oracle.sock')
RECOVERY_HINT = 'use probe sessions, probe close TOKEN or probe close-all'


def reference_sources():
    config = json.loads(Path(__file__).with_name('native_backend-runtime.json').read_text())
    return [Path(config['reference_directory']) / name for name in config['ordered_sources']]


def self_test(sources):
    # This checks transport and four-state formatting. Complete source/gate
    # equivalence and known-bit correctness are independently qualified.
    pins = {name: 0 for name in INTERFACE['inputs']}
    pins['rst'] = 1
    sim = EventSimulation(sources)
    try:
        samples = [sim.drive(pins), sim.advance_fs(4000000), sim.drive({'clk': 1}),
                   sim.advance_fs(6000000), sim.drive({'clk': 0}), sim.read()]
        if [s['time_fs'] for s in samples] != [0, 4000000, 4000000, 10000000, 10000000, 10000000]:
            raise RuntimeError('session self-test: unexpected time')
        for sample in samples:
            outputs = sample['outputs']
            if set(outputs) != set(INTERFACE['outputs']):
                raise RuntimeError('session self-test: output schema mismatch')
            for name, value in outputs.items():
                width = INTERFACE['outputs'][name]
                if type(value) is int and 0 <= value < 1 << width:
                    continue
                if isinstance(value, str) and len(value) == width and not set(value) - set('01xz'):
                    continue
                raise RuntimeError('session self-test: invalid four-state output')
    finally:
        sim.close()
    if sim.proc is not None and sim.proc.poll() is None:
        raise RuntimeError('session self-test: child not reaped')
    batch_replay.self_test()


class SessionService:
    def __init__(self, sources, factory=EventSimulation):
        self.sources, self.factory = sources, factory
        self.lock = threading.RLock()
        self.sessions = {}
        self.used = 0
        self.stopping = False
        require_one('PROBE_MAX_SESSIONS')

    def listed(self):
        with self.lock:
            return [dict(session=token, time_fs=getattr(item['sim'], 'time_fs', 0),
                         idle_seconds=round(time.monotonic()-item['used'], 1),
                         operation=item['status'], cleanup_pending=item['status']=='cleanup_pending')
                    for token, item in self.sessions.items()]

    def close(self, token, *, cancel_requested=True):
        with self.lock:
            item = self.sessions.get(token)
        if item is None:
            return False
        if cancel_requested:item['cancel_requested']=True
        item['cancelled'].set()
        with item['cleanup_lock']:
            with self.lock:
                item['status'] = 'closing'
                processes = list(item['processes'])
            try:
                for process in processes:
                    reap_process(process)
                # A constructor may still be unwinding after its process died.
                # Never release admission while it could create another child.
                if not item['constructed'].wait(5):
                    raise RuntimeError('constructor cleanup incomplete')
                if item['sim'] is not None:
                    item['sim'].close()
                with self.lock:
                    processes = list(item['processes'])
                for process in processes:
                    reap_process(process)
                    if process.poll() is None:
                        raise RuntimeError('owned process not reaped')
            except BaseException:
                with self.lock:
                    item['status'] = 'cleanup_pending'
                raise RuntimeError('reference cleanup incomplete; instance remains busy; ' + RECOVERY_HINT)
            with self.lock:
                if self.sessions.get(token) is item:
                    self.sessions.pop(token)
            item['lease'].release()
            return True

    def close_all(self):
        with self.lock:
            tokens = list(self.sessions)
        closed, failures = 0, 0
        for token in tokens:
            try:
                closed += self.close(token)
            except Exception:
                failures += 1
        try:
            closed += batch_replay.close_all_pending()
        except Exception:
            failures += 1
        if failures:
            return dict(ok=False, closed=closed, infrastructure_failure=True,
                        error='reference cleanup incomplete; instance remains busy; ' + RECOVERY_HINT)
        return dict(ok=True, closed=closed)

    def open(self, request):
        pins = request.get('initial_pins')
        if pins is not None:
            if not isinstance(pins, dict):
                raise ValueError('initial_pins must be an object')
            for name, value in pins.items():
                width = INTERFACE['inputs'].get(name)
                if width is None or not (type(value) is int and 0 <= value < 1 << width or
                    isinstance(value, str) and len(value) == width and not set(value) - set('01')):
                    raise ValueError('initial input must fit a public input width')
        with self.lock:
            if self.stopping:
                raise ValueError('reference service is stopping')
            lease = GATE.acquire('session')
            token = secrets.token_hex(16)
            item = dict(lease=lease, sim=None, processes=[], status='opening',
                        used=time.monotonic(), cancelled=threading.Event(), cancel_requested=False,
                        constructed=threading.Event(), operation_lock=threading.Lock(),
                        cleanup_lock=threading.RLock())
            self.sessions[token] = item
        def track(process):
            with self.lock:
                item['processes'].append(process)
                cancelled = item['cancelled'].is_set()
            if cancelled and process.poll() is None:
                try:os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
        failure = None
        try:
            item['sim'] = self.factory(self.sources, initial_pins=pins,
                                      cancelled=item['cancelled'], on_process=track)
            if item['cancelled'].is_set():
                raise RuntimeError('open cancelled')
            with self.lock:
                item['status'] = 'idle'
        except BaseException as error:
            failure = error
        finally:
            item['constructed'].set()
        if failure is not None:
            explicitly_cancelled = item['cancel_requested']
            self.close(token,cancel_requested=False)
            if explicitly_cancelled:raise ValueError('open cancelled') from failure
            raise failure
        if item['cancelled'].is_set():raise RuntimeError('open cancelled')
        return dict(ok=True, session=token, time_fs=item['sim'].time_fs)

    def dispatch(self, request, connection=None):
        if not isinstance(request, dict):
            raise ValueError('request must be an object')
        fields = {'info': {'op'}, 'open': {'op','initial_pins'},
                  'drive': {'op','session','pins'}, 'advance': {'op','session','fs'},
                  'read': {'op','session'}, 'close': {'op','session'},
                  'events': {'op','session','events'}, 'sessions': {'op'}, 'close_all': {'op'}}
        op = request.get('op')
        if not isinstance(op, str) or op not in fields or set(request)-fields[op]:
            raise ValueError('invalid operation or unexpected request field')
        if op == 'info':
            with self.lock:
                active, used = len(self.sessions), self.used
            return dict(ok=True, interface=INTERFACE, simple_probe_policy='simple-pin-time-v1',
                        native_probe_policy='native-public-pins-v1', native_time_unit='fs',
                        start_policy='explicit-input-start-v1', automatic_input_cycles=0,
                        query_policy='unrestricted-probe-v1', queries_so_far=used,
                        max_sessions=1, active_sessions=active, query_budget=None,
                        session_idle_timeout_sec=None, session_lifetime_sec=None,
                        operation_timeout_sec=None, receive_timeout_sec=None, send_timeout_sec=None,
                        max_request_bytes=MAX_REQUEST_BYTES, max_events=None,
                        run_cleanup_pending=len(batch_replay.PENDING_CLEANUP),
                        batch_run=batch_replay.info(), **GATE.info())
        if op == 'sessions':
            return dict(ok=True, max_sessions=1, sessions=self.listed()+batch_replay.pending_sessions())
        if op == 'close_all':
            return self.close_all()
        if op == 'open':
            return self.open(request)
        token = request.get('session')
        if not isinstance(token, str):
            raise ValueError('session must be a token string')
        if op == 'close':
            if self.close(token) or batch_replay.close_pending(token):
                return dict(ok=True)
            raise ValueError('unknown session')
        with self.lock:
            item = self.sessions.get(token)
        if item is None:
            raise ValueError('unknown session')
        if not item['operation_lock'].acquire(False):
            raise InstanceBusy('busy: another operation is using this session')
        reply = None
        try:
            if item['status'] != 'idle' or item['cancelled'].is_set():
                raise InstanceBusy('busy: the session is opening or closing')
            item['status'], item['used'] = op, time.monotonic()
            def cancel():
                try:self.close(token)
                except Exception:pass  # recoverable cleanup_pending retains admission
            def execute():
                nonlocal reply
                if op == 'events':
                    reply = FileReply()
                    reply.write(b'{"samples":[')
                    first = True
                    def sample_sink(sample):
                        nonlocal first
                        if not first:reply.write(b',')
                        reply.json(sample); first = False
                    result = dispatch_native(item['sim'], request, sample_sink, item['cancelled'])
                    reply.write(b'],"ok":true,')
                    reply.write(b'"time_fs":');reply.json(result['time_fs'])
                    reply.write(b',"outputs":');reply.json(result['outputs']);reply.write(b'}\n')
                    return reply
                return dict(ok=True, **dispatch_native(item['sim'], request, cancelled=item['cancelled']))
            if connection is None:
                result = execute()
            else:
                with watch_disconnect(connection, cancel):
                    result = execute()
            with self.lock:self.used += 1
            return result
        except (ValueError, KeyError, TypeError):
            if reply is not None:reply.close()
            raise
        except BaseException:
            if reply is not None:reply.close()
            explicitly_cancelled = item['cancel_requested']
            self.close(token,cancel_requested=False)
            if explicitly_cancelled:raise ValueError('operation cancelled')
            raise
        finally:
            if not item['cancelled'].is_set():item['status'] = 'idle'
            item['operation_lock'].release()


def serve(server, service):
    connections, lock = set(), threading.Lock()
    def client_worker(client):
        handed_off, request, response = False, None, None
        try:
            try:
                line, rest = read_request(client)
                request = json.loads(line)
                if isinstance(request, dict) and request.get('op') == 'run':
                    batch_replay.start(client, rest, request)
                    handed_off = True
                    return
                if rest:raise ValueError('send exactly one JSON request per connection')
                response = service.dispatch(request, client)
            except (ValueError, KeyError, TypeError) as error:
                response = dict(ok=False, error=str(error)[:300], **({'busy':True} if getattr(error,'busy',False) else {}))
            except OSError:
                return
            except Exception:
                response = dict(ok=False, error='reference operation failed', infrastructure_failure=True)
            try:
                if isinstance(response, FileReply):response.send(client)
                else:
                    for part in json.JSONEncoder(separators=(',',':')).iterencode(response):
                        client.sendall(part.encode())
                    client.sendall(b'\n')
            except OSError:
                if isinstance(response,dict) and response.get('ok') and request.get('op')=='open':
                    service.close(response['session'])
        finally:
            if isinstance(response,FileReply):response.close()
            if not handed_off:client.close()
            with lock:connections.discard(client)
    try:
        while True:
            client, _ = server.accept()
            with lock:connections.add(client)
            threading.Thread(target=client_worker,args=(client,),daemon=True).start()
    finally:
        with service.lock:service.stopping = True
        with lock:current = list(connections)
        for connection in current:
            try:connection.shutdown(socket.SHUT_RDWR)
            except OSError:pass
        service.close_all()
        batch_replay.stop_all()


def main():
    sources = reference_sources()
    self_test(sources)
    service = SessionService(sources)
    SOCKET.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(str(SOCKET));os.chmod(SOCKET,0o666);server.listen(32)
        serve(server,service)


def shutdown(signum, frame):
    raise SystemExit(128+signum)


def run():
    for signum in (signal.SIGTERM,signal.SIGINT):signal.signal(signum,shutdown)
    try:main()
    finally:batch_replay.stop_all()


if __name__=='__main__':
    if sys.argv[1:]==['--self-test']:
        self_test(reference_sources());print('reference self-test passed')
    elif sys.argv[1:]:raise SystemExit('usage: oracle.py [--self-test]')
    else:run()
