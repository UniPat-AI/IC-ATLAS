"""Private fixed-cell reference service; observations use only the public pins."""
import json
import os
from pathlib import Path
import re
import secrets
import select
import signal
import socket
import tempfile
import threading
import time

from netlist_event_sim import EventSimulation, qualified_model

MAX_CONNECTIONS = 64
MAX_SESSIONS = MAX_RUNS = 1
REQUEST_LIMIT = 16 * 1024**2
REQUEST_TIMEOUT = MAX_RUN_ROWS = RUN_TIMEOUT = RUN_IO_TIMEOUT = None
DIGITS = re.compile(r'[0-9]+')


def validate_events(simulation, request):
    batch = request.get('events') if request['op'] == 'events' else [request]
    if not isinstance(batch, list):
        raise ValueError('events must be a list')
    total = simulation.time_fs
    allowed = {'drive': {'op', 'pins'}, 'advance': {'op', 'fs'}, 'read': {'op'}}
    for event in batch:
        if not isinstance(event, dict) or event.get('op') not in allowed:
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
    return batch


def execute_event(simulation, event):
    if event['op'] == 'drive':
        return simulation.drive(event['pins'])
    if event['op'] == 'advance':
        return simulation.advance_fs(event['fs'])
    return simulation.read()


def output_word(value, width):
    return value.lower() if isinstance(value, str) else format(value, '0%db' % width)


class ClientGone(Exception):
    pass


class RequestTooLarge(ValueError):
    pass


def client_closed(connection):
    try:
        readable, _, _ = select.select([connection], [], [], 0)
        return bool(readable) and connection.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b''
    except (BlockingIOError, InterruptedError):
        return False
    except (OSError, ValueError):
        return True


class WatchClient:
    """Disconnect cancellation is independent of a blocked model or socket write."""
    def __init__(self, connection, cancel):
        self.stop = threading.Event()
        def watch():
            while not self.stop.wait(0.1):
                if client_closed(connection):
                    cancel()
                    return
        self.thread = threading.Thread(target=watch, daemon=True) if connection is not None else None
    def __enter__(self):
        if self.thread is not None:
            self.thread.start()
        return self
    def __exit__(self, *_):
        self.stop.set()


class FileResponse:
    """Large event results stay in a private disk spool, never a samples list."""
    def __init__(self, directory):
        self.file = tempfile.TemporaryFile(prefix='probe-response-', dir=directory)
    def close(self):
        self.file.close()


class Session:
    def __init__(self, simulation, lease):
        self.simulation, self.lease = simulation, lease
        self.lock = threading.Lock()
        self.cancel_event = threading.Event()
        self.opened, self.used = time.time(), time.monotonic()
        self.closing = self.constructor_failed = False
        self.initializing = True
        self.close_error = None
        self.active_clients = set()


class Run:
    def __init__(self, token, connection):
        self.token, self.connection = token, connection
        self.simulation = None
        self.cancel_event = threading.Event()
        self.worker_done = threading.Event()
        self.cleanup_lock = threading.Lock()
        self.started = time.time()
        self.state, self.close_error = 'receiving', None
        self.rows_received = self.reads_sent = 0


class InstanceSlot:
    def __init__(self):
        self.lock, self.owner = threading.Lock(), None
    def acquire(self, kind):
        with self.lock:
            if self.owner is not None:
                return None
            token = secrets.token_hex(16)
            self.owner = (token, kind)
            return token
    def release(self, token):
        with self.lock:
            if self.owner is not None and self.owner[0] == token:
                self.owner = None
    def info(self):
        with self.lock:
            return dict(capacity=1, in_use=self.owner is not None,
                        owner=self.owner[1] if self.owner else None, queue=False)


def busy_response():
    return dict(ok=False, busy=True, error='chip instance busy: one session or batch run is active; '
                'inspect probe sessions or probe runs; explicitly close or cancel its token, then retry')


