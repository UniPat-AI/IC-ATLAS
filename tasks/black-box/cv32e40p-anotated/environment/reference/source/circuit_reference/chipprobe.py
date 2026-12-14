"""Public client for a hidden reference's pins, without prescribing a testbench.

Sessions: Reference(initial_pins=...) with set/advance/read/events/close; sessions() and close_all() recover
sessions whose token was lost. Batch runs: run() and run_file() replay a complete event stimulus on a fresh reference
in the grader's timing and return the sampled output lines; encode_drive/encode_read/row_events/decode_sample and
write_vcd build and read those lines. See /app/OBSERVE.md.
"""
import contextlib
import io
import json
import tempfile
import os
import socket
import time

TIME_UNITS = {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000,
              'ms': 1000000000000, 's': 1000000000000000}
ROW_FS = 10_000_000      # one scored row (clock period): 10 ns
SAMPLE_FS = 4_000_000    # outputs are sampled 4 ns into the row
RISE_FS = 5_000_000      # the clock rises 5 ns into the row
CLOCK = 'clk'


def time_fs(value, unit):
    if type(value) is not int or value < 0 or unit not in TIME_UNITS:
        raise ValueError('use a nonnegative integer and fs, ps, ns, us, ms or s')
    return value * TIME_UNITS[unit]


def _socket_path():
    return os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock')


MAX_CONTROL_REQUEST_BYTES = 16777216
STREAM_CHUNK_BYTES = 65536


def request(**payload):
    """One control request. The returned JSON value is a collecting convenience API."""
    encoded = json.dumps(payload).encode('ascii') + b'\n'
    if len(encoded) > MAX_CONTROL_REQUEST_BYTES:
        raise ValueError('control request exceeds 16777216 bytes; split events in the same session')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect(_socket_path())
        connection.sendall(encoded)
        with connection.makefile('rb') as reader:
            line = reader.readline()
    if not line:
        raise RuntimeError('reference connection closed')
    result = json.loads(line)
    if not result.get('ok'):
        raise ValueError(result.get('error', 'reference query failed'))
    return result


def cancel(run):
    return request(op='cancel', run=run)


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
    """Every open session: token, open_seconds, idle_seconds and current time_fs."""
    return request(op='sessions')['sessions']


def close_all():
    """Close every open session (for example after a script lost its tokens); returns how many were closed."""
    return request(op='close_all')['closed']


# --------------------------------------------------------------------------------------------- batch runs
_INTERFACE = None


def interface():
    """The public pin schema {'inputs': {pin: width}, 'outputs': {pin: width}}, in event field order."""
    global _INTERFACE
    if _INTERFACE is None:
        _INTERFACE = request(op='info')['interface']
    return _INTERFACE


def _bits(value, width, pin):
    if type(value) is int and 0 <= value < 1 << width:
        return format(value, '0%db' % width)
    if isinstance(value, str) and len(value) == width and not set(value) - set('01'):
        return value
    raise ValueError('%s must be an integer from 0 to 2**%d-1 or %d binary digits' % (pin, width, width))


def encode_drive(time_fs, pins, schema=None):
    """One `D <time_fs> <input bits...>` line; `pins` must give every input."""
    inputs = (schema or interface())['inputs']
    missing, extra = set(inputs) - set(pins), set(pins) - set(inputs)
    if missing or extra:
        raise ValueError('a D line drives every input; missing %s, unknown %s' % (sorted(missing), sorted(extra)))
    if type(time_fs) is not int or time_fs < 0:
        raise ValueError('time must be a nonnegative integer of femtoseconds')
    return 'D %d %s\n' % (time_fs, ' '.join(_bits(pins[pin], width, pin) for pin, width in inputs.items()))


def encode_read(time_fs):
    """One `R <time_fs>` line: sample every output at that time."""
    if type(time_fs) is not int or time_fs < 0:
        raise ValueError('time must be a nonnegative integer of femtoseconds')
    return 'R %d\n' % time_fs


