"""Public client for a hidden reference's pins, without prescribing a testbench."""
import gzip
import io
import tempfile
import json
import os
import socket
import time

TIME_UNITS = {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000,
              'ms': 1000000000000, 's': 1000000000000000}
REQUEST_LIMIT = 16 * 1024**2
RUN_SOCKET_TIMEOUT = None


def time_fs(value, unit):
    if type(value) is not int or value < 0 or unit not in TIME_UNITS:
        raise ValueError('use a nonnegative integer and fs, ps, ns, us, ms or s')
    return value * TIME_UNITS[unit]


def socket_path():
    return os.environ.get('ORACLE_SOCK','/run/oracle/oracle.sock')


def request(**payload):
    """Convenience JSON API; returned event samples are materialized by this caller."""
    data = json.dumps(payload).encode()
    if len(data) + 1 > REQUEST_LIMIT:
        raise ValueError('request exceeds %d bytes including newline' % REQUEST_LIMIT)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
        connection.settimeout(None)
        connection.connect(socket_path())
        connection.sendall(data+b'\n')
        with connection.makefile('rb') as reply:
            result = json.load(reply)
    if not result.get('ok'):
        raise ValueError(result.get('error','reference query failed'))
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
    """Open sessions of this task's reference: token, opened_at, idle_sec, time_fs."""
    return request(op='sessions')['sessions']


def close_all():
    """Close every open session (for example after a script lost its tokens); returns the count."""
    return request(op='close_all')['closed']


# Batch runs ---------------------------------------------------------------
#
# A stimulus is a sequence of rows. "D TIME_FS W1 W2 ..." advances to TIME_FS and
# drives every input (one binary word per input, in interface input order);
# "R TIME_FS" advances to TIME_FS and samples every output. The run answers each
# read row with "R TIME_FS O1 O2 ..." (one binary word per output, in interface
# output order; an undefined reference bit would be printed as x).

class RunError(RuntimeError):
    """A batch run failed; `status` is the service status and `rows` the output rows received before it."""

    def __init__(self, status, rows):
        super().__init__(status.get('error', 'batch run failed'))
        self.status = status
        self.rows = rows


def _word(pin, value, width):
    if type(value) is int and 0 <= value < 1 << width:
        return format(value, '0%db' % width)
    if isinstance(value, str) and len(value) == width and not set(value) - {'0', '1'}:
        return value
    raise ValueError('%s must be an integer or a %d-digit binary string that fits %d bits' % (pin, width, width))


def encode_drive(time, pins, interface):
    """A drive row from a complete {input: int or binary string} mapping."""
    inputs = interface['inputs']
    missing, unknown = set(inputs) - set(pins), set(pins) - set(inputs)
    if missing or unknown:
        raise ValueError('a drive row needs exactly every input; missing %s, unknown %s'
                         % (sorted(missing), sorted(unknown)))
    if type(time) is not int or time < 0:
        raise ValueError('time must be a nonnegative integer of femtoseconds')
    return 'D %d %s' % (time, ' '.join(_word(pin, pins[pin], width) for pin, width in inputs.items()))


def encode_read(time):
    if type(time) is not int or time < 0:
        raise ValueError('time must be a nonnegative integer of femtoseconds')
    return 'R %d' % time


def decode_row(row, interface):
    """(op, time_fs, {pin: int, or a binary string when it contains x}) for a D or R row."""
    fields = row.split()
    if not fields or fields[0] not in ('D', 'R'):
        raise ValueError('not a D or R row')
    pins = interface['inputs' if fields[0] == 'D' else 'outputs']
    if len(fields) == 2:
        return fields[0], int(fields[1]), {}
    if len(fields) != 2 + len(pins):
        raise ValueError('row does not match the interface')
    values = {}
    for (pin, width), word in zip(pins.items(), fields[2:]):
        if len(word) != width:
            raise ValueError('%s must have %d digits' % (pin, width))
        values[pin] = int(word, 2) if not set(word) - {'0', '1'} else word
    return fields[0], int(fields[1]), values


