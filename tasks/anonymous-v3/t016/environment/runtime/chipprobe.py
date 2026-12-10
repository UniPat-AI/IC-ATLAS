"""Public pin client; use streamed files/events for large experiments."""
import contextlib
import hashlib
import io
import json
import os
import re
import socket
import tempfile
import time

from pin_transport import (CHUNK_BYTES, MAX_REQUEST_BYTES, pin_rows, stop_time,
                           write_pin_stimulus)

TIME_UNITS = {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000,
              'ms': 1000000000000, 's': 1000000000000000}


def time_fs(value, unit):
    if type(value) is not int or value < 0 or unit not in TIME_UNITS:
        raise ValueError('use a nonnegative integer and fs, ps, ns, us, ms or s')
    return value * TIME_UNITS[unit]


class ReferenceBusy(RuntimeError):
    pass


class ReferenceQueryError(ValueError):
    def __init__(self, response):
        self.response = response
        super().__init__(response.get('error', 'reference query failed'))


@contextlib.contextmanager
def _connection(payload):
    data = json.dumps(payload).encode() + b'\n'
    if len(data) > MAX_REQUEST_BYTES:
        raise ValueError('request exceeds 16777216 bytes; use segmented events or file upload')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(None)
        connection.connect(os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock'))
        connection.sendall(data)
        yield connection


def request(*, timeout_sec=None, **payload):
    """Convenience JSON result; large event results are materialized in caller RAM.

    The legacy timeout argument is accepted but does not impose an operation deadline.
    Prefer iter_events for a bounded-memory sample stream.
    """
    with _connection(payload) as connection, connection.makefile('rb') as stream:
        result = json.load(stream)
    if not result.get('ok'):
        raise ReferenceQueryError(result)
    return result


def list_sessions():
    return request(op='sessions')['sessions']


def list_runs():
    return request(op='runs')['runs']


def cancel(token):
    return request(op='cancel', token=token)


def _event_batch(session, events):
    with _connection(dict(op='events_stream', session=session, events=events)) as connection, \
            connection.makefile('rb') as stream:
        while True:
            line = stream.readline(MAX_REQUEST_BYTES + 1)
            if not line.endswith(b'\n') or len(line) > MAX_REQUEST_BYTES:
                raise RuntimeError('incomplete event-stream reply')
            item = json.loads(line)
            if set(item) == {'sample'}:
                yield item['sample']
            elif set(item) == {'done'}:
                if not item['done'].get('ok'):
                    raise ReferenceQueryError(item['done'])
                return
            else:
                raise RuntimeError('invalid event-stream reply')


def iter_events(session, events, chunk_bytes=CHUNK_BYTES):
    """Segment an event iterator, preserving one chip/time across every request."""
    if type(chunk_bytes) is not int or not 1024 <= chunk_bytes <= MAX_REQUEST_BYTES - 1024:
        raise ValueError('event segment must fit the single-request representation')
    batch, size = [], 128 + len(session)
    for event in events:
        encoded = json.dumps(event).encode()
        if len(encoded) + 128 + len(session) > MAX_REQUEST_BYTES:
            raise ValueError('event does not fit one control request')
        if batch and size + len(encoded) + 2 > chunk_bytes:
            yield from _event_batch(session, batch)
            batch, size = [], 128 + len(session)
        batch.append(event)
        size += len(encoded) + 2
    if batch:
        yield from _event_batch(session, batch)


class Reference:
    def __init__(self, initial_pins=None):
        self.interface = request(op='info')['interface']
        self.session = request(op='open', initial_pins=initial_pins)['session']

    def _request(self, op, **payload):
        if self.session is None:
            raise ValueError('reference session is closed')
        return request(op=op, session=self.session, **payload)

    def set(self, **pins): return self._request('drive', pins=pins)
    def advance(self, value, unit='ps'): return self._request('advance', fs=time_fs(value, unit))
    def read(self): return self._request('read')
    def events(self, events): return self._request('events', events=events)
    def iter_events(self, events, **options): return iter_events(self.session, events, **options)
    def close(self):
        if self.session is not None:
            self._request('close')
            self.session = None
    def __enter__(self): return self
    def __exit__(self, *exc):
        try:
            self.close()
        except Exception as error:
            if exc[1] is None:
                raise
            exc[1].add_note('reference cleanup failed: ' + str(error))


TRACE_PINS = ('output0', 'output1', 'output2', 'output3', 'output4', 'output5', 'output6',
              'output7', 'output8', 'inout0_en', 'inout0_out')
_TRACE_LINE = re.compile(r'([0-9]+) ([01]{11})')


@contextlib.contextmanager
def _source(stimulus):
    if isinstance(stimulus, str):
        with io.BytesIO(decode_stimulus(stimulus).encode('ascii')) as source:
            yield source
    elif hasattr(stimulus, 'read') and getattr(stimulus, 'seekable', lambda: False)():
        position = stimulus.tell()
        try:
            yield stimulus
        finally:
            stimulus.seek(position)
    elif hasattr(stimulus, 'read'):
        with tempfile.TemporaryFile(dir=os.environ.get('PROBE_SPOOL_DIR', '/tmp')) as source:
            while True:
                block = stimulus.read(CHUNK_BYTES)
                if not block:
                    break
                source.write(block.encode('ascii') if isinstance(block, str) else block)
            source.seek(0)
            yield source
    else:
        raise ValueError('stimulus must be text or a readable file stream')


def _write(sink, block):
    view = memoryview(block)
    while view:
        count = sink.write(view)
        if count is None:
            return
        if count <= 0:
            raise OSError('trace sink made no progress')
        view = view[count:]


def _run_once(source, sink, on_started=None):
    with _connection(dict(op='run', upload=True, trace=sink is not None)) as connection, \
            connection.makefile('rb') as stream:
        digest, received = hashlib.sha256(), 0
        header = stream.readline(MAX_REQUEST_BYTES + 1)
        if header.startswith(b'ready '):
            ready = json.loads(header[6:])
            if on_started is not None:
                on_started(ready['run'])
            while True:
                block = source.read(CHUNK_BYTES)
                if not block:
                    break
                if isinstance(block, str):
                    block = block.encode('ascii')
                connection.sendall(b'input %d\n' % len(block))
                connection.sendall(block)
            connection.sendall(b'input 0\n')
            header = stream.readline(MAX_REQUEST_BYTES + 1)
        while True:
            if not header.endswith(b'\n') or len(header) > MAX_REQUEST_BYTES:
                raise RuntimeError('reference connection closed during a batch run')
            kind, _, rest = header.rstrip(b'\n').partition(b' ')
            if kind == b'trace':
                remaining = int(rest)
                if remaining < 0 or sink is None:
                    raise RuntimeError('invalid trace frame')
                while remaining:
                    block = stream.read(min(CHUNK_BYTES, remaining))
                    if not block:
                        raise RuntimeError('reference connection closed during a batch run')
                    digest.update(block)
                    received += len(block)
                    _write(sink, block)
                    remaining -= len(block)
            elif kind == b'done':
                result = json.loads(rest)
                break
            else:
                raise RuntimeError('invalid batch-run reply from the reference')
            header = stream.readline(MAX_REQUEST_BYTES + 1)
    if not result.get('ok'):
        if result.get('busy'):
            raise ReferenceBusy(result.get('error'))
        raise ReferenceQueryError(result)
    if sink is not None and (received != result['trace_bytes'] or digest.hexdigest() != result['trace_sha256']):
        raise RuntimeError('streamed trace does not match the reference digest')
    return result


def run(stimulus, trace=None, wait_sec=None, timeout_sec=None, on_started=None):
    """Replay streamed input on a fresh chip; no execution/transfer deadline.

    Text inputs are a convenience and occupy caller RAM. File streams use bounded
    chunks. wait_sec=0 fails immediately on busy; other legacy deadline arguments
    no longer cap a run. Interrupted path outputs retain their .partial file.
    """
    with _source(stimulus) as source:
        position, delay = source.tell(), 0.25
        while True:
            source.seek(position)
            try:
                if trace is None or hasattr(trace, 'write'):
                    return _run_once(source, trace, on_started)
                path = os.fspath(trace)
                partial = path + '.partial'
                try:
                    with open(partial, 'wb', buffering=0) as sink:
                        result = _run_once(source, sink, on_started)
                    os.replace(partial, path)
                    return result
                except ReferenceBusy:
                    if os.path.exists(partial) and os.path.getsize(partial) == 0:
                        os.unlink(partial)
                    raise
            except ReferenceBusy:
                if wait_sec == 0:
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 5)