def iter_row_events(rows, schema=None):
    """Event lines for the grader's row timing (see OBSERVE.md): row k starts at k*10 ns with clk low and that row's
    inputs, samples at +4 ns, raises clk at +5 ns; the next row first lowers clk (inputs unchanged), then applies
    its inputs at the same time; a final falling edge closes the last row. Row 0 must give every input except
    clk; later rows give only the inputs that change (the rest hold)."""
    inputs = (schema or interface())['inputs']
    current = None
    for index, row in enumerate(rows):
        if CLOCK in row:
            raise ValueError('rows must not drive %s; the row timing drives it' % CLOCK)
        if current is None:
            current = {CLOCK: 0, **row}
        else:
            unknown = set(row) - set(inputs)
            if unknown:
                raise ValueError('row %d drives unknown inputs %s' % (index, sorted(unknown)))
            start = index * ROW_FS
            yield encode_drive(start, {**current, CLOCK: 0}, {'inputs': inputs})
            current = {**current, CLOCK: 0, **row}
        start = index * ROW_FS
        yield encode_drive(start, current, {'inputs': inputs})
        yield encode_read(start + SAMPLE_FS)
        yield encode_drive(start + RISE_FS, {**current, CLOCK: 1}, {'inputs': inputs})
    if current is not None:
        yield encode_drive((index + 1) * ROW_FS, {**current, CLOCK: 0}, {'inputs': inputs})


def row_events(rows, schema=None):
    """Collecting convenience wrapper; iter_row_events yields the same records."""
    return list(iter_row_events(rows, schema))


def decode_sample(line, schema=None):
    """(time_fs, {output: int, or a bit string containing x where the reference is undefined})."""
    outputs = (schema or interface())['outputs']
    fields = (line.decode() if isinstance(line, bytes) else line).split()
    if len(fields) != 2 + len(outputs) or fields[0] != 'R':
        raise ValueError('not a sample line: %r' % line[:80])
    values = {}
    for (pin, width), bits in zip(outputs.items(), fields[2:]):
        values[pin] = int(bits, 2) if not set(bits) - set('01') else bits
    return int(fields[1]), values


class RunError(RuntimeError):
    """A batch run failed; .status is the service's status object and .samples the lines received before it."""

    def __init__(self, message, status=None, samples=None):
        super().__init__(message)
        self.status = status or {}
        self.samples = samples or []


def _iter_stimulus_lines(stimulus):
    if isinstance(stimulus, str):
        stimulus = io.StringIO(stimulus)
    elif isinstance(stimulus, (bytes, bytearray)):
        stimulus = io.BytesIO(stimulus)
    for line in stimulus:
        if isinstance(line, str):
            line = line.encode('ascii')
        if not isinstance(line, bytes):
            raise ValueError('stimulus must yield ASCII event lines')
        yield line if line.endswith(b'\n') else line + b'\n'


@contextlib.contextmanager
def prepared_stimulus(stimulus):
    """Count/spool records on disk; input iterators and files are never collected."""
    with tempfile.TemporaryFile(mode='w+b') as spool:
        lines = 0
        for record in _iter_stimulus_lines(stimulus):
            spool.write(record)
            lines += record.count(b'\n')
        if not lines:
            raise ValueError('empty stimulus')
        spool.seek(0)
        yield spool, lines


