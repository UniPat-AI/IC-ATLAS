#!/usr/bin/env python3
"""Private native reference service with streamed uploads and one live chip."""
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import sys
import tempfile
import threading
import time
import uuid
import batch_backend
from bounded_log import BUFFER_BYTES
from pin_codec import MAX_REQUEST_BYTES, normalize_file, validate_output_row
from stateful_backend import GateSession, SessionError, SessionBusy

SOCK = os.environ.get('PROBE_SOCKET', '/run/oracle/probe.sock')
SCRATCH = os.environ.get('REFERENCE_DIAGNOSTICS', '/scratch/reference-diagnostics')
MAX_RUNS = 1
_lock = threading.RLock()
_slots, _connections = {}, set()
_binding = None
_shutdown = threading.Event()

def send_json(conn, value, prefix=b''):
    conn.sendall(prefix+json.dumps(value, sort_keys=True).encode('ascii')+b'\n')

def client_gone(conn):
    readable, _, errors = select.select([conn], [], [conn], 0)
    if errors:
        return True
    if readable:
        try:
            return conn.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b''
        except BlockingIOError:
            return False
        except OSError:
            return True
    return False

class Slot:
    def __init__(self, kind):
        self.token, self.kind = uuid.uuid4().hex, kind
        self.cancelled, self.ready, self.done = threading.Event(), threading.Event(), threading.Event()
        self.target = None
        self.cleanup_unverified = False
    def attach(self, target):
        with _lock:
            self.target = target
            self.ready.set()

def reserve(kind):
    with _lock:
        if _slots:
            raise SessionBusy('busy')
        slot = Slot(kind)
        _slots[slot.token] = slot
        return slot

def release(slot):
    with _lock:
        if _slots.get(slot.token) is slot:
            _slots.pop(slot.token)
        slot.done.set()

def close_token(token):
    with _lock:
        slot = _slots.get(token)
    if slot is None:
        return False
    if slot.cleanup_unverified:
        raise SessionError('session cleanup could not be confirmed; the instance slot remains reserved')
    slot.cancelled.set()
    # These are explicit cancellation/startup cleanup bounds, not model lifetimes.
    stop = time.monotonic()+10
    while not slot.ready.wait(.01):
        if slot.done.is_set():
            return True
        if time.monotonic() >= stop:
            slot.cleanup_unverified = True
            raise SessionError('reference cleanup could not be confirmed; the instance slot remains reserved')
    try:
        if slot.kind == 'session':
            slot.target.close()
            release(slot)
        else:
            slot.target.cancel()
            if not slot.done.wait(max(0, stop-time.monotonic())):
                raise SessionError('reference cleanup could not be confirmed; the instance slot remains reserved')
            if slot.cleanup_unverified:
                raise SessionError('reference cleanup could not be confirmed; the instance slot remains reserved')
    except BaseException:
        slot.cleanup_unverified = True
        raise
    return True

def get_session(req):
    token = req.get('session')
    with _lock:
        slot = _slots.get(token) if isinstance(token,str) else None
        if slot is None or slot.kind != 'session':
            raise SessionError('unknown session')
        target = slot.target
    if target is None:
        raise SessionBusy('busy')
    return slot, target

def info():
    with _lock:
        return dict(ok=True,service='probe',version=3,active_runs=len(_slots),
            active_batch_runs=sum(s.kind=='batch' for s in _slots.values()),
            active_sessions=sum(s.kind=='session' for s in _slots.values()),
            max_concurrent_runs=1,max_sessions=1,max_instances=1,active_instances=len(_slots),
            shared_capacity=True,max_rows=None,max_stimulus_bytes=None,
            run_timeout_sec=None,session_timeout_sec=None,receive_timeout_sec=None,
            idle_timeout_sec=None,max_total_calls=None,max_request_bytes=MAX_REQUEST_BYTES,
            diagnostic_buffer_bytes=BUFFER_BYTES,config_keys=['C0'],fixed_configuration={'C0':0},
            config_limits={'C0':[0,0]})

def read_control(source):
    raw = source.readline(MAX_REQUEST_BYTES+1)
    if len(raw) > MAX_REQUEST_BYTES:
        raise ValueError('control request exceeds 16777216 bytes')
    if not raw.endswith(b'\n'):
        raise ConnectionError('client closed during control request')
    try:
        value = json.loads(raw)
    except (ValueError,UnicodeError) as error:
        raise ValueError('invalid JSON control request') from error
    if not isinstance(value,dict):
        raise ValueError('request must be an object')
    return value