def encode_pin_stimulus(cycles, events=()):
    """Convenience string API; write_pin_stimulus streams large iterators."""
    result = io.StringIO()
    write_pin_stimulus(result, cycles, events)
    return result.getvalue()


def decode_stimulus(text):
    text = text.strip()
    if not text.startswith('chip-pin-stimulus-v1 '):
        raise ValueError('stimulus must use chip-pin-stimulus-v1')
    return text + '\n'


def decode_pin_stimulus(text):
    """Convenience materialized event list; file/VCD paths use pin_rows instead."""
    rows = iter(pin_rows(io.StringIO(text)))
    _, cycles = next(rows)
    return dict(cycles=cycles, events=list(rows))


def run_file(stimulus_path, output_path=None, trace_path=None, **options):
    import shutil
    trace = trace_path if trace_path is not None else output_path
    with open(stimulus_path, 'rb') as source:
        result = run(source, trace=trace, **options)
    if output_path is not None and trace_path is not None and os.fspath(output_path) != os.fspath(trace_path):
        partial = os.fspath(output_path) + '.partial'
        with open(trace_path, 'rb') as source, open(partial, 'wb') as target:
            shutil.copyfileobj(source, target, length=CHUNK_BYTES)
        os.replace(partial, output_path)
    return result


def decode_trace_line(line):
    if isinstance(line, bytes):
        line = line.decode('ascii')
    match = _TRACE_LINE.fullmatch(line.rstrip('\n'))
    if not match:
        raise ValueError('invalid trace line: ' + line[:80])
    value, bits = match.groups()
    return dict(time_fs=int(value), **{pin: int(bit) for pin, bit in zip(TRACE_PINS, bits)})


