#!/usr/bin/env python3
"""Streaming native pin replay; one owned model, explicit cancellation."""
from collections import deque
import errno, json, os, re, select, shutil, signal, socket, subprocess, sys, tempfile, threading, time, uuid
import vcd_view
from qualify_trace import qualify_line

SOCK = os.environ.get("PROBE_SOCKET", "/run/oracle/probe.sock")
VVP = os.environ.get("REFERENCE_VVP", "/opt/chip-reference/model/stream.vvp")
SPOOL = os.environ.get("REFERENCE_SPOOL", "/var/lib/chip-reference/spool")
MAX_CONTROL = 16777216
LOG_BUFFER = 16777216
CHUNK = 65536
LINE = re.compile(rb"^[01] [01] [0-9a-fA-F]{2}$")
INFO = {'service': 'reference', 'ops': ['info', 'run', 'list', 'cancel'], 'max_lines': None, 'max_model_instances': 1, 'max_parallel_runs': 1, 'run_timeout_sec': None, 'queue_wait_sec': None, 'max_vcd_bytes': None, 'row_period_ns': 10, 'input_update_offsets_ns': [0], 'output_sample_offsets_ns': [4, 9], 'input_fields': ['rst', 'input1', 'input0'], 'output_fields': [{'name': 'output0', 'width': 8}, {'name': 'output1', 'width': 1}, {'name': 'output2', 'width': 1}, {'name': 'sram0_raddr_pre', 'width': 8}, {'name': 'sram0_waddr_pre', 'width': 8}, {'name': 'sram0_wdata_pre', 'width': 8}, {'name': 'sram0_we_pre', 'width': 1}, {'name': 'sram0_re_pre', 'width': 1}, {'name': 'sram1_raddr_pre', 'width': 8}, {'name': 'sram1_waddr_pre', 'width': 8}, {'name': 'sram1_wdata_pre', 'width': 8}, {'name': 'sram1_we_pre', 'width': 1}, {'name': 'sram1_re_pre', 'width': 1}, {'name': 'sram2_raddr_pre', 'width': 8}, {'name': 'sram2_waddr_pre', 'width': 8}, {'name': 'sram2_wdata_pre', 'width': 8}, {'name': 'sram2_we_pre', 'width': 1}, {'name': 'sram2_re_pre', 'width': 1}, {'name': 'sram3_raddr_pre', 'width': 8}, {'name': 'sram3_waddr_pre', 'width': 8}, {'name': 'sram3_wdata_pre', 'width': 8}, {'name': 'sram3_we_pre', 'width': 1}, {'name': 'sram3_re_pre', 'width': 1}, {'name': 'sram0_raddr_post', 'width': 8}, {'name': 'sram0_waddr_post', 'width': 8}, {'name': 'sram0_wdata_post', 'width': 8}, {'name': 'sram0_we_post', 'width': 1}, {'name': 'sram0_re_post', 'width': 1}, {'name': 'sram1_raddr_post', 'width': 8}, {'name': 'sram1_waddr_post', 'width': 8}, {'name': 'sram1_wdata_post', 'width': 8}, {'name': 'sram1_we_post', 'width': 1}, {'name': 'sram1_re_post', 'width': 1}, {'name': 'sram2_raddr_post', 'width': 8}, {'name': 'sram2_waddr_post', 'width': 8}, {'name': 'sram2_wdata_post', 'width': 8}, {'name': 'sram2_we_post', 'width': 1}, {'name': 'sram2_re_post', 'width': 1}, {'name': 'sram3_raddr_post', 'width': 8}, {'name': 'sram3_waddr_post', 'width': 8}, {'name': 'sram3_wdata_post', 'width': 8}, {'name': 'sram3_we_post', 'width': 1}, {'name': 'sram3_re_post', 'width': 1}, {'name': 'sram0_rdata', 'width': 8}, {'name': 'sram1_rdata', 'width': 8}, {'name': 'sram2_rdata', 'width': 8}, {'name': 'sram3_rdata', 'width': 8}], 'ports': [{'name': 'clk', 'dir': 'input', 'width': 1}, {'name': 'rst', 'dir': 'input', 'width': 1}, {'name': 'input0', 'dir': 'input', 'width': 8}, {'name': 'input1', 'dir': 'input', 'width': 1}, {'name': 'output0', 'dir': 'output', 'width': 8}, {'name': 'output1', 'dir': 'output', 'width': 1}, {'name': 'output2', 'dir': 'output', 'width': 1}, {'name': 'sram0_we', 'dir': 'output', 'width': 1}, {'name': 'sram0_waddr', 'dir': 'output', 'width': 8}, {'name': 'sram0_wdata', 'dir': 'output', 'width': 8}, {'name': 'sram0_re', 'dir': 'output', 'width': 1}, {'name': 'sram0_raddr', 'dir': 'output', 'width': 8}, {'name': 'sram0_rdata', 'dir': 'input', 'width': 8}, {'name': 'sram1_we', 'dir': 'output', 'width': 1}, {'name': 'sram1_waddr', 'dir': 'output', 'width': 8}, {'name': 'sram1_wdata', 'dir': 'output', 'width': 8}, {'name': 'sram1_re', 'dir': 'output', 'width': 1}, {'name': 'sram1_raddr', 'dir': 'output', 'width': 8}, {'name': 'sram1_rdata', 'dir': 'input', 'width': 8}, {'name': 'sram2_we', 'dir': 'output', 'width': 1}, {'name': 'sram2_waddr', 'dir': 'output', 'width': 8}, {'name': 'sram2_wdata', 'dir': 'output', 'width': 8}, {'name': 'sram2_re', 'dir': 'output', 'width': 1}, {'name': 'sram2_raddr', 'dir': 'output', 'width': 8}, {'name': 'sram2_rdata', 'dir': 'input', 'width': 8}, {'name': 'sram3_we', 'dir': 'output', 'width': 1}, {'name': 'sram3_waddr', 'dir': 'output', 'width': 8}, {'name': 'sram3_wdata', 'dir': 'output', 'width': 8}, {'name': 'sram3_re', 'dir': 'output', 'width': 1}, {'name': 'sram3_raddr', 'dir': 'output', 'width': 8}, {'name': 'sram3_rdata', 'dir': 'input', 'width': 8}], 'observed_ports': [{'name': 'clk', 'dir': 'input', 'width': 1}, {'name': 'rst', 'dir': 'input', 'width': 1}, {'name': 'input0', 'dir': 'input', 'width': 8}, {'name': 'input1', 'dir': 'input', 'width': 1}, {'name': 'output0', 'dir': 'output', 'width': 8}, {'name': 'output1', 'dir': 'output', 'width': 1}, {'name': 'output2', 'dir': 'output', 'width': 1}, {'name': 'sram0_we', 'dir': 'output', 'width': 1}, {'name': 'sram0_waddr', 'dir': 'output', 'width': 8}, {'name': 'sram0_wdata', 'dir': 'output', 'width': 8}, {'name': 'sram0_re', 'dir': 'output', 'width': 1}, {'name': 'sram0_raddr', 'dir': 'output', 'width': 8}, {'name': 'sram0_rdata', 'dir': 'output', 'width': 8}, {'name': 'sram1_we', 'dir': 'output', 'width': 1}, {'name': 'sram1_waddr', 'dir': 'output', 'width': 8}, {'name': 'sram1_wdata', 'dir': 'output', 'width': 8}, {'name': 'sram1_re', 'dir': 'output', 'width': 1}, {'name': 'sram1_raddr', 'dir': 'output', 'width': 8}, {'name': 'sram1_rdata', 'dir': 'output', 'width': 8}, {'name': 'sram2_we', 'dir': 'output', 'width': 1}, {'name': 'sram2_waddr', 'dir': 'output', 'width': 8}, {'name': 'sram2_wdata', 'dir': 'output', 'width': 8}, {'name': 'sram2_re', 'dir': 'output', 'width': 1}, {'name': 'sram2_raddr', 'dir': 'output', 'width': 8}, {'name': 'sram2_rdata', 'dir': 'output', 'width': 8}, {'name': 'sram3_we', 'dir': 'output', 'width': 1}, {'name': 'sram3_waddr', 'dir': 'output', 'width': 8}, {'name': 'sram3_wdata', 'dir': 'output', 'width': 8}, {'name': 'sram3_re', 'dir': 'output', 'width': 1}, {'name': 'sram3_raddr', 'dir': 'output', 'width': 8}, {'name': 'sram3_rdata', 'dir': 'output', 'width': 8}], 'srams': [{'sram': 0, 'model': 'sram_dp', 'words': 205, 'address_bits': 8, 'width': 8, 'init_zero': 1}, {'sram': 1, 'model': 'sram_dp', 'words': 205, 'address_bits': 8, 'width': 8, 'init_zero': 1}, {'sram': 2, 'model': 'sram_dp', 'words': 188, 'address_bits': 8, 'width': 8, 'init_zero': 1}, {'sram': 3, 'model': 'sram_dp', 'words': 188, 'address_bits': 8, 'width': 8, 'init_zero': 1}], 'waveform': 'native continuous top-level port events; no internal nodes; scored samples unchanged', 'max_input_bytes': None, 'max_output_bytes': None, 'max_log_bytes': None, 'max_control_request_bytes': 16777216, 'request_receive_timeout_sec': None, 'connection_idle_timeout_sec': None, 'max_log_buffer_bytes': 16777216, 'session_idle_timeout_sec': None, 'session_lifetime_sec': None}