def copy_bytes(source, target, count):
    if type(count) is not int or not 0 < count <= MAX_REQUEST_BYTES:
        raise ValueError('request payload must contain 1..16777216 bytes')
    left = count
    while left:
        chunk = source.read(min(65536,left))
        if not chunk:
            raise ConnectionError('client closed during upload')
        target.write(chunk); left -= len(chunk)

class Upload:
    def __init__(self, source, request, segmented):
        self.work = Path(tempfile.mkdtemp(prefix='upload-',dir=SCRATCH))
        self.native = self.work/'input.rows'
        self.rows = 0
        raw = self.work/'upload.txt'
        try:
            with raw.open('wb') as target:
                if segmented:
                    while True:
                        frame = read_control(source)
                        if set(frame) != {'bytes'} or type(frame['bytes']) is not int:
                            raise ValueError('invalid upload frame')
                        if frame['bytes'] == 0:
                            break
                        copy_bytes(source,target,frame['bytes'])
                else:
                    copy_bytes(source,target,request.get('bytes'))
            with raw.open('rb') as source_file, self.native.open('wb') as target:
                self.rows = normalize_file(source_file,target)
            raw.unlink()
        except BaseException:
            self.cleanup()
            raise
    def cleanup(self):
        if self.work is not None:
            shutil.rmtree(self.work); self.work=None
    def native_rows(self):
        with self.native.open('rb') as source:
            for raw in source:
                yield raw.decode('ascii').rstrip('\n')

class BatchOperation:
    def __init__(self, slot, conn):
        self.slot, self.conn = slot, conn
        self.procs, self.proc_lock = [], threading.RLock()
        slot.attach(self)
    def track(self, proc):
        with self.proc_lock:
            self.procs.append(proc)
            if self.slot.cancelled.is_set():
                batch_backend.kill_group(proc)
    def cancel(self):
        self.slot.cancelled.set()
        try:
            self.conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        with self.proc_lock:
            for proc in self.procs:
                batch_backend.kill_group(proc)

def output_chunk(source, worker):
    chunk=source.read(65536)
    if not chunk and not worker.is_alive():
        # The producer may have appended its final bytes between the first
        # empty read and the observed termination. Confirm EOF after termination.
        return source.read(65536) or None
    return chunk

def batch(conn, upload):
    slot = reserve('batch')
    operation = BatchOperation(slot,conn)
    result, worker, sent, pending = {}, None, 0, bytearray()
    output = upload.work/'output.rows'; output.write_bytes(b'')
    final = None
    try:
        if slot.cancelled.is_set():
            raise SessionError('run cancelled')
        send_json(conn,dict(ok=True,rows=upload.rows,config={'C0':0}))
        def execute():
            try:
                result.update(batch_backend.run_native_file(upload.native,output,cwd=upload.work,
                    binding=_binding,popen_hook=operation.track,cancelled=slot.cancelled.is_set))
            except BaseException as error:
                result.update(status='error',returncode=None,seconds=None,error_type=type(error).__name__)
        worker = threading.Thread(target=execute,daemon=True); worker.start()
        with output.open('rb') as source:
            while True:
                if client_gone(conn) or _shutdown.is_set() or slot.cancelled.is_set():
                    operation.cancel()
                    return
                chunk = output_chunk(source,worker)
                if chunk is None:
                    break
                if chunk:
                    pending.extend(chunk)
                    while b'\n' in pending:
                        end = pending.index(b'\n')+1
                        line = validate_output_row(bytes(pending[:end])); del pending[:end]
                        conn.sendall(line); sent += 1
                    continue
                time.sleep(.01)
        worker.join()
        status = result.get('status','error')
        if pending or sent != upload.rows:
            status = 'error' if status=='ok' else status
        final = dict(status=status,rows_out=sent,seconds=result.get('seconds'))
    finally:
        slot.cancelled.set()
        try:
            with operation.proc_lock:
                for proc in operation.procs:
                    batch_backend.kill_group(proc)
            if worker is not None:
                worker.join()
            for proc in operation.procs:
                batch_backend.kill_group(proc); proc.wait(timeout=5)
            upload.cleanup()
            release(slot)
        except BaseException:
            slot.cleanup_unverified=True; slot.done.set()
            raise
    # Completion means the model and files have already been reclaimed.
    if final is not None:
        send_json(conn,final,b'#end ')