class ReferenceService:
    def __init__(self, model, interface, diagnostics=None):
        self.model, self.interface, self.diagnostics = model, interface, diagnostics
        self.sessions, self.runs, self.queries = {}, {}, 0
        self.lock, self.instance = threading.Lock(), InstanceSlot()
        self.max_row_bytes = 2 + 21 + sum(interface['inputs'].values()) + len(interface['inputs']) + 2

    def batch_policy(self):
        with self.lock:
            active = len(self.runs)
        return dict(format='chip-probe-run-v1', max_rows=None, timeout_sec=None,
                    io_timeout_sec=None, max_concurrent=1, active=active,
                    shared_with_sessions=True, queue=False,
                    stimulus='D TIME_FS input bits... | R TIME_FS', output='R TIME_FS output bits...',
                    input_order=list(self.interface['inputs']), output_order=list(self.interface['outputs']))

    def dispatch(self, request, connection=None):
        if not isinstance(request, dict):
            raise ValueError('request must be an object')
        operation = request.get('op')
        fields = {'info': {'op'}, 'open': {'op','initial_pins'},
                  'drive': {'op','session','pins'}, 'advance': {'op','session','fs'},
                  'read': {'op','session'}, 'events': {'op','session','events'},
                  'close': {'op','session'}, 'sessions': {'op'}, 'close_all': {'op'},
                  'runs': {'op'}, 'cancel': {'op','run'}}
        if not isinstance(operation, str) or operation not in fields or set(request)-fields[operation]:
            raise ValueError('unsupported operation or request field')
        if operation == 'info':
            with self.lock:
                queries, active = self.queries, len(self.sessions)
            return dict(ok=True, interface=self.interface, simple_probe_policy='simple-pin-time-v1',
                        native_probe_policy='binary-native-public-pins-v1',
                        logic_state_model='binary-input-four-state-output-v1', native_time_unit='fs',
                        initial_pins_required=True, automatic_clock_edges=0, automatic_reset=False,
                        query_policy='unrestricted-probe-v1', queries_so_far=queries, query_budget=None,
                        max_request_bytes=REQUEST_LIMIT, request_timeout_sec=None, model_operation_timeout_sec=None,
                        max_sessions=1, session_idle_timeout_sec=None, session_lifetime_sec=None,
                        active_sessions=active, session_recovery=['sessions', 'runs', 'close_all'],
                        max_instances=1, model_instance=self.instance.info(), batch_run=self.batch_policy())
        if operation == 'sessions':
            now = time.monotonic()
            with self.lock:
                listed = [dict(session=token, opened_at=round(item.opened, 3),
                    idle_sec=round(now-item.used, 3), time_fs=getattr(item.simulation, 'time_fs', 0),
                    closing=item.closing, cleanup_error=item.close_error, constructor_failed=item.constructor_failed,
                    state='cleanup_failed' if item.close_error else 'closing' if item.closing else
                          'initializing' if item.initializing else 'open')
                    for token, item in self.sessions.items()]
            return dict(ok=True, sessions=listed)
        if operation == 'runs':
            with self.lock:
                listed = [dict(run=token, started_at=item.started, state=item.state,
                    rows_received=item.rows_received, reads_sent=item.reads_sent,
                    cleanup_error=item.close_error) for token,item in self.runs.items()]
            return dict(ok=True, runs=listed)
        if operation == 'cancel':
            token = request.get('run')
            with self.lock:
                item = self.runs.get(token) if isinstance(token,str) else None
            if item is None:
                raise ValueError('unknown run')
            self.cancel_run(item)
            return dict(ok=True, cancelling=True, run=token)
        if operation == 'close_all':
            with self.lock:
                closing, running = list(self.sessions.items()), list(self.runs.values())
            for token,item in closing:
                self.close_session(token,item)
            for item in running:
                self.cancel_run(item)
            return dict(ok=True, closed=len(closing), cancelled_runs=len(running), closing=True)
        if operation == 'open':
            # Admission and publication are atomic with close_all and list operations.
            with self.lock:
                lease = self.instance.acquire('session')
                if lease is None:
                    return busy_response()
                try:
                    simulation = EventSimulation.__new__(EventSimulation)
                    simulation.transport = None
                    item = Session(simulation, lease)
                    item.lock.acquire()
                    self.sessions[lease] = item
                    if connection is not None:
                        item.active_clients.add(connection)
                except BaseException:
                    self.instance.release(lease)
                    raise
            error = None
            try:
                with WatchClient(connection, lambda: self.close_session(lease,item)):
                    EventSimulation.__init__(simulation, self.model, self.interface, request.get('initial_pins'),
                        diagnostic_directory=self.diagnostics, cancel_event=item.cancel_event)
                    if item.cancel_event.is_set():
                        raise RuntimeError('session creation cancelled')
            except BaseException as caught:
                error, item.constructor_failed = caught, True
            finally:
                item.initializing = False
                item.lock.release()
            if error is not None:
                self.close_session(lease,item,interrupt_clients=False)
                message = str(error)[:200] if isinstance(error,(ValueError,TypeError,KeyError)) else 'reference model initialization failed'
                return dict(ok=False,error=message+'; inspect probe sessions for cleanup',
                            cleanup_session=lease,cleanup_pending=True)
            return dict(ok=True,session=lease,time_fs=simulation.time_fs)
        token = request.get('session')
        with self.lock:
            item = self.sessions.get(token) if isinstance(token,str) else None
        if item is None:
            raise ValueError('unknown session')
        if operation == 'close':
            self.close_session(token,item)
            return dict(ok=True,closing=True)
        if not item.lock.acquire(blocking=False):
            return dict(ok=False,busy=True,error='session operation in progress; inspect or explicitly close it')
        response = None
        with self.lock:
            if connection is not None:
                item.active_clients.add(connection)
        try:
            if item.closing or item.constructor_failed:
                raise ValueError('session is closing or closed; inspect probe sessions')
            batch = validate_events(item.simulation,request)
            try:
                with WatchClient(connection,lambda: self.close_session(token,item)):
                    if operation == 'events':
                        response = FileResponse(self.diagnostics)
                        response.file.write(b'{"ok":true,"samples":[')
                        for index,event in enumerate(batch):
                            sample = execute_event(item.simulation,event)
                            if index:
                                response.file.write(b',')
                            response.file.write(json.dumps(sample).encode())
                        tail = dict(outputs=item.simulation.snapshot['outputs'],time_fs=item.simulation.time_fs)
                        response.file.write(b'],'+json.dumps(tail).encode()[1:]+b'\n')
                        response.file.seek(0)
                        result = response
                    else:
                        result = dict(ok=True,**execute_event(item.simulation,batch[0]))
            except BaseException:
                if response is not None:
                    response.close()
                self.close_session(token,item,interrupt_clients=False)
                raise
            item.used = time.monotonic()
        finally:
            item.lock.release()
        with self.lock:
            self.queries += 1
        return result

    def close_session(self, token, item, interrupt_clients=True):
        with self.lock:
            if self.sessions.get(token) is not item or item.closing:
                return
            item.closing, item.close_error = True, None
            item.cancel_event.set()
            # Automatic error cleanup preserves the current error response connection.
            clients = list(item.active_clients) if interrupt_clients else []
        for client in clients:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        def cleanup():
            try:
                # Constructor ownership is already registered. Its transport checks cancellation
                # before/after spawning and during pipe operations, so this lock can be acquired.
                transport = getattr(item.simulation,'transport',None)
                if transport is not None and hasattr(transport,'cancel'):
                    transport.cancel()
                with item.lock:
                    item.simulation.close()
                transport = getattr(item.simulation,'transport',None)
                process = getattr(transport,'proc',None)
                if process is not None and process.poll() is None:
                    raise RuntimeError('owned model remains alive')
            except Exception as error:
                with self.lock:
                    item.close_error, item.closing = type(error).__name__, False
                return
            with self.lock:
                self.sessions.pop(token,None)
            self.instance.release(item.lease)
        try:
            threading.Thread(target=cleanup,daemon=True).start()
        except BaseException:
            with self.lock:
                item.closing = False
                item.close_error = 'cleanup worker could not start; retry explicit close'
            raise

    def forget_client(self, client):
        with self.lock:
            for item in self.sessions.values():
                item.active_clients.discard(client)

    def parse_row(self, line, number, last_time):
        try:
            fields = line.decode('ascii').split()
        except UnicodeDecodeError:
            raise ValueError('row %d: rows must be ASCII text'%number) from None
        if len(fields)<2 or fields[0] not in ('D','R'):
            raise ValueError('row %d: a row is "D TIME_FS BITS..." or "R TIME_FS"'%number)
        if DIGITS.fullmatch(fields[1]) is None or len(fields[1])>20:
            raise ValueError('row %d: time must be a nonnegative decimal integer fs'%number)
        timestamp = int(fields[1])
        if timestamp<last_time or timestamp>EventSimulation.MAX_TIME_FS:
            raise ValueError('row %d: times must not decrease and must fit 64 bits'%number)
        if number==1 and fields[0]!='D':
            raise ValueError('row 1 must be a D row that sets every input')
        if fields[0]=='R':
            if len(fields)!=2:
                raise ValueError('row %d: a read row has no values'%number)
            return 'R',timestamp,None
        inputs = self.interface['inputs']
        if len(fields)!=2+len(inputs):
            raise ValueError('row %d: a drive row needs %d input words'%(number,len(inputs)))
        values = {}
        for (pin,width),word in zip(inputs.items(),fields[2:]):
            if len(word)!=width or set(word)-{'0','1'}:
                raise ValueError('row %d: input %s must be exactly %d binary digits'%(number,pin,width))
            values[pin] = word
        return 'D',timestamp,values

    def receive_rows(self, connection, rest, rows, spool, item):
        pending,received,last_time = rest,0,0
        while received<rows:
            if item.cancel_event.is_set():
                raise ClientGone('run cancelled')
            while b'\n' in pending and received<rows:
                line,pending = pending.split(b'\n',1)
                received += 1
                if len(line)>self.max_row_bytes:
                    raise ValueError('row %d is longer than any valid row'%received)
                _,last_time,_ = self.parse_row(line,received,last_time)
                spool.write(line+b'\n')
                item.rows_received = received
            if received==rows:
                break
            if len(pending)>self.max_row_bytes:
                raise ValueError('row %d is longer than any valid row'%(received+1))
            block = connection.recv(65536)
            if not block:
                raise ClientGone('stimulus ended after %d of %d rows'%(received,rows))
            pending += block
        if pending.strip():
            raise ValueError('more data follows the declared rows')

    def replay(self, connection, spool, item):
        inputs,outputs = self.interface['inputs'],self.interface['outputs']
        buffer,buffer_bytes = [],0
        def flush():
            nonlocal buffer_bytes
            if buffer:
                connection.sendall(b''.join(buffer))
                buffer.clear()
                buffer_bytes = 0
        item.state = 'replaying'
        last_flush = time.monotonic()
        for line in spool:
            if item.cancel_event.is_set():
                raise ClientGone('run cancelled')
            fields = line.split()
            op,timestamp = fields[0],int(fields[1])
            if op==b'D':
                values = {pin:word.decode() for pin,word in zip(inputs,fields[2:])}
                if item.simulation is None:
                    simulation = EventSimulation.__new__(EventSimulation)
                    simulation.transport = None
                    item.simulation = simulation
                    EventSimulation.__init__(simulation,self.model,self.interface,values,
                        diagnostic_directory=self.diagnostics,defer_initial_sample=True,cancel_event=item.cancel_event)
                item.simulation.batch_drive(timestamp,values)
            else:
                sample = item.simulation.batch_read(timestamp)['outputs']
                words = [output_word(sample[pin],width) for pin,width in outputs.items()]
                row = ('R %d %s\n'%(item.simulation.time_fs,' '.join(words))).encode()
                buffer.append(row)
                buffer_bytes += len(row)
                item.reads_sent += 1
            if buffer_bytes>=65536 or time.monotonic()-last_flush>0.2:
                flush()
                last_flush = time.monotonic()
        if item.simulation is not None:
            item.simulation.finish_batch()
        flush()

    def cleanup_run(self,item):
        with item.cleanup_lock:
            try:
                if item.simulation is not None:
                    item.simulation.close()
                    process = getattr(getattr(item.simulation,'transport',None),'proc',None)
                    if process is not None and process.poll() is None:
                        raise RuntimeError('owned model remains alive')
            except Exception as error:
                item.state,item.close_error = 'cleanup_failed',type(error).__name__
                return False
            with self.lock:
                self.runs.pop(item.token,None)
            self.instance.release(item.token)
            return True

    def cancel_run(self,item):
        item.state = 'closing'
        item.cancel_event.set()
        try:
            item.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        transport = getattr(item.simulation,'transport',None)
        if transport is not None and hasattr(transport,'cancel'):
            transport.cancel()
        if item.worker_done.is_set():
            try:
                threading.Thread(target=self.cleanup_run,args=(item,),daemon=True).start()
            except BaseException:
                item.state = 'cleanup_failed'
                item.close_error = 'cleanup worker could not start; retry explicit cancel'
                raise

    def run(self,connection,rest,request):
        if set(request)-{'op','rows'}:
            raise ValueError('unsupported operation or request field')
        rows = request.get('rows')
        if type(rows) is not int or rows<1:
            raise ValueError('rows must be a positive integer')
        with self.lock:
            token = self.instance.acquire('run')
            if token is None:
                return busy_response()
            try:
                item = Run(token,connection)
                self.runs[token] = item
            except BaseException:
                self.instance.release(token)
                raise
        started = time.monotonic()
        try:
            with WatchClient(connection,lambda:self.cancel_run(item)):
                with tempfile.TemporaryFile(prefix='probe-run-',dir=self.diagnostics) as spool:
                    self.receive_rows(connection,rest,rows,spool,item)
                    spool.seek(0)
                    self.replay(connection,spool,item)
            return dict(ok=True,op='run',rows=rows,reads=item.reads_sent,seconds=round(time.monotonic()-started,3))
        finally:
            item.worker_done.set()
            if not self.cleanup_run(item):
                raise RuntimeError('run cleanup failed; inspect probe runs and retry cancel')

    def close(self):
        self.dispatch(dict(op='close_all'))
        deadline = time.monotonic()+15  # shutdown/reap grace only
        while True:
            with self.lock:
                pending = bool(self.sessions or self.runs)
            if not pending:
                return
            if time.monotonic()>=deadline:
                raise RuntimeError('reference cleanup did not complete')
            time.sleep(0.01)


