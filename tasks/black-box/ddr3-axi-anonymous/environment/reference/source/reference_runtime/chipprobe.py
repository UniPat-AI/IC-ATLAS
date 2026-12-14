"""Public client for a hidden reference's pins, without prescribing a testbench."""
import json
import os
import socket

TIME_UNITS = {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000,
              'ms': 1000000000000, 's': 1000000000000000}


def time_fs(value, unit):
    if type(value) is not int or value < 0 or unit not in TIME_UNITS:
        raise ValueError('use a nonnegative integer and fs, ps, ns, us, ms or s')
    return value * TIME_UNITS[unit]


MAX_REQUEST_BYTES = 16 * 1024 * 1024


def _control(payload):
    data = json.dumps(payload).encode() + b'\n'
    if len(data) > MAX_REQUEST_BYTES:
        raise ValueError('request exceeds 16777216 bytes; split events into consecutive requests')
    return data


def request(**payload):
    """Convenience JSON API; the returned object occupies memory proportional to the response.
    Use request_file for large event replies, or consecutive bounded event requests on one session."""
    data = _control(payload)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
        connection.sendall(data)
        reply = bytearray()
        while not reply.endswith(b'\n'):
            chunk = connection.recv(65536)
            if not chunk:
                raise RuntimeError('reference connection closed')
            reply.extend(chunk)
    result = json.loads(reply)
    if not result.get('ok'):
        raise ValueError(result.get('error', 'reference query failed'))
    return result


