"""Public client for a hidden reference's pins, without prescribing a testbench."""
import json
import os
import socket
import io
import re
import tempfile

TIME_UNITS = {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000,
              'ms': 1000000000000, 's': 1000000000000000}
REQUEST_LIMIT = 16 * 1024 * 1024


def _control(payload):
    encoded = json.dumps(payload).encode()
    if len(encoded) + 1 > REQUEST_LIMIT:
        raise ValueError('control request exceeds 16777216 bytes')
    return encoded + b'\n'


def time_fs(value, unit):
    if type(value) is not int or value < 0 or unit not in TIME_UNITS:
        raise ValueError('use a nonnegative integer and fs, ps, ns, us, ms or s')
    return value * TIME_UNITS[unit]


def _socket_path():
    return os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock')


def request(**payload):
    """Return a decoded response; this convenience API retains the complete response in memory."""
    sink = io.BytesIO()
    request_to_file(sink, **payload)
    result = json.loads(sink.getvalue())
    if not result.get('ok'):
        error = ValueError(result.get('error', 'reference query failed'))
        error.response = result
        raise error
    return result


def request_to_file(output, **payload):
    """Stream the raw JSON response to a binary file/path; return its byte count.

    The response's `ok` field remains in that file, including errors. Multiple
    control requests can continue the same session without a cumulative cap.
    """
    control = _control(payload)
    owned = isinstance(output, (str, bytes, os.PathLike))
    sink = open(output, 'wb') if owned else output
    count = 0
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
            connection.connect(_socket_path())
            connection.sendall(control)
            while True:
                chunk = connection.recv(65536)
                if not chunk:
                    raise RuntimeError('reference connection closed')
                sink.write(chunk)
                count += len(chunk)
                if chunk.endswith(b'\n'):
                    return count
    finally:
        if owned:
            sink.close()


class Reference:
    def __init__(self,initial_pins):
        if not isinstance(initial_pins,dict):raise ValueError('initial_pins must give every public input an integer or exact-width 01xz value')
        self.interface=request(op='info')['interface']
        self.session=request(op='open',initial_pins=initial_pins)['session']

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


def sessions():
    """Open sessions of this task's reference: [{'session', 'idle_seconds', 'time_fs'}, ...]."""
    return request(op='sessions')['sessions']


def close_all():
    """Close every open session; returns how many were closed."""
    return request(op='close_all')['closed']


# Batch runs: replay whole stimulus files on a fresh reference model in the grading row timing.

class RunError(RuntimeError):
    """A batch run failed; `rows` holds the output rows that arrived before the failure."""

    def __init__(self, status, rows):
        super().__init__(status.get('error', 'batch run failed'))
        self.status = status
        self.rows = rows


def row_pins(interface):
    """(row inputs, row outputs): every input except clk, and every output, in interface order."""
    return [name for name in interface['inputs'] if name != 'clk'], list(interface['outputs'])


# Every row input field is hexadecimal; no input field is binary.
BINARY_ROW_FIELDS = ()


def row_fields(interface):
    """(field, width, sample_ns) of one batch output row, in row order: every output pin sampled at 4 ns except the
    SRAM read data, then every SRAM pin (sram<k>_*) sampled again at 9 ns under the name '<pin>@9ns'."""
    outputs = interface['outputs']
    early = [(name, width, 4) for name, width in outputs.items() if not re.fullmatch(r'sram[0-9]+_rdata', name)]
    late = [(name + '@9ns', width, 9) for name, width in outputs.items() if re.fullmatch(r'sram[0-9]+_[a-z]+', name)]
    return early + late


def _bits(name, value, width):
    if type(value) is int and 0 <= value < 1 << width:
        return value
    if isinstance(value,str) and len(value)==width and not set(value)-set('01xz'):
        return value if set(value)&set('xz') else int(value,2)
    raise ValueError('%s must fit %d bits or be an exact-width 01xz string'%(name,width))


