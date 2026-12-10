"""Private native row model with persistent pin state and owned cleanup."""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import select
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid

CONTROL_BYTES = 16777216
BUFFER_BYTES = 65536


class Invalid(ValueError):
    pass


class Busy(ValueError):
    pass


class Cancelled(RuntimeError):
    pass


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class Installation:
    def __init__(self, path):
        self.config = json.loads(Path(path).read_text())
        c = self.config
        if c.get('format') != 'chip-native-row-reference-v2':
            raise RuntimeError('invalid installation configuration')
        if c.get('max_live_instances') != 1 or c.get('max_control_bytes') != CONTROL_BYTES:
            raise RuntimeError('invalid fixed admission boundary')
        for ref in c['files'].values():
            if sha(ref['path']) != ref['sha256']:
                raise RuntimeError('private installation identity differs')
        self.interface = json.loads(Path(c['files']['interface']['path']).read_text())
        self.input_width = self.interface['input_bits']
        self.output_width = self.interface['output_bits']
        spec = importlib.util.spec_from_file_location('_native_row_qualification', c['files']['qualifier']['path'])
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        self.qualification = engine.Qualification(json.loads(Path(c['files']['qualification']['path']).read_text()),
                engine.outputs_from_ports(self.interface['ports']))
        self.root = Path(c['work_root'])
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)


class Models:
    """The current object, including construction and failed cleanup, owns admission."""
    def __init__(self, install):
        self.install = install
        self.lock = threading.RLock()
        self.current = None

    def create(self, kind):
        with self.lock:
            if self.current is not None:
                raise Busy('one chip instance is already reserved; list and close it')
            model = NativeModel(self, kind)
            self.current = model
            return model

    def get(self, token):
        if type(token) is not str:
            raise Invalid('a token is required')
        with self.lock:
            if self.current is None or self.current.token != token:
                raise Invalid('unknown or closed token')
            return self.current

    def release(self, model):
        with self.lock:
            if self.current is model:
                self.current = None

    def entries(self):
        with self.lock:
            current = self.current
        return [] if current is None else [current.status()]