def request_file(output, **payload):
    """Stream one complete JSON response to a file with a 64 KiB receive buffer.
    On interruption the partial file remains and an error is raised; no result is invented."""
    data = _control(payload)
    prefix, last, received = b'', b'', 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection, open(output, 'wb') as sink:
        connection.connect(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
        connection.sendall(data)
        while True:
            block = connection.recv(65536)
            if not block:
                raise RuntimeError('reference connection closed during response; partial file retained')
            sink.write(block)
            received += len(block)
            if len(prefix) < 1024:
                prefix += block[:1024 - len(prefix)]
            last = block[-1:]
            if last == b'\n':
                break
    if prefix.startswith(b'{"ok": false'):
        raise ValueError(json.loads(prefix).get('error', 'reference query failed'))
    return received


def cancel(token):
    """Cancel a listed session/run and reclaim only its owned model."""
    return request(op='cancel', token=token)


def sessions():
    """The open pin sessions: [{session, opened_seconds_ago, idle_seconds, time_fs}]."""
    return request(op='sessions')['sessions']


def close_all():
    """Close every open pin session (batch runs are not affected); returns how many were closed."""
    return request(op='close_all')['closed']


class Reference:
    def __init__(self,initial_pins=None):
        if not isinstance(initial_pins,dict):
            raise ValueError('Reference(initial_pins) needs a dict giving every public input a 0/1 value')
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


# Batch runs: replay a whole stimulus on a fresh reference model in the grading row timing.
RUN_REPLY_TIMEOUT = None


class RunError(RuntimeError):
    """A batch run failed; `rows` holds what arrived before the failure (a list, or a count for run_file)."""

    def __init__(self, status, rows):
        super().__init__(status.get('error', 'batch run failed'))
        self.status = status
        self.rows = rows


def row_pins(interface):
    """(stimulus input pins, output pins) in row order: every input except clk, then every output."""
    return [name for name in interface['inputs'] if name != 'clk'], list(interface['outputs'])


def encode_row(pins, interface):
    """Stimulus row: unsigned integers; four-state input fields also accepts a full-width 01xz string. Missing pins are 0."""
    inputs = row_pins(interface)[0]
    unknown = set(pins) - set(inputs)
    if unknown:
        raise ValueError('not stimulus inputs: ' + ', '.join(sorted(unknown)) +
                         ('' if 'clk' not in unknown else ' (the run drives clk itself)'))
    values = []
    for name in inputs:
        value = pins.get(name, 0)
        width = interface['inputs'][name]
        if (name in interface['four_state_inputs']):
            if type(value) is int and 0 <= value < 1 << width:
                value = format(value, '0%db' % width)
            elif type(value) is str and len(value) == width and not set(value.lower())-set('01xz'):
                value = value.lower()
            else:
                raise ValueError('%s needs a width-fitting integer or full-width 01xz string' % name)
        elif type(value) is not int or not 0 <= value < 1 << width:
            raise ValueError('%s must be an integer that fits %d bits' % (name, width))
        values.append(str(value) if name in interface['four_state_inputs'] else format(value,'x'))
    return ' '.join(values)


def decode_row(row, kind, interface):
    """{pin: value} from a row; kind 'inputs' gives integers except four-state input fields binary strings; outputs are binary strings."""
    names = row_pins(interface)[0 if kind == 'inputs' else 1]
    fields = row.split()
    if len(fields) != len(names):
        raise ValueError('a %s row has %d values, not %d' % (kind[:-1], len(names), len(fields)))
    if kind == 'inputs':
        return {name: (word.lower() if (name in interface['four_state_inputs']) else int(word,16)) for name, word in zip(names, fields)}
    return dict(zip(names, fields))


def run(rows):
    """Replay stimulus rows (strings); return the output row sampled for each of them."""
    rows = list(rows)
    received = []
    try:
        _run(len(rows), (row.encode('ascii') + b'\n' for row in rows), received.append)
    except RunError as error:
        error.rows = received
        raise
    return received


def run_file(stimulus, output):
    """Stream a stimulus file and sampled output file; neither complete file is loaded into RAM."""
    count, last = 0, b''
    with open(stimulus, 'rb') as source:
        for block in iter(lambda: source.read(65536), b''):
            count += block.count(b'\n')
            last = block[-1:]
    if last and last != b'\n':
        count += 1
    def chunks(source):
        yield from iter(lambda: source.read(65536), b'')
        if last and last != b'\n':
            yield b'\n'
    with open(stimulus, 'rb') as source, open(output, 'w') as sink:
        return _run(count, chunks(source), lambda row: sink.write(row + '\n'), raw_chunks=True)


def run_stream(count, rows, deliver):
    """Replay a declared count of iterator rows and call deliver per sample, without storing all rows."""
    return _run(count, (row.encode('ascii') + b'\n' for row in rows), deliver)


def _run(count, lines, deliver, raw_chunks=False):
    if type(count) is not int or count < 1:
        raise ValueError('row count must be a positive integer')
    received = 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(RUN_REPLY_TIMEOUT)
        connection.connect(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
        try:
            connection.sendall(_control(dict(op='run', rows=count)))
            for line in lines:
                block = line if raw_chunks or line.endswith(b'\n') else line + b'\n'
                for offset in range(0, len(block), 65536):
                    connection.sendall(block[offset:offset + 65536])
        except OSError as error:
            send_error = error  # the service may have refused the run; its status line says why
        else:
            send_error = None
        with connection.makefile('rb') as replies:
            for line in replies:
                if line.startswith(b'{'):
                    status = json.loads(line)
                    if not status.get('ok'):
                        raise RunError(status, received)
                    if status.get('rows') != received:
                        raise RunError(dict(ok=False, error='row count mismatch in batch run reply'), received)
                    return received
                deliver(line.rstrip(b'\n').decode('ascii'))
                received += 1
    raise RunError(dict(ok=False, error='reference connection closed during the batch run' +
                        ('' if send_error is None else ': ' + str(send_error))), received)


def write_vcd(path, input_rows, output_rows, interface):
    """VCD of a batch run in grading row timing (1 ps units): row r drives clk low and its inputs at
    10000*r, outputs are sampled at 10000*r+4000 and clk rises at 10000*r+5000.
    Output values are sampled observations held until the next observation; internal transitions are not recorded."""
    inputs, outputs = row_pins(interface)
    widths = dict(interface['inputs'], **interface['outputs'])
    names = ['clk'] + inputs + outputs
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
    rows = 0
    with open(path, 'w') as vcd:
        vcd.write('$timescale 1ps $end\n$scope module dut $end\n')
        for name in names:
            vcd.write('$var wire %d %s %s $end\n' % (widths[name], codes[name], name))
        vcd.write('$upscope $end\n$enddefinitions $end\n')

        def change(name, bits):
            if last.get(name) != bits:
                last[name] = bits
                vcd.write(('%s%s\n' % (bits, codes[name])) if widths[name] == 1 else ('b%s %s\n' % (bits, codes[name])))
        for rows, (stimulus, sample) in enumerate(zip(input_rows, output_rows), 1):
            row = rows - 1
            vcd.write('#%d\n' % (10000 * row))
            change('clk', '0')
            for name, value in decode_row(stimulus, 'inputs', interface).items():
                change(name, value if (name in interface['four_state_inputs']) else format(value, '0%db' % widths[name]))
            vcd.write('#%d\n' % (10000 * row + 4000))
            for name, bits in decode_row(sample, 'outputs', interface).items():
                change(name, bits)
            vcd.write('#%d\n' % (10000 * row + 5000))
            change('clk', '1')
        vcd.write('#%d\n' % (10000 * rows))
        change('clk', '0')