def encode_row(pins, interface, previous=None):
    inputs=row_pins(interface)[0]
    if set(pins)-set(inputs):raise ValueError('only row input pins may be supplied')
    values=[]
    for name in inputs:
        width=interface['inputs'][name];value=_bits(name,pins.get(name,(previous or {}).get(name,0)),width)
        if name in BINARY_ROW_FIELDS:
            values.append(value if isinstance(value,str)else format(value,'0%db'%width))
        else:
            if isinstance(value,str):raise ValueError('hexadecimal row field requires 0/1 bits: '+name)
            values.append(format(value,'0%dx'%((width+3)//4)))
    return ' '.join(values)


def decode_inputs(row, interface):
    inputs=row_pins(interface)[0];fields=row.split()
    if len(fields)!=len(inputs):raise ValueError('wrong typed input field count')
    values={}
    for name,field in zip(inputs,fields):
        width=interface['inputs'][name]
        if name in BINARY_ROW_FIELDS:
            if len(field)!=width or set(field)-set('01xz'):raise ValueError('invalid exact-width binary field: '+name)
            values[name]=_bits(name,field,width)
        else:
            if len(field)!=(width+3)//4 or set(field)-set('0123456789abcdef'):raise ValueError('invalid exact-width hexadecimal field: '+name)
            values[name]=_bits(name,int(field,16),width)
    return values


def decode_row(row, interface):
    """{field: binary string, MSB first, 'x' where undefined} from an output row (fields as in row_fields)."""
    layout = row_fields(interface)
    fields = row.split()
    if len(fields) != len(layout):
        raise ValueError('an output row has %d fields' % len(layout))
    values = {}
    for (name, width, _), field in zip(layout, fields):
        if len(field) != width or set(field) - {'0', '1', 'x', 'z'}:
            raise ValueError('%s: invalid output bits %r' % (name, field))
        values[name] = field
    return values


def run(rows):
    """Replay an iterable; retain and return all output rows. Use run_stream/run_file for bounded memory."""
    received = []
    try:
        run_stream(rows, received.append)
    except RunError as error:
        error.rows = received
        raise
    return received


class _IterableSource:
    def __init__(self, rows):
        def chunks():
            for row in rows:
                if isinstance(row, bytes):
                    row = row.decode('utf-8')
                if not isinstance(row, str):
                    raise ValueError('input rows must be strings or bytes')
                yield row
                if not row.endswith('\n'):
                    yield '\n'
        self.chunks = iter(chunks())
        self.chunk, self.offset = '', 0

    def read(self, size):
        parts, left = [], size
        while left:
            if self.offset == len(self.chunk):
                self.chunk, self.offset = next(self.chunks, None), 0
                if self.chunk is None:
                    self.chunk = ''
                    break
                if not self.chunk:
                    continue
            part = self.chunk[self.offset:self.offset + left]
            parts.append(part)
            self.offset += len(part)
            left -= len(part)
        return ''.join(parts)


def _run_source(source, deliver, interface=None):
    from row_stream import stimulus_rows
    interface = interface or request(op='info')['interface']
    with tempfile.TemporaryFile(mode='w+t') as canonical:
        count = 0
        for row in stimulus_rows(source, interface):
            canonical.write(row + '\n')
            count += 1
        canonical.seek(0)
        return _run(count, (line.encode('ascii') for line in canonical), deliver)


def run_stream(rows, deliver):
    """Normalize an input iterable to disk, then deliver rows without retaining the batch."""
    return _run_source(_IterableSource(rows), deliver)


def run_file(stimulus, output, interface=None):
    """Normalize a typed/JSONL file to disk, write output rows to a file, and return their count."""
    with open(stimulus) as source, open(output, 'w') as sink:
        return _run_source(source, lambda row: sink.write(row + '\n'), interface)


def _run(count, lines, deliver):
    if type(count) is not int or count < 1:
        raise ValueError('rows must be a positive integer')
    received = 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect(_socket_path())
        try:
            connection.sendall(_control(dict(op='run', rows=count)))
            batch, size = [], 0
            for line in lines:
                batch.append(line if line.endswith(b'\n') else line + b'\n')
                size += len(batch[-1])
                if size >= 1 << 20:
                    connection.sendall(b''.join(batch))
                    batch, size = [], 0
            connection.sendall(b''.join(batch))
        except OSError as error:
            sent_error = error  # the service may have refused the rows; its status line explains why
        else:
            sent_error = None
        with connection.makefile('rb') as replies:
            for line in replies:
                if line.startswith(b'{'):
                    status = json.loads(line)
                    if not status.get('ok'):
                        raise RunError(status, received)
                    if received != count or status.get('rows') != received:
                        raise RunError(dict(ok=False, error='reference output row count changed'), received)
                    return received
                deliver(line.rstrip(b'\n').decode('ascii'))
                received += 1
    raise RunError(dict(ok=False, error='reference connection closed during the batch run' +
                        ('' if sent_error is None else ': ' + str(sent_error))), received)


def write_vcd(path, input_rows, output_rows, interface):
    """Pin observations of a batch run in row timing (1 ns units): row r drives clk low and its inputs at 10*r, its
    4 ns fields are shown at 10*r+4, clk rises at 10*r+5 and its 9 ns fields (the SRAM pins) are shown at 10*r+9."""
    inputs, outputs = row_pins(interface)
    names = ['clk'] + inputs + outputs
    widths = dict(interface['inputs'], **interface['outputs'])
    codes = {}
    for index, name in enumerate(names):
        code = ''
        while True:
            code += chr(33 + index % 94)
            index //= 94
            if not index:
                break
        codes[name] = code
    last = {}
    with open(path, 'w') as vcd:
        vcd.write('$timescale 1ns $end\n$scope module dut $end\n')
        for name in names:
            vcd.write('$var wire %d %s %s $end\n' % (widths[name], codes[name], name))
        vcd.write('$upscope $end\n$enddefinitions $end\n')

        def change(name, value):
            if last.get(name) != value:
                last[name] = value
                vcd.write('%s%s\n' % (value, codes[name]) if len(value) == 1 else 'b%s %s\n' % (value, codes[name]))
        row = -1
        for row, (stimulus, sample) in enumerate(zip(input_rows, output_rows)):
            vcd.write('#%d\n' % (10 * row))
            change('clk', '0')
            for name, value in decode_inputs(stimulus, interface).items():
                change(name,value if isinstance(value,str)else format(value, '0%db' % widths[name]))
            decoded = decode_row(sample, interface)
            vcd.write('#%d\n' % (10 * row + 4))
            for name, value in decoded.items():
                if not name.endswith('@9ns'):
                    change(name, value)
            vcd.write('#%d\n' % (10 * row + 5))
            change('clk', '1')
            vcd.write('#%d\n' % (10 * row + 9))
            for name, value in decoded.items():
                if name.endswith('@9ns'):
                    change(name[:-4], value)
        vcd.write('#%d\n' % (10 * (row + 1)))
        if row >= 0:
            change('clk', '0')