registry_lock = threading.Lock()
active = None


class Gone(Exception):
    pass


def status(conn, obj):
    conn.sendall(json.dumps(obj, separators=(',', ':')).encode() + b'\n')


def client_gone(conn):
    # POLLHUP is a full close; EOF from SHUT_WR still permits output delivery.
    poller = select.poll()
    poller.register(conn, select.POLLHUP | select.POLLERR)
    return any(ev & (select.POLLHUP | select.POLLERR | select.POLLNVAL)
               for _, ev in poller.poll(0))


class LiveRun:
    def __init__(self, conn, token):
        self.conn, self.token = conn, token
        self.cancelled = threading.Event()
        self.finished = threading.Event()
        self.process = None
        self.work = None
        self.state = 'starting'
        self.received = self.sent = self.log_bytes = 0
        self.error = None
        self.log = deque()
        self.log_size = 0
        self.marker = False
        self.log_tail = b''
        self.cleanup_lock = threading.Lock()

    def snapshot(self):
        return {'id': self.token, 'state': self.state,
                'rows_received': self.received, 'rows_returned': self.sent}

    def cancel(self):
        self.cancelled.set()
        self.state = 'cancelling'
        try:
            self.conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def reap(self):
        # These bounds apply only after explicit cancellation/failure/cleanup.
        with self.cleanup_lock:
            p = self.process
            if p is not None and p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    try:
                        p.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        self.state = 'cleanup_failed'
                        return False
            if p is not None:
                p.wait()
            return True

    def drain_log(self):
        with self.process.stdout as stream:
            while True:
                chunk = stream.read(CHUNK)
                if not chunk:
                    break
                self.log_bytes += len(chunk)
                self.marker |= b'REPLAY_DONE' in self.log_tail + chunk
                self.log_tail = chunk[-64:]
                self.log.append(chunk)
                self.log_size += len(chunk)
                # Leave room for the read chunk, marker lookbehind and deque
                # overhead within the 16 MiB diagnostic-memory budget.
                while self.log_size > LOG_BUFFER - 4 * CHUNK:
                    self.log_size -= len(self.log.popleft())

    def watch(self):
        while not self.finished.wait(.05):
            if client_gone(self.conn):
                self.cancel()
            if self.cancelled.is_set() or self.error is not None:
                self.reap()
                return


