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


def request(**payload):
    encoded = _control_bytes(payload)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(None)
        connection.connect(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
        connection.sendall(encoded)
        data = bytearray()
        while not data.endswith(b'\n'):
            chunk = connection.recv(65536)
            if not chunk:
                raise RuntimeError('reference connection closed')
            data.extend(chunk)
    result = json.loads(data)
    if not result.get('ok'):
        raise ValueError(result.get('error', 'reference query failed'))
    return result


class Reference:
    def __init__(self,initial_pins):
        # Every public input needs an explicit fitting integer or full-width 0/1/x/z string.
        self.interface=request(op='info')['interface']
        self.session=request(op='open',initial_pins=initial_pins)['session']

    def _request(self,op,**payload):
        if self.session is None:raise ValueError('reference session is closed')
        return request(op=op,session=self.session,**payload)
    def set(self,**pins):return self._request('drive',pins=pins)
    def advance(self,value,unit='ps'):
        return self._request('advance',fs=time_fs(value,unit))
    def read(self):return self._request('read')
    def iter_events(self,events):return iter_events(self.session,events)
    def cancel(self):
        result=self._request('cancel');self.session=None;return result
    def close(self):
        if self.session is not None:
            self._request('close');self.session=None
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()


def sessions():
    """List open sessions and pending cleanup, including tokens and time/status fields.
    Use it to find sessions whose token was lost, for example after a script was killed."""
    return request(op='sessions')['sessions']


def close_all():
    """Close sessions and retry pending cleanup; active batch runs continue. Returns the closed count."""
    return request(op='close_all')['closed']



# Batch transport: a fresh model and two sampled output records for each input row.
CLOCK = 'clk'
HOST = ('rst','input0','input1','input4','input3','input2')
RUN_SOCKET_TIMEOUT = None
MAX_REQUEST_BYTES = 16777216
_INTERFACE = None

class RunError(RuntimeError):
    def __init__(self, status, rows):
        super().__init__(status.get('error','batch run failed'))
        self.status, self.rows = status, rows

def interface():
    global _INTERFACE
    if _INTERFACE is None:
        _INTERFACE = request(op='info')['interface']
    return _INTERFACE

def row_inputs(schema=None):
    return ['host40']

def row_outputs(schema=None):
    return list((schema or interface())['outputs'])

def _word(value,width,unknown=True):
    if type(value) is int and 0<=value<1<<width:
        return format(value,'0%db'%width)
    if isinstance(value,str):
        value=value.lower()
        if len(value)==width and not(set(value)-set('01xz' if unknown else '01')):
            return value
    raise ValueError('value must fit its width as an integer or full-width bit string')

def encode_row(pins,schema=None):
    schema=schema or interface()
    if not isinstance(pins,dict) or set(pins)!={'host'}:
        raise ValueError('row object must contain exactly host')
    if not isinstance(pins['host'],dict) or set(pins['host'])!=set(HOST):
        raise ValueError('all row fields must be explicit')
    host=''.join(_word(pins['host'][p],schema['inputs'][p],False) for p in HOST)
    return format(int(host,2),'010x')

def decode_row(row,kind='outputs',schema=None):
    schema=schema or interface();fields=row.split()
    if kind=='inputs':
        if len(fields)!=1 or len(fields[0])!=10 or set(fields[0].lower())-set('0123456789abcdef'):
            raise ValueError('input row must be exactly one host40 hex word')
        bits=format(int(fields[0],16),'040b');host={};offset=0
        for p in HOST:
            width=schema['inputs'][p];host[p]=int(bits[offset:offset+width],2);offset+=width
        return {'host':host}
    if kind!='outputs' or len(fields)!=1+len(schema['outputs']) or fields[0] not in ('L','H'):
        raise ValueError('output row must contain L/H and every full-width output word')
    values={}
    for (p,width),value in zip(schema['outputs'].items(),fields[1:]):
        bits=_word(value,width);values[p]=bits if set(bits)&set('xz') else int(bits,2)
    return {'phase':fields[0],'outputs':values}

def stimulus_rows(lines,schema=None):
    schema=schema or interface()
    for number,line in enumerate(lines,1):
        line=line.strip()
        if not line or line.startswith('#'):
            continue
        try:
            values=json.loads(line) if line.startswith('{') else decode_row(line,'inputs',schema)
            yield encode_row(values,schema)
        except (ValueError,TypeError,KeyError) as error:
            raise ValueError('stimulus line %d: %s'%(number,error)) from None

def _control_bytes(payload):
    value = bytearray()
    for chunk in json.JSONEncoder(ensure_ascii=True, allow_nan=False, separators=(',', ':')).iterencode(payload):
        encoded = chunk.encode('ascii')
        if len(value) + len(encoded) + 1 > MAX_REQUEST_BYTES:
            raise ValueError('control request exceeds 16777216 bytes')
        value.extend(encoded)
    value.extend(b'\n')
    return value


def _iter_run_lines(count, lines):
    import threading
    state = {'rows': 0, 'error': None}
    stopped = threading.Event()
    received = 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(None)
        connection.connect(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
        connection.sendall(_control_bytes({'op': 'run', 'rows': count}))
        def send_input():
            try:
                for line in lines:
                    if stopped.is_set():
                        return
                    if isinstance(line, str):
                        line = line.encode('ascii')
                    if not line.endswith(b'\n'):
                        line += b'\n'
                    state['rows'] += 1
                    connection.sendall(line)
            except BaseException as error:
                state['error'] = error
            finally:
                try:
                    connection.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
        sender = threading.Thread(target=send_input, daemon=True)
        sender.start()
        try:
            with connection.makefile('rb') as stream:
                while True:
                    line = stream.readline(MAX_REQUEST_BYTES + 1)
                    if not line:
                        break
                    if len(line) > MAX_REQUEST_BYTES or not line.endswith(b'\n'):
                        raise RunError({'ok': False, 'error': 'malformed response record'}, received)
                    if line.startswith(b'{'):
                        status = json.loads(line)
                        if not status.get('ok'):
                            raise RunError(status, received)
                        if state['error'] is not None:
                            raise RunError({'ok': False, 'error': str(state['error'])}, received)
                        if status.get('rows') != state['rows'] or status.get('samples') != received or received != 2 * state['rows']:
                            raise RunError({'ok': False, 'error': 'batch sample count mismatch'}, received)
                        if count is not None and state['rows'] != count:
                            raise RunError({'ok': False, 'error': 'declared input count mismatch'}, received)
                        return
                    if not line.startswith(b'L ' if received % 2 == 0 else b'H '):
                        raise RunError({'ok': False, 'error': 'malformed response phase'}, received)
                    received += 1
                    yield line[:-1].decode('ascii')
            message = 'reference connection closed during batch run'
            if state['error'] is not None:
                message += ': ' + str(state['error'])
            raise RunError({'ok': False, 'error': message}, received)
        finally:
            stopped.set()
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            # A user-supplied iterator can itself block. Its daemon producer
            # never owns a reference chip; closing the socket cancels the run.
            sender.join(timeout=10)


def iter_run(rows):
    """Yield sampled output rows; inputs and outputs are transferred together."""
    def encoded():
        for row in rows:
            yield row if isinstance(row, (str, bytes)) else encode_row(row)
    yield from _iter_run_lines(None, encoded())


def run(rows):
    """Convenience list result; returned rows use memory proportional to output."""
    received = []
    try:
        received.extend(iter_run(rows))
    except RunError as error:
        error.rows = received
        raise
    return received


def run_file(stimulus, output):
    count = 0
    with open(stimulus) as source, open(output, 'w') as sink:
        for row in iter_run(stimulus_rows(bounded_lines(source))):
            sink.write(row + '\n')
            count += 1
    return count


def _run(count, lines, deliver):
    received = 0
    for row in _iter_run_lines(count, lines):
        deliver(row)
        received += 1
    return received


def bounded_lines(source):
    """Stream normalized bulk records; padding/comments have no byte quota."""
    from stream_records import normalized_lines
    schema = interface()
    width = max(64, *schema['inputs'].values())
    yield from normalized_lines(source,
        max_plain=10,
        max_string=width, max_members=max(3, len(schema['inputs'])),
        max_number=len(str((1 << width) - 1)) + 1)


def _event_batches(events):
    batch, size = [], 128
    eager = isinstance(events, (list, tuple))
    for event in events:
        encoded = json.dumps(event, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode('ascii')
        if len(encoded) + 128 > MAX_REQUEST_BYTES:
            raise ValueError('control request exceeds 16777216 bytes')
        if batch and size + len(encoded) + 1 > 1 << 20:
            yield batch
            batch, size = [], 128
        if not eager:
            yield [event]
            continue
        batch.append(event)
        size += len(encoded) + 1
    if batch:
        yield batch


def iter_events(session, events):
    """Stream ordered segments on one existing model; never reopen it."""
    for batch in _event_batches(events):
        count = 0
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(None)
            connection.connect(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
            connection.sendall(_control_bytes({'op': 'events_stream', 'session': session, 'events': batch}))
            with connection.makefile('rb') as stream:
                while True:
                    line = stream.readline(MAX_REQUEST_BYTES + 1)
                    if not line:
                        raise RunError({'ok': False, 'error': 'reference connection closed during events'}, count)
                    if len(line) > MAX_REQUEST_BYTES or not line.endswith(b'\n'):
                        raise RunError({'ok': False, 'error': 'malformed event response record'}, count)
                    value = json.loads(line)
                    if set(value) == {'sample'}:
                        count += 1
                        yield value['sample']
                    else:
                        if not value.get('ok') or value.get('events') != count or count != len(batch):
                            raise RunError(value, count)
                        break


def cancel(session):
    return request(op='cancel', session=session)


class PortVCD:
    """Incrementally write the existing sampled public-pin VCD encoding."""
    def __init__(self, path, schema=None):
        self.schema = schema or interface()
        self.widths = {**self.schema['inputs'], **self.schema['outputs']}
        self.codes = {name: 'v' + str(index) for index, name in enumerate(self.widths)}
        self.last = {}
        self.stream = open(path, 'w')
        self.stream.write('$timescale 1ns $end\n$scope module dut $end\n')
        for name, width in self.widths.items():
            self.stream.write('$var wire %d %s %s $end\n' % (width, self.codes[name], name))
        self.stream.write('$upscope $end\n$enddefinitions $end\n')

    def _changes(self, values):
        for name, value in values.items():
            bits = _word(value, self.widths[name])
            if self.last.get(name) != bits:
                self.stream.write((bits + self.codes[name] if len(bits) == 1 else 'b' + bits + ' ' + self.codes[name]) + '\n')
                self.last[name] = bits

    def row(self, number, input_row, low_row, high_row):
        data = decode_row(input_row, 'inputs', self.schema)
        low = decode_row(low_row, 'outputs', self.schema)
        high = decode_row(high_row, 'outputs', self.schema)
        if low['phase'] != 'L' or high['phase'] != 'H':
            raise ValueError('batch phase order mismatch')
        for time, values in [(number * 10, {CLOCK: 0, **data['host']}),
                (number * 10 + 4, low['outputs']), (number * 10 + 5, {CLOCK: 1}),
                (number * 10 + 7, high['outputs']), (number * 10 + 10, {CLOCK: 0})]:
            self.stream.write('#%d\n' % time)
            self._changes(values)

    def close(self):
        self.stream.close()


def write_vcd(path, input_rows, output_rows, schema=None):
    writer = PortVCD(path, schema)
    samples = iter(output_rows)
    try:
        for number, row in enumerate(input_rows):
            writer.row(number, row, next(samples), next(samples))
    finally:
        writer.close()
