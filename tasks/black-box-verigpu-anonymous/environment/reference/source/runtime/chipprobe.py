"""Public client for a hidden reference's pins, without prescribing a testbench.

Sessions (Reference, request) drive pins and advance time freely. Batch runs (run, run_file) replay a whole
stimulus file in the grading cycle timing on a fresh reference model and return its sample lines.
"""
import json
import io
import os
import socket
import tempfile

TIME_UNITS = {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000,
              'ms': 1000000000000, 's': 1000000000000000}
MAX_REQUEST_BYTES = 16 * 1024 * 1024


def time_fs(value, unit):
    if type(value) is not int or value < 0 or unit not in TIME_UNITS:
        raise ValueError('use a nonnegative integer and fs, ps, ns, us, ms or s')
    return value * TIME_UNITS[unit]


def socket_path():
    return os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock')


def request(**payload):
    # Validate the complete control message before sending any operation.
    with tempfile.SpooledTemporaryFile(max_size=65536) as encoded:
        size = 1
        for part in json.JSONEncoder().iterencode(payload):
            block = part.encode()
            size += len(block)
            if size > MAX_REQUEST_BYTES:
                raise ValueError('control request exceeds 16 MiB; split events across the same session')
            encoded.write(block)
        encoded.write(b'\n')
        encoded.seek(0)
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
            connection.connect(socket_path())
            while block := encoded.read(65536):
                connection.sendall(block)
            with connection.makefile('rb') as response:
                result = json.load(response)
    if not result.get('ok'):raise ValueError(result.get('error','reference query failed'))
    return result


class Reference:
    def __init__(self,initial_pins=None):
        info=request(op='info')
        self.interface=info['interface']
        payload={'mode':'event'} if 'event' in info.get('simulation_modes',[]) else {}
        if initial_pins is not None:payload['initial_pins']=initial_pins
        self.session=request(op='open',**payload)['session']

    def _request(self,op,**payload):
        if self.session is None:raise ValueError('reference session is closed')
        return request(op=op,session=self.session,**payload)
    def set(self,**pins):return self._request('drive',pins=pins)
    def advance(self,value,unit='ps'):
        return self._request('advance',fs=time_fs(value,unit))
    def read(self):return self._request('read')
    def events(self,events):return self._request('events',events=events)
    def close(self):
        if self.session is not None:
            self._request('close');self.session=None
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()


def sessions():
    """Open sessions of this task (token, simulated time, age, idle time), for recovering lost tokens."""
    return request(op='sessions')['sessions']


def close_all():
    """Request cleanup for open sessions and pending failed runs; return the count requested."""
    return request(op='close_all')['closing']


# Batch input encoding and reference output formatting only.
OUTPUT_FIELDS = ('output0', 'output1', 'output2', 'output3', 'output4', 'output5', 'output6', 'output7', 'output8', 'output9', 'output10', 'output11', 'output12', 'output13')
HEX_FIELDS = frozenset(('output1', 'output3', 'output4', 'output7', 'output8', 'output9', 'output12', 'output13'))
ROW_FIELDS = ('rst', 'input0', 'input1', 'input2_L', 'input3_L', 'input2_H', 'input3_H')
RUN_SOCKET_TIMEOUT = None


class RunError(RuntimeError):
    """A failed batch run, with the received status and partial sample bytes."""
    def __init__(self, status, output=b''):
        super().__init__(status.get('error', 'batch run failed'))
        self.status, self.output = status, output


def encode_cycle(rst, input0=0, input1=0, input2_L=0, input3_L=0, input2_H=0, input3_H=0):
    values = (rst, input0, input1, input2_L, input3_L, input2_H, input3_H)
    for index, (name, value) in enumerate(zip(ROW_FIELDS, values)):
        limit = 1 if index == 0 else 0xffffffff
        if type(value) is not int or not 0 <= value <= limit:
            raise ValueError('%s must be an integer from 0 to %d' % (name, limit))
    return '%d %08x %08x %08x %08x %08x %08x\n' % values


def decode_sample(line):
    fields = line.split()
    if len(fields) != 16 or fields[1] not in ('L', 'H'):
        raise ValueError('not a sample line: %r' % line)
    cycle = int(fields[0], 10)
    if cycle < 0:
        raise ValueError('negative sample row')
    result = dict(cycle=cycle, phase=fields[1])
    for name, text in zip(OUTPUT_FIELDS, fields[2:]):
        if set(text.lower()) & set('xz'):
            import re
            if not re.fullmatch(r'[0-9a-fxz]{8}' if name in HEX_FIELDS else r'[01xz]', text.lower()):
                raise ValueError('invalid four-state sample field: ' + name)
            result[name] = text.lower()
            continue
        value = int(text, 16 if name in HEX_FIELDS else 10)
        if not 0 <= value <= (0xffffffff if name in HEX_FIELDS else 1):
            raise ValueError('sample field exceeds port width: ' + name)
        result[name] = value
    return result