def release(run):
    global active
    with registry_lock:
        if active is run:
            active = None


def feed_rows(run, rf, rows, path):
    fd = None
    try:
        while not run.cancelled.is_set():
            try:
                fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
                break
            except OSError as e:
                if e.errno != errno.ENXIO:
                    raise
                if run.process.poll() is not None:
                    raise RuntimeError('reference stopped before input opened')
                run.cancelled.wait(.02)
        if fd is None:
            return
        while rows is None or run.received < rows:
            raw = rf.readline(256)
            if not raw:
                if rows is not None or run.received == 0:
                    raise ValueError('stimulus ended before the declared row count')
                break
            if not raw.endswith(b'\n') or not LINE.fullmatch(raw.rstrip(b'\r\n')):
                raise ValueError('line %d has invalid pin fields' % (run.received + 1))
            view = memoryview(raw.rstrip(b'\r\n') + b'\n')
            while view and not run.cancelled.is_set():
                try:
                    count = os.write(fd, view)
                    view = view[count:]
                except BlockingIOError:
                    select.select([], [fd], [], .05)
            if run.cancelled.is_set():
                return
            run.received += 1
    except (OSError, ValueError, RuntimeError) as e:
        if not run.cancelled.is_set():
            run.error = str(e) if isinstance(e, ValueError) else 'reference input failed'
    finally:
        if fd is not None:
            os.close(fd)