def read_request(connection):
    data = bytearray()
    connection.settimeout(None)
    while True:
        end = data.find(b'\n')
        if end>=0:
            if end+1>REQUEST_LIMIT:
                raise RequestTooLarge('request exceeds %d bytes including newline'%REQUEST_LIMIT)
            return bytes(data[:end]),bytes(data[end+1:])
        if len(data)>=REQUEST_LIMIT:
            raise RequestTooLarge('request exceeds %d bytes including newline'%REQUEST_LIMIT)
        chunk = connection.recv(min(65536,REQUEST_LIMIT+1-len(data)))
        if not chunk:
            raise ValueError('incomplete request')
        data.extend(chunk)


def serve_client(service,client,slots):
    try:
        with client:
            response = None
            drain_rejected = False
            try:
                raw,rest = read_request(client)
                request = json.loads(raw)
                if isinstance(request,dict) and request.get('op')=='run':
                    response = service.run(client,rest,request)
                else:
                    response = service.dispatch(request,client)
            except ClientGone:
                pass
            except RequestTooLarge as error:
                response = dict(ok=False,error=str(error))
                drain_rejected = True
            except (ValueError,TypeError,KeyError) as error:
                response = dict(ok=False,error=str(error)[:300])
            except Exception:
                response = dict(ok=False,error='reference simulation failed')
            try:
                if isinstance(response,FileResponse):
                    while chunk := response.file.read(65536):
                        client.sendall(chunk)
                elif response is not None:
                    client.sendall(json.dumps(response).encode()+b'\n')
                if drain_rejected:
                    # Deliver a complete error even if the sender has unread oversized bytes.
                    # Half-close the reply, then drain without accumulating or expiring data.
                    client.shutdown(socket.SHUT_WR)
                    while client.recv(65536):
                        pass
            except OSError:
                if isinstance(response,dict) and response.get('ok') and response.get('session'):
                    service.dispatch(dict(op='close',session=response['session']))
            finally:
                if isinstance(response,FileResponse):
                    response.close()
    finally:
        service.forget_client(client)
        slots.release()


def main():
    model,interface = qualified_model(Path(__file__).resolve().parent)
    diagnostics = Path(os.environ.get('REFERENCE_DIAGNOSTICS','/scratch/reference-diagnostics'))
    diagnostics.mkdir(parents=True,exist_ok=True)
    service = ReferenceService(model,interface,str(diagnostics))
    path = Path(os.environ.get('ORACLE_SOCK','/run/oracle/oracle.sock'))
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        path.unlink()
    def shutdown(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM,shutdown)
    slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
            server.bind(str(path))
            os.chmod(path,0o666)
            server.listen(64)
            while True:
                client,_ = server.accept()
                if not slots.acquire(blocking=False):
                    with client:
                        client.setblocking(False)
                        try:
                            client.sendall(json.dumps(dict(ok=False,busy=True,error='reference is serving 64 connections; retry shortly')).encode()+b'\n')
                        except OSError:
                            pass
                    continue
                threading.Thread(target=serve_client,args=(service,client,slots),daemon=True).start()
    finally:
        service.close()


if __name__=='__main__':
    main()