def run_stream(stimulus, wait=None, on_ready=None):
    """Yield output records without a replay, transfer or busy-wait deadline.

    wait=0 returns busy immediately. Other legacy wait values no longer impose
    a deadline. Closing the iterator or interrupting the caller closes its run
    connection and cancels that owned run. on_ready may retain its cancel token.
    """
    with prepared_stimulus(stimulus) as (source, lines):
        delay = .2
        while True:
            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            reader = None
            try:
                connection.connect(_socket_path())
                connection.sendall(json.dumps(dict(op='run', lines=lines)).encode() + b'\n')
                reader = connection.makefile('rb')
                first = json.loads(reader.readline() or b'{}')
                if first.get('busy') and wait != 0:
                    reader.close()
                    reader = None
                    connection.close()
                    time.sleep(delay)
                    delay = min(delay * 2, 5)
                    continue
                if not first.get('ready'):
                    raise RunError(first.get('error', 'reference refused the run'), first)
                if on_ready is not None:
                    on_ready(first['run'])
                source.seek(0)
                for chunk in iter(lambda: source.read(STREAM_CHUNK_BYTES), b''):
                    connection.sendall(chunk)
                for line in reader:
                    if line.startswith(b'R '):
                        yield line
                    else:
                        status = json.loads(line)
                        if not status.get('ok') or not status.get('done'):
                            raise RunError(status.get('error', 'reference run failed'), status)
                        return
                raise RunError('reference run connection closed before completion')
            finally:
                if reader is not None:
                    reader.close()
                connection.close()


def run(stimulus, wait=None):
    """Collect output strings; use run_stream for bounded-memory observations."""
    return [line.decode('ascii') for line in run_stream(stimulus, wait)]


def run_file(path, output=None, wait=None, *, collect=True):
    """Stream a file's input. collect=True returns the legacy list of outputs.

    Set collect=False with output to write observations using bounded buffers;
    then the return value is the number of returned samples.
    """
    samples = [] if collect else 0
    with open(path, 'rb') as source:
        destination = open(output, 'wb') if output is not None else None
        try:
            for line in run_stream(source, wait):
                if destination is not None:
                    destination.write(line)
                if collect:
                    samples.append(line.decode('ascii'))
                else:
                    samples += 1
        finally:
            if destination is not None:
                destination.close()
    return samples


def write_vcd(path, stimulus, samples, schema=None):
    """Stream the same run's top-level events; preserve same-time D/R order."""
    schema = schema or interface()
    pins = [('in', p, w) for p, w in schema['inputs'].items()] + [('out', p, w) for p, w in schema['outputs'].items()]
    codes = {}
    for index, (_, pin, _) in enumerate(pins):
        code, n = '', index
        while True:
            code += chr(33 + n % 94)
            n //= 94
            if not n:
                break
        codes[pin] = code
    observations = iter(samples)
    last, stamp_written = {}, None
    with open(path, 'w') as vcd, tempfile.TemporaryFile(mode='w+t') as pending:
        vcd.write('$timescale 1 fs $end\n$scope module reference $end\n')
        for kind, pin, width in pins:
            vcd.write('$var wire %d %s %s $end\n' % (width, codes[pin], pin))
        vcd.write('$upscope $end\n$enddefinitions $end\n')

        def changes(stamp, values):
            nonlocal stamp_written
            for pin, bits in values.items():
                if last.get(pin) == bits:
                    continue
                if stamp_written != stamp:
                    vcd.write('#%d\n' % stamp)
                    stamp_written = stamp
                last[pin] = bits
                vcd.write((bits + codes[pin] + '\n') if len(bits) == 1 else ('b%s %s\n' % (bits, codes[pin])))

        def flush_drives():
            pending.seek(0)
            for raw in pending:
                fields = raw.split()
                changes(int(fields[1]), dict(zip(schema['inputs'], fields[2:])))
            pending.seek(0)
            pending.truncate()

        incomplete = False
        for raw in _iter_stimulus_lines(stimulus):
            line = raw.decode('ascii')
            fields = line.split()
            if fields[0] == 'D':
                pending.write(line)
            elif fields[0] == 'R':
                try:
                    sample = next(observations)
                except StopIteration:
                    incomplete = True
                    break
                stamp, values = decode_sample(sample, schema)
                if stamp != int(fields[1]):
                    raise ValueError('sample time differs from its R event')
                flush_drives()
                changes(stamp, {pin: format(v, '0%db' % schema['outputs'][pin]) if type(v) is int else v
                                for pin, v in values.items()})
        if next(observations, None) is not None:
            raise ValueError('more samples than R events')
        if not incomplete:
            flush_drives()
