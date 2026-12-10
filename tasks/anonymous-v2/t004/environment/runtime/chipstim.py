"""Encode public pin rows, replay them, and decode sampled pin values."""
import json
import os
import re
import socket
import io
import threading
import uuid

SOCKET = os.environ.get("PROBE_SOCKET", "/run/oracle/probe.sock")
MAX_CONTROL = 16777216
INPUTS = ('rst', 'input1', 'input0')
OUTPUTS = ('output0', 'output1', 'output2', 'sram0_raddr_pre', 'sram0_waddr_pre', 'sram0_wdata_pre', 'sram0_we_pre', 'sram0_re_pre', 'sram1_raddr_pre', 'sram1_waddr_pre', 'sram1_wdata_pre', 'sram1_we_pre', 'sram1_re_pre', 'sram2_raddr_pre', 'sram2_waddr_pre', 'sram2_wdata_pre', 'sram2_we_pre', 'sram2_re_pre', 'sram3_raddr_pre', 'sram3_waddr_pre', 'sram3_wdata_pre', 'sram3_we_pre', 'sram3_re_pre', 'sram0_raddr_post', 'sram0_waddr_post', 'sram0_wdata_post', 'sram0_we_post', 'sram0_re_post', 'sram1_raddr_post', 'sram1_waddr_post', 'sram1_wdata_post', 'sram1_we_post', 'sram1_re_post', 'sram2_raddr_post', 'sram2_waddr_post', 'sram2_wdata_post', 'sram2_we_post', 'sram2_re_post', 'sram3_raddr_post', 'sram3_waddr_post', 'sram3_wdata_post', 'sram3_we_post', 'sram3_re_post', 'sram0_rdata', 'sram1_rdata', 'sram2_rdata', 'sram3_rdata')
WIDTHS = (8, 1, 1, 8, 8, 8, 1, 1, 8, 8, 8, 1, 1, 8, 8, 8, 1, 1, 8, 8, 8, 1, 1, 8, 8, 8, 1, 1, 8, 8, 8, 1, 1, 8, 8, 8, 1, 1, 8, 8, 8, 1, 1, 8, 8, 8, 8)
STIM_LINE = re.compile(r"^[01] [01] [0-9a-fA-F]{2}$")

def encode_line(**values):
    """Encode one row from exactly the input field names in OBSERVE.md (rst, input1, input0)."""
    if set(values) != set(INPUTS):
        raise ValueError("all row fields must be supplied exactly once")
    r,c,b = (values[n] for n in INPUTS)
    if type(r) is not int or r not in (0,1) or type(c) is not int or c not in (0,1) or type(b) is not int or not 0<=b<=255:
        raise ValueError("invalid pin value")
    return " ".join((str(r),str(c),format(b,"02x")))

def _value(bits):
    return int(bits, 2) if set(bits) <= {"0", "1"} else bits


def decode_line(line):
    """Decode every public sampled pin field; retain x/z as bit strings."""
    fields=line.lower().split()
    if len(fields)!=len(WIDTHS) or any(len(v)!=w or set(v)-set("01xz") for v,w in zip(fields,WIDTHS)):
        raise ValueError("invalid trace fields")
    return {n:_value(v) for n,v in zip(OUTPUTS,fields)}


def _lines(stimulus):
    stream = io.StringIO(stimulus) if isinstance(stimulus, str) else stimulus
    for n, row in enumerate(stream, 1):
        line = row.rstrip('\r\n') if isinstance(row, str) else encode_line(**row)
        if not STIM_LINE.fullmatch(line):
            raise ValueError('stimulus line %d has invalid pin fields' % n)
        yield line


def _control(request):
    body = json.dumps(request, separators=(',', ':')).encode()
    if len(body) + 1 > MAX_CONTROL:
        raise ValueError('control request exceeds 16777216 bytes')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.connect(SOCKET)
        sock.sendall(body + b'\n')
        with sock.makefile('rb') as stream:
            return json.loads(stream.readline(MAX_CONTROL + 2))


def info():
    """Return the public interface and limits; no operation deadline."""
    return _control({'op': 'info'})


def list_runs():
    """List the task's live run, including a recoverable cancellation id."""
    return _control({'op': 'list'})


def cancel(run_id):
    """Cancel one listed run; the slot stays occupied until its process is reaped."""
    return _control({'op': 'cancel', 'id': run_id})