def do_run(conn, rf, req):
    global active
    rows = req.get('rows')
    token = req.get('id', uuid.uuid4().hex)
    if rows is not None and (type(rows) is not int or rows < 1):
        return status(conn, {'ok': False, 'error': 'rows must be a positive integer or null'})
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', token):
        return status(conn, {'ok': False, 'error': 'invalid run id'})
    if type(req.get('vcd', False)) is not bool:
        return status(conn, {'ok': False, 'error': 'vcd must be boolean'})
    with registry_lock:
        if active is not None:
            return status(conn, {'ok': False, 'error': 'busy: the single chip instance is occupied'})
        run = active = LiveRun(conn, token)
    outfd = None
    feeder = logger = watcher = None
    try:
        run.work = tempfile.mkdtemp(prefix='run-', dir=SPOOL)
        stim, out = (os.path.join(run.work, n) for n in ('input.fifo', 'trace.fifo'))
        wave, public = (os.path.join(run.work, n) for n in ('native.vcd', 'ports.vcd'))
        os.mkfifo(stim, 0o600)
        os.mkfifo(out, 0o600)
        outfd = os.open(out, os.O_RDONLY | os.O_NONBLOCK)
        argv = ['vvp', '-n', VVP, '+stim=' + stim, '+out=' + out]
        if req.get('vcd'):
            argv.append('+vcd=' + wave)
        run.process = subprocess.Popen(argv, cwd=run.work, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       start_new_session=True)
        print(json.dumps({'event':'model-start','id':token,'pid':run.process.pid}), file=sys.stderr, flush=True)
        run.state = 'running'
        logger = threading.Thread(target=run.drain_log, daemon=True)
        feeder = threading.Thread(target=feed_rows, args=(run, rf, rows, stim), daemon=True)
        watcher = threading.Thread(target=run.watch, daemon=True)
        logger.start(); feeder.start(); watcher.start()
        pending = b''
        while True:
            if run.cancelled.is_set():
                raise Gone()
            if run.error is not None:
                raise ValueError(run.error)
            try:
                chunk = os.read(outfd, CHUNK)
            except BlockingIOError:
                chunk = b''
            if chunk:
                pending += chunk
                cut = pending.rfind(b'\n') + 1
                if cut:
                    block = b''.join(qualify_line(row) + b'\n' for row in pending[:cut].splitlines())
                    conn.sendall(block)
                    run.sent += block.count(b'\n')
                    pending = pending[cut:]
                if len(pending) > 1024:
                    raise RuntimeError('invalid reference trace row')
                continue
            if run.process.poll() is not None:
                break
            run.cancelled.wait(.005)
        # A stopped model cannot consume more input; wake an incomplete sender.
        if feeder.is_alive():
            try:
                conn.shutdown(socket.SHUT_RD)
            except OSError:
                pass
        feeder.join()
        logger.join()
        if (run.error or run.process.returncode != 0 or not run.marker or pending
                or run.sent != run.received or (rows is not None and run.sent != rows)):
            raise RuntimeError(run.error or 'reference simulation failed')
        size = 0
        if req.get('vcd'):
            run.state = 'waveform'
            with open(wave, 'rb') as source, open(public, 'wb') as target:
                vcd_view.project_stream(source, target, cancelled=run.cancelled.is_set)
            size = os.path.getsize(public)
        status(conn, {'ok': True, 'rows': run.sent, 'vcd_bytes': size, 'id': token})
        if size:
            with open(public, 'rb') as stream:
                while True:
                    chunk = stream.read(CHUNK)
                    if not chunk:
                        break
                    conn.sendall(chunk)
    except Gone:
        pass
    except (OSError, ValueError, RuntimeError) as e:
        if not run.cancelled.is_set():
            try:
                status(conn, {'ok': False, 'error': str(e) if isinstance(e, ValueError)
                              else 'reference simulation failed'})
            except OSError:
                pass
    finally:
        run.finished.set()
        # Unblock socket input/output before joining workers on a failed run.
        try:
            conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        reaped = run.reap()
        if run.process is not None:
            print(json.dumps({'event':'model-reaped','id':token,'pid':run.process.pid,'reaped':reaped,'returncode':run.process.poll(),'rows_received':run.received,'rows_returned':run.sent}), file=sys.stderr, flush=True)
        for worker in (feeder, logger, watcher):
            if worker is not None:
                worker.join()
        if outfd is not None:
            os.close(outfd)
        if reaped:
            try:
                if run.work:
                    shutil.rmtree(run.work)
            except OSError:
                run.state = 'cleanup_failed'
            else:
                release(run)