class Stimulus:
    """Build row input assignments and observations with the supplied period/sample/assignment offsets. The selected input field starts at 0, is assigned 1 at rise_fs and 0 at the next period start. drive/set/cycle retain their existing row API."""

    def __init__(self, interface, initial, period_fs=10000000, sample_fs=4000000, rise_fs=5000000,
                 clock='clk'):
        if set(initial) != set(interface['inputs']):
            raise ValueError('initial values are required for exactly every input')
        self.interface, self.clock = interface, clock
        self.period, self.sample, self.rise = period_fs, sample_fs, rise_fs
        self.pins = dict(initial, **{clock: 0})
        self.time = 0
        self.rows = [encode_drive(0, self.pins, interface)]
        self.mergeable = False

    def drive(self, **pins):
        """Append one drive row at the current period start (rows at one time apply in order)."""
        self.pins.update(pins)
        self.rows.append(encode_drive(self.time, self.pins, self.interface))
        self.mergeable = False
        return self

    def set(self, **pins):
        """Change inputs at the start of the current period."""
        self.pins.update(pins)
        row = encode_drive(self.time, self.pins, self.interface)
        if self.mergeable:
            self.rows[-1] = row
        else:
            self.rows.append(row)
        return self

    def cycle(self, count=1, **pins):
        """Apply `pins` at the start of this period, then complete `count` periods."""
        if pins:
            self.set(**pins)
        for _ in range(count):
            start = self.time
            self.rows.append(encode_read(start + self.sample))
            self.pins[self.clock] = 1
            self.rows.append(encode_drive(start + self.rise, self.pins, self.interface))
            self.time = start + self.period
            self.pins[self.clock] = 0
            self.rows.append(encode_drive(self.time, self.pins, self.interface))
            self.mergeable = True
        return self

    def lines(self):
        return [row + '\n' for row in self.rows]


def _prepare_rows(lines, spool):
    count = 0
    for line in lines:
        data = line if isinstance(line, bytes) else line.encode('ascii')
        if len(data) + (not data.endswith(b'\n')) > REQUEST_LIMIT:
            raise ValueError('one stimulus row exceeds %d bytes including newline' % REQUEST_LIMIT)
        if b'\n' in data.rstrip(b'\n'):
            raise ValueError('each stimulus item must contain one row')
        if not data.endswith(b'\n'):
            data += b'\n'
        spool.write(data)
        count += 1
    if not count:
        raise ValueError('a stimulus must contain at least one row')
    spool.seek(0)
    return count


def _send_rows(connection, count, stream):
    connection.sendall(json.dumps(dict(op='run', rows=count)).encode() + b'\n')
    while block := stream.read(65536):
        connection.sendall(block)


def _run_once(count, stream, deliver):
    received = 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(None)
        connection.connect(socket_path())
        sent_error = None
        try:
            stream.seek(0)
            _send_rows(connection, count, stream)
        except OSError as error:
            sent_error = error
        with connection.makefile('rb') as replies:
            for line in replies:
                if line.startswith(b'{'):
                    status = json.loads(line)
                    if not status.get('ok'):
                        raise RunError(status, received)
                    return status
                deliver(line)
                received += 1
    raise RunError(dict(ok=False, error='reference connection closed during the batch run' +
                        ('' if sent_error is None else ': ' + str(sent_error))), received)


def run_lines(lines, deliver, wait=0):
    """Spool an iterable to private disk, then stream outputs to deliver(bytes).

    No cumulative row/byte/time limit. An explicitly requested positive wait only
    controls retries after busy rejection; it does not limit the admitted run."""
    if not isinstance(wait, (int, float)) or wait < 0:
        raise ValueError('wait must be nonnegative')
    with tempfile.TemporaryFile(prefix='probe-input-') as spool:
        count = _prepare_rows(lines, spool)
        deadline = time.monotonic() + wait
        while True:
            try:
                return _run_once(count, spool, deliver)
            except RunError as error:
                if not error.status.get('busy') or time.monotonic() >= deadline:
                    raise
            time.sleep(1)


def run(rows, wait=0):
    """Convenience API: return all sampled rows in a list (memory grows with output)."""
    received = []
    try:
        run_lines(rows, lambda line: received.append(line.decode('ascii').rstrip('\n')), wait)
    except RunError as error:
        error.rows = received
        raise
    return received