def handle(conn):
    upload = None
    try:
        with conn.makefile('rb') as source:
            request = read_control(source); op=request.get('op')
            if op=='info':
                return send_json(conn,info())
            if op in ('run','run_stream'):
                upload=Upload(source,request,op=='run_stream')
                return batch(conn,upload)
            if op=='open':
                slot=reserve('session'); session=None
                try:
                    session=GateSession.__new__(GateSession)
                    GateSession.__init__(session,_binding,SCRATCH,cancelled=slot.cancelled,attach=slot.attach)
                    if slot.cancelled.is_set():
                        raise SessionError('session is closed')
                    send_json(conn,dict(ok=True,session=slot.token,status='no_sample',rows=0,time_ns=0))
                except BaseException:
                    if session is not None and hasattr(session,'lock'):
                        session.close()
                    release(slot)
                    raise
                return
            if op=='sessions':
                with _lock:
                    listing=[]
                    for s in _slots.values():
                        if s.kind!='session':
                            continue
                        rows=getattr(s.target,'rows',0)
                        listing.append(dict(session=s.token,rows=rows,time_ns=rows*10,
                            seconds_remaining=None,
                            state='cleanup_failed' if s.cleanup_unverified or getattr(s.target,'cleanup_unverified',False)
                                else 'opening' if s.target is None else 'closing' if s.cancelled.is_set() else 'ready'))
                return send_json(conn,dict(ok=True,sessions=listing))
            if op in ('close_all','cancel'):
                with _lock:
                    tokens=[s.token for s in _slots.values() if op=='cancel' or s.kind=='session']
                closed=sum(bool(close_token(token)) for token in tokens)
                return send_json(conn,dict(ok=True,closed=closed))
            slot,session=get_session(request)
            if op=='close':
                close_token(slot.token); return send_json(conn,dict(ok=True))
            if op=='read':
                return send_json(conn,dict(ok=True,**session.read()))
            if op in ('step','step_stream'):
                upload=Upload(source,request,op=='step_stream')
                iterator=session.step_rows(upload.native_rows(),disconnected=lambda:client_gone(conn),connection=conn)
                try:
                    first=next(iterator)
                    final_rows=session.rows+upload.rows-1
                    send_json(conn,dict(ok=True,rows=upload.rows,total_rows=final_rows,
                                        time_ns=final_rows*10))
                    conn.sendall(first); sent=1
                    for row in iterator:
                        conn.sendall(row); sent+=1
                    upload.cleanup()
                    send_json(conn,dict(status='ok',rows_out=sent),b'#end ')
                except SessionBusy:
                    raise
                except BaseException:
                    close_token(slot.token)
                    raise
                finally:
                    iterator.close()
                return
            raise ValueError('unknown operation')
    except (ConnectionError,BrokenPipeError):
        pass
    except Exception as error:
        try:
            message=str(error) if isinstance(error,(ValueError,SessionError)) else 'reference operation failed'
            reply=dict(ok=False,error=message)
            if message=='busy':
                reply['recovery']='The single chip instance is occupied. Wait for it, or use probe sessions and probe close TOKEN, probe close_all, or probe cancel.'
            send_json(conn,reply)
        except OSError:
            pass
    finally:
        if upload is not None:
            upload.cleanup()
        with _lock:
            _connections.discard(conn)
        conn.close()

def reap_stopped(stop):
    while not stop.wait(.1):
        with _lock:
            tokens=[s.token for s in _slots.values() if s.kind=='session' and s.target is not None
                and not s.cleanup_unverified and getattr(s.target,'proc',None) is not None
                and s.target.proc.poll() is not None]
        for token in tokens:
            try:
                close_token(token)
            except Exception:
                pass

def health():
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(10)  # Environment startup diagnostic only.
        conn.connect(SOCK); conn.sendall(b'{"op":"info"}\n')
        return 0 if json.loads(conn.makefile('rb').readline()).get('ok') else 1

def main():
    global _binding
    if '--health' in sys.argv:
        return health()
    _binding=batch_backend.load_binding(); Path(SCRATCH).mkdir(parents=True,exist_ok=True)
    if os.path.exists(SOCK):
        os.unlink(SOCK)
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda signum,frame:_shutdown.set())
    reaper=threading.Thread(target=reap_stopped,args=(_shutdown,),daemon=True); reaper.start()
    workers=[]
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
        listener.bind(SOCK); os.chmod(SOCK,0o666); listener.listen(64); listener.settimeout(.2)
        try:
            while not _shutdown.is_set():
                try:
                    conn,_=listener.accept()
                except socket.timeout:
                    continue
                with _lock:
                    _connections.add(conn)
                worker=threading.Thread(target=handle,args=(conn,),daemon=True)
                workers.append(worker); worker.start(); workers=[w for w in workers if w.is_alive()]
        finally:
            _shutdown.set()
            with _lock:
                connections=list(_connections); tokens=list(_slots)
            for conn in connections:
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            for token in tokens:
                close_token(token)
            for worker in workers:
                worker.join(timeout=5)  # Explicit service shutdown only.
            reaper.join(timeout=5)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
