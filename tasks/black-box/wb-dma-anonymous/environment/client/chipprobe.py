"""Public client for a hidden reference's pins, without prescribing a testbench."""
import json
import os
import socket
import tempfile
import threading

MAX_REQUEST_BYTES = 16777216
BLOCK_BYTES = 65536

TIME_UNITS = {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000,
              'ms': 1000000000000, 's': 1000000000000000}


def time_fs(value, unit):
    if type(value) is not int or value < 0 or unit not in TIME_UNITS:
        raise ValueError('use a nonnegative integer and fs, ps, ns, us, ms or s')
    return value * TIME_UNITS[unit]


def _send_control(connection, payload):
    # Encode to disk before connecting/changing a model, so oversize controls
    # cannot partially execute. Large stimulus files use the separate stream.
    with tempfile.TemporaryFile(mode='w+b') as control:
        size=1
        for part in json.JSONEncoder(separators=(',',':')).iterencode(payload):
            block=part.encode('utf-8');size+=len(block)
            if size>MAX_REQUEST_BYTES:raise ValueError('request line exceeds 16777216 bytes')
            control.write(block)
        control.write(b'\n');control.seek(0)
        while block:=control.read(BLOCK_BYTES):connection.sendall(block)


def request_file(output, **payload):
    """Stream a raw JSON reply to a file. Large successful replies are not loaded
    into memory; small server error replies raise ValueError after being saved."""
    with tempfile.TemporaryFile(mode='w+b') as control:
        # Validate the complete single control before opening a connection.
        size=1
        for part in json.JSONEncoder(separators=(',',':')).iterencode(payload):
            block=part.encode('utf-8');size+=len(block)
            if size>MAX_REQUEST_BYTES:raise ValueError('request line exceeds 16777216 bytes')
            control.write(block)
        control.write(b'\n');control.seek(0)
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
            connection.connect(os.environ.get('ORACLE_SOCK','/run/oracle/oracle.sock'))
            while block:=control.read(BLOCK_BYTES):connection.sendall(block)
            close_sink=not hasattr(output,'write')
            sink=open(output,'wb') if close_sink else output
            prefix=bytearray();last=b'';received=0
            try:
                while block:=connection.recv(BLOCK_BYTES):
                    sink.write(block);received+=len(block);last=block[-1:]
                    if len(prefix)<16384:prefix.extend(block[:16384-len(prefix)])
                if last!=b'\n':raise RuntimeError('reference connection closed before a complete reply')
                if received<=len(prefix):
                    result=json.loads(prefix)
                    if not result.get('ok'):raise ValueError(result.get('error','reference query failed'))
                return received
            finally:
                if close_sink:sink.close()


def request(**payload):
    """Convenience API: the returned object uses memory proportional to its reply.
    Use request_file for large events responses, and run_file for batch files."""
    with tempfile.TemporaryFile(mode='w+b') as reply:
        request_file(reply,**payload);reply.seek(0);result=json.load(reply)
    if not result.get('ok'):raise ValueError(result.get('error','reference query failed'))
    return result


class Reference:
    def __init__(self,initial_pins=None):
        self.interface=request(op='info')['interface']
        payload={} if initial_pins is None else {'initial_pins':initial_pins}
        self.session=request(op='open',**payload)['session']

    def _request(self,op,**payload):
        if self.session is None:raise ValueError('reference session is closed')
        return request(op=op,session=self.session,**payload)
    def set(self,**pins):return self._request('drive',pins=pins)
    def advance(self,value,unit='ps'):
        return self._request('advance',fs=time_fs(value,unit))
    def read(self):return self._request('read')
    def close(self):
        if self.session is not None:
            self._request('close');self.session=None
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()


# Batch runs: replay a whole stimulus on a fresh reference model in the grading row timing.
RUN_SOCKET_TIMEOUT = None


class RunError(RuntimeError):
    """A batch run failed; `rows` holds the output rows (list, or a count for run_file) received first."""

    def __init__(self, status, rows):
        super().__init__(status.get('error', 'batch run failed'))
        self.status = status
        self.rows = rows


def row_pins(interface):
    """(row input pins, row output pins): every input except clk, every output, in interface order."""
    return [n for n in interface['inputs'] if n != 'clk'], list(interface['outputs'])


def encode_row(pins, interface):
    """Stimulus row (all non-clock inputs in interface order, decimal) from {pin: int or 0/1 binary string}; pins not given are 0."""
    inputs = row_pins(interface)[0]
    unknown = set(pins) - set(inputs)
    if unknown:
        raise ValueError('not row input pins (clk is driven by the row timing): ' + ', '.join(sorted(unknown)))
    values = []
    for name in inputs:
        width = interface['inputs'][name]
        value = pins.get(name, 0)
        if isinstance(value, str) and len(value) == width and not set(value) - {'0', '1'}:
            value = int(value, 2)
        if type(value) is not int or not 0 <= value < 1 << width:
            raise ValueError('%s must be an integer below 2**%d or a %d-digit 0/1 string' % (name, width, width))
        values.append(str(value))
    return ' '.join(values)