def read_trace(path):
    with open(path, 'rb') as stream:
        for line in stream:
            yield decode_trace_line(line)


VCD_PORTS = ('clk', 'rst', 'input0', 'inout0_low', 'inout0') + TRACE_PINS
_LOCK_FS, _HALF_NUM, _HALF_DEN = 310000000, 1980000000, 146


def write_vcd_file(trace_path, vcd_path, stimulus_path):
    with open(stimulus_path, 'rb') as source:
        write_vcd(trace_path, vcd_path, source)


def write_vcd(trace_path, vcd_path, stimulus=None):
    """Stream the same sampled port values; stimulus may be text or a file stream."""
    rows = read_trace(trace_path)
    first = next(rows)
    names = VCD_PORTS if stimulus is not None else TRACE_PINS
    codes = {name: chr(33 + index) for index, name in enumerate(names)}
    with open(vcd_path, 'w') as vcd:
        vcd.write('$comment Sampled public outputs; original same-time input event order. $end\n'
                  '$timescale 1fs $end\n$scope module top $end\n')
        for name in names:
            vcd.write('$var wire 1 %s %s $end\n' % (codes[name], name))
        vcd.write('$upscope $end\n$enddefinitions $end\n')
        state = {pin: first[pin] for pin in TRACE_PINS}
        if stimulus is None:
            vcd.write('#0\n$dumpvars\n' + ''.join('%d%s\n' % (state[p], codes[p]) for p in names) + '$end\n')
            for row in rows:
                changed = [p for p in names if row[p] != state[p]]
                vcd.write('#%d\n' % row['time_fs'] + ''.join('%d%s\n' % (row[p], codes[p]) for p in changed))
                state.update({p: row[p] for p in TRACE_PINS})
            return
        event_source = io.StringIO(stimulus) if isinstance(stimulus, str) else stimulus
        events = iter(pin_rows(event_source))
        _, cycles = next(events)
        pending_event = next(events, None)
        resolved = lambda s: int(not ((s['inout0_en'] and not s['inout0_out']) or s['inout0_low']))
        state.update(clk=0, rst=0, input0=1, inout0_low=0)
        state['inout0'] = resolved(state)
        vcd.write('#0\n$dumpvars\n' + ''.join('%d%s\n' % (state[p], codes[p]) for p in names) + '$end\n')
        pending = next(rows, None)
        value = 2
        stop = stop_time(cycles)
        evaluation, half, released, clock = 0, 0, False, 0
        def apply(phase):
            nonlocal pending_event, value
            while pending_event is not None and pending_event[0] <= phase:
                value = pending_event[1]
                pending_event = next(events, None)
            return {'inout0_low': value & 1, 'input0': (value >> 1) & 1}
        def emit(time_value, updates):
            changed = [p for p in names if p in updates and updates[p] != state[p]]
            state.update(updates)
            now = resolved(state)
            if now != state['inout0']:
                state['inout0'] = now
                changed.append('inout0')
            if changed:
                vcd.write('#%d\n' % time_value + ''.join('%d%s\n' % (state[p], codes[p]) for p in changed))
        next_clock = _LOCK_FS + (_HALF_NUM + _HALF_DEN // 2) // _HALF_DEN
        current = 0
        while current < stop:
            time_value = min(next_clock, stop)
            if not released:
                time_value = min(time_value, _LOCK_FS)
            updates = apply(2 * evaluation)
            if time_value == _LOCK_FS and not released:
                updates['rst'], released = 1, True
            if time_value == next_clock:
                clock ^= 1
                half += 1
                next_clock = _LOCK_FS + ((half + 1) * _HALF_NUM + _HALF_DEN // 2) // _HALF_DEN
            updates['clk'] = clock
            if pending is not None and pending['time_fs'] == time_value:
                updates.update({p: pending[p] for p in TRACE_PINS})
                pending = next(rows, None)
            emit(time_value, updates)
            after = apply(2 * evaluation + 1)
            if any(after[p] != state[p] for p in after):
                emit(time_value, after)
            evaluation += 1
            current = time_value
        if pending is not None:
            raise ValueError('trace rows extend beyond the stimulus schedule')
        # Validate any mechanically permitted events after the final evaluation.
        for _ in events:
            pass