def iter_run(stimulus, vcd=None):
    """Yield trace rows from one fresh model while sending an iterable of inputs.

    Input pauses preserve this model's state and simulated time. Exhaustion ends
    the batch. Closing the iterator, a broken connection or Ctrl-C cancels it.
    VCD is streamed to disk after the final trace row. No operation/idle deadline.
    """
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sender = None
    errors = []
    count = [0]
    complete = False
    token = uuid.uuid4().hex
    try:
        sock.connect(SOCKET)
        sock.sendall((json.dumps({'op': 'run', 'rows': None, 'vcd': bool(vcd), 'id': token}) + '\n').encode())
        def send():
            try:
                block = bytearray()
                for line in _lines(stimulus):
                    block.extend(line.encode('ascii') + b'\n')
                    count[0] += 1
                    # One row is flushed promptly, preserving interactive pauses.
                    sock.sendall(block)
                    block.clear()
                if count[0] == 0:
                    raise ValueError('stimulus must contain at least one row')
                sock.shutdown(socket.SHUT_WR)
            except BaseException as e:
                errors.append(e)
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        sender = threading.Thread(target=send, daemon=True)
        sender.start()
        with sock.makefile('rb') as stream:
            returned = 0
            while True:
                raw = stream.readline(4096)
                if not raw.endswith(b'\n'):
                    if errors and isinstance(errors[0], ValueError):
                        raise errors[0]
                    raise RuntimeError('connection closed before the run finished')
                if raw.startswith(b'{'):
                    status = json.loads(raw)
                    break
                line = raw.decode('ascii').rstrip('\n')
                decode_line(line)
                returned += 1
                yield line
            if not status.get('ok'):
                raise RuntimeError(status.get('error', 'reference simulation failed'))
            sender.join()
            if errors:
                raise errors[0]
            if returned != count[0] or status.get('rows') != returned:
                raise RuntimeError('trace and stimulus row counts differ')
            size = status.get('vcd_bytes', 0)
            if type(size) is not int or size < 0 or (size and not vcd):
                raise RuntimeError('invalid waveform response')
            if vcd:
                part = os.fspath(vcd) + '.part'
                with open(part, 'wb') as target:
                    left = size
                    while left:
                        chunk = stream.read(min(left, 65536))
                        if not chunk:
                            raise RuntimeError('connection closed during the VCD transfer')
                        target.write(chunk)
                        left -= len(chunk)
                os.replace(part, vcd)
            if stream.read(1):
                raise RuntimeError('unexpected bytes after waveform response')
            complete = True
    finally:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        sock.close()
        if sender is not None and not complete:
            # Cancellation cleanup only. A user-supplied generator may itself be
            # paused in user code; it cannot hold the reference model alive.
            sender.join(timeout=1)


def run(stimulus, vcd=None):
    """Small-request convenience: return a list. Output memory grows with rows.

    Use iter_run or stream_file for bounded-memory long replay.
    """
    return list(iter_run(stimulus, vcd=vcd))


def stream_file(stimulus_path, output_path, vcd=None, decode=False):
    """Replay a file with bounded buffers, write its trace, and return row count."""
    part = os.fspath(output_path) + '.part'
    count = 0
    with open(stimulus_path) as source, open(part, 'w') as target:
        for line in iter_run(source, vcd=vcd):
            target.write((json.dumps(decode_line(line)) if decode else line) + '\n')
            count += 1
    os.replace(part, output_path)
    return count


def run_file(stimulus_path, output_path=None, vcd=None):
    """Compatible list-returning helper; input is streamed, trace list uses RAM.

    For long files use stream_file, which does not retain returned rows.
    """
    with open(stimulus_path) as source:
        trace = run(source, vcd=vcd)
    if output_path:
        part = os.fspath(output_path) + '.part'
        with open(part, 'w') as target:
            for line in trace:
                target.write(line + '\n')
        os.replace(part, output_path)
    return trace


def read_trace(path):
    """Convenience list of sampled pin-field tuples; memory grows with rows."""
    with open(path) as stream:
        return [tuple(line.split()) for line in stream]


def iter_decode_trace(lines):
    """Decode an iterable or a trace path lazily."""
    if isinstance(lines, (str, os.PathLike)):
        with open(lines) as stream:
            for line in stream:
                yield decode_line(line)
    else:
        for line in lines:
            yield decode_line(line)


def decode_trace(lines):
    """List-returning decoding convenience; use iter_decode_trace for streams."""
    return list(iter_decode_trace(lines))
