"""Public client for a hidden reference's pins, without prescribing a testbench.

Sessions (Reference, request) drive pins and advance time freely. Batch runs (run, run_file) replay a whole
stimulus file in the grading cycle timing on a fresh reference model and return its sample lines.
"""
import json
import os
import socket
import time

TIME_UNITS = {'fs': 1, 'ps': 1000, 'ns': 1000000, 'us': 1000000000,
              'ms': 1000000000000, 's': 1000000000000000}


def time_fs(value, unit):
    if type(value) is not int or value < 0 or unit not in TIME_UNITS:
        raise ValueError('use a nonnegative integer and fs, ps, ns, us, ms or s')
    return value * TIME_UNITS[unit]


def socket_path():
    return os.environ.get('ORACLE_SOCK', '/run/oracle/oracle.sock')


def request(**payload):
    deadline=time.monotonic()+140
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
        connection.settimeout(max(0.001,deadline-time.monotonic()))
        connection.connect(socket_path())
        connection.settimeout(max(0.001,deadline-time.monotonic()))
        connection.sendall(json.dumps(payload).encode()+b'\n')
        data=bytearray()
        while not data.endswith(b'\n'):
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('complete reference reply deadline')
            connection.settimeout(remaining)
            chunk=connection.recv(65536)
            if not chunk:raise RuntimeError('reference connection closed')
            data.extend(chunk)
    result=json.loads(data)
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
    """Close every open session; returns how many were closed. Batch runs are not affected."""
    return request(op='close_all')['closed']


# Batch input encoding and reference output formatting only.
OUTPUT_FIELDS = ('output0', 'output1', 'output2', 'output3', 'output4', 'output5', 'output6', 'output7', 'output8', 'output9', 'output10', 'output11', 'output12', 'output13')
HEX_FIELDS = frozenset(('output1', 'output3', 'output4', 'output7', 'output8', 'output9', 'output12', 'output13'))
ROW_FIELDS = ('rst', 'input0', 'input1', 'input2_L', 'input3_L', 'input2_H', 'input3_H')
RUN_SOCKET_TIMEOUT = 120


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
        value = int(text, 16 if name in HEX_FIELDS else 10)
        if not 0 <= value <= (0xffffffff if name in HEX_FIELDS else 1):
            raise ValueError('sample field exceeds port width: ' + name)
        result[name] = value
    return result


def stimulus_rows(data):
    """Seven numeric fields per native batch row, in ROW_FIELDS order."""
    import re
    rows = []
    for line in data.decode('ascii').splitlines():
        if not line or line.startswith('#'):
            continue
        fields = line.split()
        if len(fields) != 7:
            raise ValueError('a stimulus row requires exactly seven fields')
        if not re.fullmatch(r'[+-]?[0-9]+', fields[0]):
            raise ValueError('RST must be decimal 0 or 1')
        if any(not re.fullmatch(r'[+-]?(?:0[xX])?[0-9a-fA-F]+', text) for text in fields[1:]):
            raise ValueError('expected unsigned hexadecimal 32-bit words')
        row = (int(fields[0], 10), *(int(text, 16) for text in fields[1:]))
        if not 0 <= row[0] <= 1 or any(not 0 <= value <= 0xffffffff for value in row[1:]):
            raise ValueError('stimulus field exceeds its encoding width')
        rows.append(row)
    return rows


def _run(data, deliver):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(RUN_SOCKET_TIMEOUT)
        connection.connect(socket_path())
        sent_error = None
        try:
            connection.sendall(json.dumps(dict(op='run', bytes=len(data))).encode() + b'\n' + data)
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
        _run(data, output.extend)
    except RunError as error:
        error.output = bytes(output)
        raise
    return bytes(output)


def run_file(stimulus, output):
    """Replay the stimulus file `stimulus`, writing the sample bytes to the file `output`; returns the status."""
    with open(stimulus, 'rb') as source:
        data = source.read()
    with open(output, 'wb') as sink:
        return _run(data, sink.write)


def write_vcd(path, stimulus, samples):
    """Batch input schedule and sampled reference outputs, held between observations (1 ns units)."""
    rows = stimulus_rows(stimulus if isinstance(stimulus, bytes) else stimulus.encode('ascii'))
    raw = samples.decode('ascii') if isinstance(samples, bytes) else samples
    observed = [decode_sample(line) for line in raw.splitlines()]
    for index, sample in enumerate(observed):
        if sample['cycle'] != index // 2 or sample['phase'] != ('L' if index % 2 == 0 else 'H'):
            raise ValueError('sample order does not follow the batch schedule')
    if len(observed) > 2 * len(rows):
        raise ValueError('more samples than stimulus rows')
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
                vcd.write(('%d%s\n' % (value, codes[name])) if widths[name] == 1
                          else ('b%s %s\n' % (format(value, 'b'), codes[name])))
        for cycle in range((len(observed) + 1) // 2):
            rst, cmd, data, low0, low1, high0, high1 = rows[cycle]
            vcd.write('#%d\n' % (10 * cycle))
            for name, value in zip(('clk', 'rst', 'input0', 'input1', 'input2', 'input3'),
                                   (0, rst, cmd, data, low0, low1)):
                change(name, value)
            vcd.write('#%d\n' % (10 * cycle + 4))
            for name in OUTPUT_FIELDS:
                change(name, observed[2 * cycle][name])
            if 2 * cycle + 1 == len(observed):
                break
            vcd.write('#%d\n' % (10 * cycle + 5)); change('clk', 1)
            vcd.write('#%d\n' % (10 * cycle + 6))
            change('input2', high0); change('input3', high1)
            vcd.write('#%d\n' % (10 * cycle + 7))
            for name in OUTPUT_FIELDS:
                change(name, observed[2 * cycle + 1][name])
            if 2 * cycle + 2 < len(observed) or len(observed) == 2 * len(rows):
                vcd.write('#%d\n' % (10 * cycle + 10)); change('clk', 0)