def control(conn, req):
    op = req.get('op')
    if op == 'info':
        return status(conn, INFO)
    if op == 'list':
        with registry_lock:
            models = [active.snapshot()] if active is not None else []
        return status(conn, {'ok': True, 'runs': models})
    if op == 'cancel':
        token = req.get('id')
        if not isinstance(token, str):
            return status(conn, {'ok': False, 'error': 'cancel requires a run id from list'})
        with registry_lock:
            run = active if active is not None and active.token == token else None
        if run is None:
            return status(conn, {'ok': False, 'error': 'no such live run'})
        retry_cleanup = run.state == 'cleanup_failed'
        run.cancel()
        if retry_cleanup and run.reap():
            try:
                if run.work and os.path.exists(run.work):
                    shutil.rmtree(run.work)
            except OSError:
                run.state = 'cleanup_failed'
                return status(conn, {'ok': False, 'id': token, 'error': 'cleanup incomplete; retry cancel'})
            release(run)
        return status(conn, {'ok': True, 'id': token, 'cancellation_requested': True})
    return status(conn, {'ok': False, 'error': 'unknown op'})


def handle(conn):
    rf = None
    try:
        rf = conn.makefile('rb')
        head = rf.readline(MAX_CONTROL + 1)
        if len(head) > MAX_CONTROL:
            return status(conn, {'ok': False, 'error': 'control request exceeds 16777216 bytes'})
        if not head.endswith(b'\n'):
            return status(conn, {'ok': False, 'error': 'control request must end with LF'})
        try:
            req = json.loads(head)
        except (ValueError, UnicodeError):
            return status(conn, {'ok': False, 'error': 'invalid control JSON'})
        if type(req) is not dict:
            return status(conn, {'ok': False, 'error': 'control request must be an object'})
        if req.get('op') == 'run':
            do_run(conn, rf, req)
        else:
            control(conn, req)
    except (OSError, ValueError):
        pass
    finally:
        if rf is not None:
            rf.close()
        conn.close()


def health():
    s = socket.socket(socket.AF_UNIX)
    # Startup diagnosis only; public operations have no deadline.
    s.settimeout(10)
    try:
        s.connect(SOCK)
        s.sendall(b'{"op":"info"}\n')
        return 0 if json.loads(s.makefile('rb').readline()).get('service') == 'reference' else 1
    finally:
        s.close()


def main():
    if '--health' in sys.argv:
        return health()
    os.makedirs(SPOOL, mode=0o700, exist_ok=True)
    if os.path.exists(SOCK):
        os.unlink(SOCK)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCK); os.chmod(SOCK, 0o666); srv.listen(64)
    def stop(_sig, _frame):
        with registry_lock:
            run = active
        if run is not None:
            run.cancel()
            if not run.reap():
                raise RuntimeError('owned reference model could not be reaped')
        srv.close()
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=handle, args=(conn,), daemon=True).start()
    finally:
        srv.close()


if __name__ == '__main__':
    sys.exit(main())