def source_lines(path):
    """Stream plain/gzip files or stdin. The whole file is never read into RAM."""
    import contextlib
    import sys
    owner = contextlib.nullcontext(sys.stdin.buffer) if path == '-' else open(path, 'rb')
    with owner as raw:
        # read(2) waits for the complete magic even when stdin arrives one byte at a time.
        prefix = raw.read(2)
        class PrefixReader(io.RawIOBase):
            def __init__(self):
                self.prefix = prefix
            def readable(self):
                return True
            def readinto(self, target):
                if self.prefix:
                    count = min(len(target),len(self.prefix))
                    target[:count],self.prefix = self.prefix[:count],self.prefix[count:]
                    return count
                chunk = raw.read1(len(target)) if hasattr(raw,'read1') else raw.read(len(target))
                target[:len(chunk)] = chunk
                return len(chunk)
        buffered = io.BufferedReader(PrefixReader(),buffer_size=65536)
        compressed = prefix == b'\x1f\x8b'
        stream = gzip.GzipFile(fileobj=buffered) if compressed else buffered
        try:
            skipping_comment = False
            while True:
                line = stream.readline(REQUEST_LIMIT + 2)
                if not line:
                    break
                complete = line.endswith(b'\n')
                if skipping_comment or line.lstrip().startswith(b'#'):
                    skipping_comment = not complete
                    continue
                if len(line) + (not complete) > REQUEST_LIMIT:
                    raise ValueError('one stimulus line exceeds %d bytes including newline' % REQUEST_LIMIT)
                yield line
        finally:
            if compressed:
                stream.close()


def stimulus_lines(path):
    """Stream nonempty, noncomment native rows; use source_lines for JSONL conversion."""
    for line in source_lines(path):
        if line.strip() and not line.lstrip().startswith(b'#'):
            yield line.rstrip(b'\r\n')


def run_file(stimulus, output, wait=0):
    with open(output, 'wb') as sink:
        return run_lines(stimulus_lines(stimulus), sink.write, wait)


def runs():
    return request(op='runs')['runs']


def cancel(token):
    return request(op='cancel', run=token)


def write_vcd(path, stimulus_rows, output_rows, interface):
    """Stream one run's ordered top-port observations to a 1 fs VCD; no resimulation."""
    widths = dict(interface['inputs'], **interface['outputs'])
    codes = {}
    for index, name in enumerate(widths):
        code = ''
        while True:
            code += chr(33 + index % 94)
            index //= 94
            if not index:
                break
        codes[name] = code
    observed = iter(output_rows)
    exhausted = False
    last, previous, current = {}, 0, None
    with open(path, 'w') as vcd:
        vcd.write('$timescale 1fs $end\n$scope module dut $end\n')
        for name, width in widths.items():
            vcd.write('$var wire %d %s %s $end\n' % (width, codes[name], name))
        vcd.write('$upscope $end\n$enddefinitions $end\n')
        for row in stimulus_rows:
            op, stamp, values = decode_row(row.decode() if isinstance(row,bytes) else row,interface)
            if stamp < previous:
                raise ValueError('VCD stimulus times must not decrease')
            previous = stamp
            if op == 'R':
                if exhausted:
                    continue
                sampled = next(observed,None)
                if sampled is None:
                    exhausted = True
                    continue
                sample_op,sample_stamp,values = decode_row(sampled.decode() if isinstance(sampled,bytes) else sampled,interface)
                if sample_op != 'R' or sample_stamp != stamp:
                    raise ValueError('VCD outputs must match the original read rows in order')
            if stamp != current:
                current = stamp
                vcd.write('#%d\n'%stamp)
            for name,value in values.items():
                text = value if isinstance(value,str) else format(value,'0%db'%widths[name])
                if last.get(name) != text:
                    last[name] = text
                    vcd.write('%s%s\n'%(text,codes[name]) if widths[name]==1 else 'b%s %s\n'%(text,codes[name]))
        if next(observed,None) is not None:
            raise ValueError('VCD contains outputs without corresponding read rows')