def decode_row(row, kind, interface):
    """{pin: value} from a row: kind 'inputs' gives integers, kind 'outputs' gives binary strings (x = unknown)."""
    inputs, outputs = row_pins(interface)
    fields = row.split()
    names = inputs if kind == 'inputs' else outputs
    if len(fields) != len(names):
        raise ValueError('row must have %d fields: %s' % (len(names), ' '.join(names)))
    if kind == 'inputs':
        return dict(zip(names, (int(f) for f in fields)))
    for name, field in zip(names, fields):
        if len(field) != interface['outputs'][name] or set(field) - set('01x'):
            raise ValueError('invalid %s field: %r' % (name, field))
    return dict(zip(names, fields))


def run(rows):
    """Replay stimulus rows (decimal field strings); return the output row sampled in each of them."""
    rows = list(rows)
    received = []
    try:
        _run(len(rows), (row.encode('ascii') + b'\n' for row in rows), received.append)
    except RunError as error:
        error.rows = received
        raise
    return received


def run_file(stimulus, output):
    """Replay the rows of file `stimulus`; write the output rows to file `output`; return the row count."""
    with open(stimulus, 'rb') as source:
        count = sum(1 for _ in source)
    with open(stimulus, 'rb') as source, open(output, 'w') as sink:
        return _run(count, source, lambda row: sink.write(row + '\n'))


def _run(count, lines, deliver):
    received=0
    if type(count) is not int or count<1:raise ValueError('rows must be a positive integer')
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
        connection.connect(os.environ.get('ORACLE_SOCK','/run/oracle/oracle.sock'))
        _send_control(connection,dict(op='run',rows=count))
        errors=[];stopped=threading.Event()
        def upload():
            try:
                for line in lines:
                    if stopped.is_set():break
                    connection.sendall(line if line.endswith(b'\n') else line+b'\n')
            except OSError as error:errors.append(error)
            except BaseException as error:
                errors.append(error)
                try:connection.shutdown(socket.SHUT_RDWR)
                except OSError:pass
        worker=threading.Thread(target=upload,daemon=True);worker.start()
        try:
            with connection.makefile('rb') as replies:
                while line:=replies.readline(4096):
                    if not line.endswith(b'\n'):raise RuntimeError('invalid oversized reply row')
                    if line.startswith(b'{'):
                        status=json.loads(line)
                        if not status.get('ok'):raise RunError(status,received)
                        if status.get('rows')!=count or received!=count or errors:
                            raise RunError(dict(ok=False,error='batch transport row count or upload failure'),received)
                        return received
                    deliver(line.rstrip(b'\n').decode('ascii'));received+=1
                    if received>count:raise RuntimeError('reference produced extra rows')
        finally:
            stopped.set()
            try:connection.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            worker.join(timeout=5)  # explicit close wakes its blocked socket write
            if worker.is_alive():raise RuntimeError('batch upload cancellation incomplete')
    raise RunError(dict(ok=False,error='reference connection closed during the batch run'),received)


def write_vcd(path, input_rows, output_rows, interface):
    """VCD of a batch run (1 ns units): row r drives clk low and its inputs at 10*r, its outputs are shown as
    sampled at 10*r+4, clk rises at 10*r+5."""
    inputs, outputs = row_pins(interface)
    names = ['clk'] + inputs + outputs
    widths = dict(interface['inputs'], **interface['outputs'])
    codes = {name: chr(33 + index) for index, name in enumerate(names)}
    last = {}
    with open(path, 'w') as vcd:
        vcd.write('$timescale 1ns $end\n$scope module dut $end\n')
        for name in names:
            vcd.write('$var wire %d %s %s $end\n' % (widths[name], codes[name], name))
        vcd.write('$upscope $end\n$enddefinitions $end\n')

        def change(name, bits):
            if last.get(name) != bits:
                last[name] = bits
                vcd.write('%s%s\n' % (bits, codes[name]) if len(bits) == 1 else 'b%s %s\n' % (bits, codes[name]))
        for row, (stimulus, sample) in enumerate(zip(input_rows, output_rows)):
            vcd.write('#%d\n' % (10 * row))
            change('clk', '0')
            for name, value in decode_row(stimulus, 'inputs', interface).items():
                change(name, format(value, '0%db' % widths[name]))
            vcd.write('#%d\n' % (10 * row + 4))
            for name, bits in decode_row(sample, 'outputs', interface).items():
                change(name, bits)
            vcd.write('#%d\n' % (10 * row + 5))
            change('clk', '1')