class NativeModel:
    def __init__(self, manager, kind):
        self.manager, self.install, self.kind = manager, manager.install, kind
        self.token = uuid.uuid4().hex
        self.work = Path(tempfile.mkdtemp(prefix='chip-', dir=self.install.root))
        self.state_lock = threading.RLock()
        self.operation = threading.Lock()
        self.cleanup_lock = threading.Lock()
        self.cancelled = threading.Event()
        self.proc = None
        self.constructing = False
        self.cleanup_pending = False
        self.closed = False
        self.state = 'reserved'
        self.rows = 0
        self.time_ns = 1
        self.serial = 0
        self.command_fd = self.reply_fd = None
        self.reply_pending = bytearray()
        self.connections = set()

    def status(self):
        with self.state_lock:
            return {'token':self.token, 'kind':self.kind, 'state':self.state,
                    'rows':self.rows, 'time_ns':self.time_ns,
                    'cleanup_pending':self.cleanup_pending,
                    'operation_in_progress':self.operation.locked()}

    def attach(self, conn):
        with self.state_lock:
            if self.cancelled.is_set():
                raise Cancelled('chip was cancelled')
            self.connections.add(conn)

    def detach(self, conn):
        with self.state_lock:
            self.connections.discard(conn)

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled('chip was cancelled')
        if self.proc is not None and self.proc.poll() is not None:
            raise RuntimeError('native model exited')

    def command(self, data):
        self.check()
        if len(data)>4096:
            raise RuntimeError('invalid private native command')
        while True:
            self.check()
            _, ready, _ = select.select([], [self.command_fd], [], 0.1)
            if ready:
                try:
                    n = os.write(self.command_fd, data)
                except BlockingIOError:
                    continue
                if n != len(data):
                    raise RuntimeError('incomplete private native command')
                return

    def reply(self, block=True):
        while True:
            if b'\n' in self.reply_pending:
                line, rest = self.reply_pending.split(b'\n',1)
                self.reply_pending = bytearray(rest)
                return bytes(line)
            if len(self.reply_pending)>4096:
                raise RuntimeError('native response is oversized')
            self.check()
            ready, _, _ = select.select([self.reply_fd], [], [], 0.1 if block else 0)
            if not ready:
                if not block:
                    return None
                continue
            try:
                data = os.read(self.reply_fd,4096)
            except BlockingIOError:
                continue
            if not data:
                raise RuntimeError('native response channel closed')
            self.reply_pending.extend(data)

    def start(self):
        with self.state_lock:
            self.check()
            if self.proc is not None:
                return
            if self.constructing:
                raise Busy('this chip is being created')
            self.constructing = True
            self.state = 'creating'
        try:
            command, reply = self.work/'commands', self.work/'replies'
            os.mkfifo(command,0o600)
            os.mkfifo(reply,0o600)
            self.command_fd = os.open(command, os.O_RDWR|os.O_NONBLOCK)
            self.reply_fd = os.open(reply, os.O_RDWR|os.O_NONBLOCK)
            files = self.install.config['files']
            argv = [files['vvp']['path'],'-n',files['model']['path'],
                    '+COMMAND='+str(command),'+REPLY='+str(reply)]
            with (self.work/'stdout.log').open('wb') as out, (self.work/'stderr.log').open('wb') as err:
                proc = subprocess.Popen(argv,cwd=self.work,stdin=subprocess.DEVNULL,
                        stdout=out,stderr=err,start_new_session=True,
                        env={'PATH':str(Path(files['vvp']['path']).parent)+':/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
                             'LC_ALL':'C','TMPDIR':str(self.work)})
            with self.state_lock:
                self.proc = proc
                self.constructing = False
            self.check()
            if self.reply() != b'READY 1':
                raise RuntimeError('native model start handshake differs')
            with self.state_lock:
                self.state = 'ready'
        except BaseException:
            with self.state_lock:
                self.constructing = False
            self.close()
            raise

    def next_paths(self):
        with self.state_lock:
            self.check()
            self.serial += 1
            return self.work/('input-'+str(self.serial)+'.bits'), self.work/('output-'+str(self.serial)+'.bits')

    def replay(self, source, output, count, sink, disconnected=lambda:False):
        self.start()
        self.check()
        # Native time is a real fixed-width simulator encoding, not a usage quota.
        if (1+(self.rows+count)*25)*1000 > (1<<64)-1:
            raise Invalid('requested time exceeds the native timestamp encoding')
        with self.state_lock:
            self.state = 'running'
        self.command(('F '+str(source)+' '+str(output)+'\n').encode('ascii'))
        received = 0
        pending = b''
        done = None
        # The file is a disk spool; only one bounded block and one partial row are in RAM.
        while not output.exists():
            self.check()
            if disconnected():
                raise Cancelled('request disconnected')
            time.sleep(0.01)
        with output.open('rb') as stream:
            while True:
                self.check()
                if disconnected():
                    raise Cancelled('request disconnected')
                data = stream.read(BUFFER_BYTES)
                if data:
                    fields = (pending+data).split(b'\n')
                    pending = fields.pop()
                    if len(pending)>self.install.output_width:
                        raise RuntimeError('invalid native output row')
                    batch = bytearray()
                    for row in fields:
                        if len(row)!=self.install.output_width or set(row)-set(b'01xz'):
                            raise RuntimeError('invalid native output row')
                        batch.extend(self.install.qualification.apply(row)+b'\n')
                        received += 1
                    if received>count:
                        raise RuntimeError('extra native sample')
                    if batch:
                        sink(bytes(batch))
                    continue
                if done is None:
                    done = self.reply(block=False)
                if done is not None:
                    fields = done.split()
                    if (len(fields)!=4 or fields[0]!=b'DONE' or int(fields[1])!=count
                            or int(fields[2])!=self.rows+count or int(fields[3])!=self.time_ns+25*count):
                        raise RuntimeError('native completion differs')
                    # DONE follows fclose. Recheck the file after observing completion.
                    data = stream.read(BUFFER_BYTES)
                    if data:
                        stream.seek(-len(data),1)
                        continue
                    if pending or received!=count:
                        raise RuntimeError('incomplete native sample stream')
                    break
                time.sleep(0.01)
        with self.state_lock:
            self.check()
            self.rows += count
            self.time_ns += 25*count
            self.state = 'ready'
        source.unlink(missing_ok=True)
        output.unlink(missing_ok=True)
        return {'rows':received,'total_rows':self.rows,'time_ns':self.time_ns}

    def read(self):
        self.start()
        self.command(b'C\n')
        fields = self.reply().split()
        if len(fields)!=3 or fields[0]!=b'VALUE' or int(fields[1])!=self.time_ns:
            raise RuntimeError('native read differs')
        row = fields[2]
        if len(row)!=self.install.output_width or set(row)-set(b'01xz'):
            raise RuntimeError('invalid native output row')
        return {'time_ns':self.time_ns,'row':self.install.qualification.apply(row).decode('ascii')}

    def close(self):
        """Cancel independently of the operation lock; retain ownership on any reap failure."""
        self.cancelled.set()
        if not self.cleanup_lock.acquire(blocking=False):
            return False
        try:
            with self.state_lock:
                if self.closed:
                    return True
                self.state = 'cancelling'
                self.cleanup_pending = True
                connections = list(self.connections)
                if self.constructing:
                    return False
                proc = self.proc
            for conn in connections:
                try:
                    conn.shutdown(2)
                except OSError:
                    pass
            try:
                if proc is not None:
                    if proc.poll() is None:
                        try:
                            os.killpg(proc.pid,signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                        try:
                            proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            try:
                                os.killpg(proc.pid,signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                            proc.wait(timeout=5)
                    else:
                        proc.wait(timeout=0)
                    if proc.poll() is None:
                        raise RuntimeError('native child remains live')
                for name in ('command_fd','reply_fd'):
                    fd = getattr(self,name)
                    if fd is not None:
                        os.close(fd)
                        setattr(self,name,None)
                shutil.rmtree(self.work,ignore_errors=False)
                with self.state_lock:
                    self.cleanup_pending = False
                    self.state = 'closed'
                    self.closed = True
                self.manager.release(self)
                return True
            except BaseException:
                with self.state_lock:
                    self.state = 'cleanup_pending'
                    self.cleanup_pending = True
                raise
        finally:
            self.cleanup_lock.release()