class _PinRows:
    """Seven bounded integers per row; whitespace, zero padding and comments stream."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.fields = []
        self.count = 0
        self.bad = False
        self.first = True
        self.comment = False
        self.non_cr = False
        self.in_token = False

    def token_byte(self, byte):
        if not self.in_token:
            self.in_token = True
            self.position = self.digits = self.value = 0
            self.negative = self.prefixed = self.token_bad = False
        if self.position == 0 and byte in (43, 45):
            self.negative = byte == 45
        elif (self.count > 0 and self.digits == 1 and self.value == 0
              and not self.prefixed and not self.token_bad and byte in (88, 120)):
            self.prefixed = True
            self.digits = 0
        else:
            digit = byte - 48 if 48 <= byte <= 57 else byte - 55 if 65 <= byte <= 70 else byte - 87 if 97 <= byte <= 102 else -1
            radix = 10 if self.count == 0 else 16
            if not 0 <= digit < radix:
                self.token_bad = True
            elif not self.token_bad:
                self.value = self.value * radix + digit
                if self.value > (1 if self.count == 0 else 0xffffffff):
                    self.token_bad = True
                    self.value = 0
            self.digits += 1
        self.position += 1

    def end_token(self):
        if not self.in_token:
            return
        self.bad |= self.token_bad or not self.digits or (self.negative and self.value != 0)
        if self.count < 7:
            self.fields.append(self.value)
        self.count += 1
        self.in_token = False

    def end_row(self):
        self.end_token()
        row = None
        if not self.comment and self.non_cr:
            if self.count > 7:
                raise ValueError('extra cycle field')
            if self.count != 7 or self.bad:
                raise ValueError('invalid binary input cycle')
            row = tuple(self.fields)
        self.reset()
        return row

    def feed(self, block):
        if isinstance(block, str):
            block = block.encode('ascii')
        index = 0
        while index < len(block):
            if self.comment:
                ends = [v for v in (block.find(b'\n', index), block.find(b'\r', index)) if v >= 0]
                if not ends:
                    return
                index = min(ends)
            byte = block[index]
            index += 1
            if byte in (10, 13):
                row = self.end_row()
                if row is not None:
                    yield row
                continue
            if self.first and byte == 35:
                self.comment = True
            self.first = False
            self.non_cr |= byte != 13
            if self.comment:
                continue
            if byte in (9, 11, 12, 13, 28, 29, 30, 31, 32):
                self.end_token()
            else:
                self.token_byte(byte)


def iter_stimulus_rows(source):
    """Read bounded chunks, including arbitrarily long comments and zero padding."""
    decoder = _PinRows()
    chunks = iter(lambda: source.read(65536), b'') if hasattr(source, 'read') else iter(source)
    for block in chunks:
        if not block:
            break
        yield from decoder.feed(block)
    row = decoder.end_row()
    if row is not None:
        yield row


def stimulus_rows(data):
    return list(iter_stimulus_rows(io.BytesIO(data)))


def run_stream(source, size, deliver):
    """Stream a known-length stimulus and sample blocks; deliver must consume each block."""
    if type(size) is not int or size < 0:
        raise ValueError('size must be a nonnegative integer')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(RUN_SOCKET_TIMEOUT)
        connection.connect(socket_path())
        sent_error = None
        try:
            connection.sendall(json.dumps(dict(op='run', bytes=size)).encode() + b'\n')
            remaining = size
            while remaining:
                block = source.read(min(65536, remaining))
                if not block:
                    raise RunError(dict(ok=False, error='stimulus ended before its declared size'))
                connection.sendall(block)
                remaining -= len(block)
        except OSError as error:
            sent_error = error  # the service may have refused the run; its status line explains why
        pending = b''
        while True:
            block = connection.recv(1 << 20)
            if not block:
                break
            pending += block
            cut = pending.rfind(b'\n') + 1
            if not cut:
                continue
            lines, pending = pending[:cut], pending[cut:]
            # Sample lines start with a digit; the final status line is a JSON object.
            if lines.startswith(b'{'):
                start = 0
            else:
                start = lines.find(b'\n{') + 1
                if not start:
                    deliver(lines)
                    continue
                deliver(lines[:start])
            status = json.loads(lines[start:].split(b'\n', 1)[0])
            if not status.get('ok'):
                raise RunError(status)
            return status
    raise RunError(dict(ok=False, error='reference connection closed during the batch run' +
                        ('' if sent_error is None else ': ' + str(sent_error))))


def run(stimulus):
    """Replay stimulus (bytes or str) on a fresh reference model; return the sample bytes."""
    data = stimulus.encode('ascii') if isinstance(stimulus, str) else bytes(stimulus)
    output = bytearray()
    try:
        run_stream(io.BytesIO(data), len(data), output.extend)
    except RunError as error:
        error.output = bytes(output)
        raise
    return bytes(output)


def run_file(stimulus, output):
    """Replay the stimulus file `stimulus`, writing the sample bytes to the file `output`; returns the status."""
    with open(stimulus, 'rb') as source, open(output, 'wb') as sink:
        return run_stream(source, os.fstat(source.fileno()).st_size, sink.write)


def write_vcd(path, stimulus, samples):
    """Batch input schedule and sampled reference outputs, held between observations (1 ns units)."""
    data = stimulus if isinstance(stimulus, bytes) else stimulus.encode('ascii')
    raw = samples if isinstance(samples, bytes) else samples.encode('ascii')
    return write_vcd_stream(path, io.BytesIO(data), io.BytesIO(raw))


def write_vcd_stream(path, stimulus, samples):
    """Convert input and sample file streams, with one row/sample of lookahead."""
    rows = iter(iter_stimulus_rows(stimulus))
    def observations():
        for index, line in enumerate(samples):
            if isinstance(line, bytes):
                line = line.decode('ascii')
            sample = decode_sample(line)
            if sample['cycle'] != index // 2 or sample['phase'] != ('L' if index % 2 == 0 else 'H'):
                raise ValueError('sample order does not follow the batch schedule')
            yield sample
    observed = iter(observations())
    widths = dict(clk=1, rst=1, input0=32, input1=32, input2=32, input3=32)
    widths.update({name: 32 if name in HEX_FIELDS else 1 for name in OUTPUT_FIELDS})
    codes = {name: chr(33 + index) for index, name in enumerate(widths)}
    last = {}
    with open(path, 'w') as vcd:
        vcd.write('$timescale 1ns $end\n$scope module dut $end\n')
        for name, width in widths.items():
            vcd.write('$var wire %d %s %s $end\n' % (width, codes[name], name))
        vcd.write('$upscope $end\n$enddefinitions $end\n')
        def change(name, value):
            if last.get(name) != value:
                last[name] = value
                if isinstance(value, str):
                    bits = value if widths[name] == 1 else ''.join(
                        digit * 4 if digit in 'xz' else format(int(digit, 16), '04b') for digit in value)
                    vcd.write(('%s%s\n' % (bits, codes[name])) if widths[name] == 1
                              else ('b%s %s\n' % (bits, codes[name])))
                else:
                    vcd.write(('%d%s\n' % (value, codes[name])) if widths[name] == 1
                              else ('b%s %s\n' % (format(value, 'b'), codes[name])))
        low = next(observed, None)
        row = next(rows, None) if low is not None else None
        cycle = 0
        while low is not None:
            if row is None:
                raise ValueError('more samples than stimulus rows')
            rst, cmd, data, low0, low1, high0, high1 = row
            vcd.write('#%d\n' % (10 * cycle))
            for name, value in zip(('clk', 'rst', 'input0', 'input1', 'input2', 'input3'),
                                   (0, rst, cmd, data, low0, low1)):
                change(name, value)
            vcd.write('#%d\n' % (10 * cycle + 4))
            for name in OUTPUT_FIELDS:
                change(name, low[name])
            high = next(observed, None)
            if high is None:
                break
            vcd.write('#%d\n' % (10 * cycle + 5)); change('clk', 1)
            vcd.write('#%d\n' % (10 * cycle + 6))
            change('input2', high0); change('input3', high1)
            vcd.write('#%d\n' % (10 * cycle + 7))
            for name in OUTPUT_FIELDS:
                change(name, high[name])
            low = next(observed, None)
            row = next(rows, None)
            if low is not None or row is None:
                vcd.write('#%d\n' % (10 * cycle + 10)); change('clk', 0)
            cycle += 1
