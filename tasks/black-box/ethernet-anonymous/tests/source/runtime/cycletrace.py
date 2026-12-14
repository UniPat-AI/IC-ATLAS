"""Lossless pin-cycles-v2 writer and frozen-input replay."""
import gzip
import hashlib
import json
from pathlib import Path
import time

FORMAT = 'pin-cycles-v2'


def known_bits(value, width):
    if type(value) is int and 0 <= value < 1 << width:
        return value, (1 << width) - 1
    if not isinstance(value, str) or len(value) != width or set(value) - set('01xz'):
        raise ValueError(f'invalid {width}-bit output: {value!r}')
    bits = mask = 0
    for digit in value:
        bits = (bits << 1) | int(digit == '1')
        mask = (mask << 1) | int(digit in '01')
    return bits, mask


def layout(inputs, outputs):
    header = b'CIRCBENCH-CYCLES\x02' + hashlib.sha256(
        json.dumps([inputs, outputs], separators=(',', ':')).encode()).digest()
    widths = list(inputs.values()) + [width for width in outputs.values() for _ in range(2)]
    if not widths or any(type(w) is not int or not 1 <= w <= 65536 for w in widths):
        raise ValueError('unsupported pin width')
    sizes = [(width + 7)//8 for width in widths]
    return header, widths, sizes


def validate_trace(directory, trace, inputs, outputs):
    """Reject corrupt frozen evidence before a submission can be scored."""
    if trace['format'] != FORMAT or type(trace['cycles']) is not int or trace['cycles'] <= 0:
        raise ValueError('invalid trace metadata')
    root = Path(directory).resolve()
    path = (root / trace['file']).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('trace path outside grader')
    if hashlib.sha256(path.read_bytes()).hexdigest() != trace['sha256']:
        raise ValueError('trace checksum mismatch')
    header, widths, sizes = layout(inputs, outputs)
    row_size = sum(sizes)
    with gzip.open(path, 'rb') as stream:
        if stream.read(len(header)) != header:
            raise ValueError('trace schema mismatch')
        for _ in range(trace['cycles']):
            data = stream.read(row_size)
            if len(data) != row_size:
                raise ValueError('truncated trace')
            offset = 0
            for width, size in zip(widths, sizes):
                if int.from_bytes(data[offset:offset+size], 'little') >= 1 << width:
                    raise ValueError('out-of-range trace bits')
                offset += size
        if stream.read(1):
            raise ValueError('extra trace rows')
    return path


class Recorder:
    def __init__(self, sim, path, inputs, outputs):
        self.sim, self.path, self.inputs, self.outputs = sim, Path(path), inputs, outputs
        self.header, self.widths, self.sizes = layout(inputs, outputs)
        self.cycles = 0

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open('wb')
        self.stream = gzip.GzipFile(filename='', mode='wb', fileobj=self.file, mtime=0)
        self.stream.write(self.header)
        return self

    def step(self, row):
        out = self.sim.step(row)
        fields = list(row)
        for name, width in self.outputs.items():
            fields.extend(known_bits(out[name], width))
        for value, width, size in zip(fields, self.widths, self.sizes):
            if type(value) is not int or not 0 <= value < 1 << width:
                raise ValueError('out-of-range trace field')
            self.stream.write(value.to_bytes(size, 'little'))
        self.cycles += 1
        return out

    def __exit__(self, *_):
        self.stream.close()
        self.file.close()

    def metadata(self):
        if not self.cycles:
            raise ValueError('empty trace')
        return {'format': FORMAT, 'file': 'traces/' + self.path.name,
                'cycles': self.cycles, 'sha256': hashlib.sha256(self.path.read_bytes()).hexdigest()}


def replay(sim, directory, trace, inputs, outputs, *, wall_timeout=90):
    if trace['format'] != FORMAT or type(trace['cycles']) is not int or trace['cycles'] <= 0:
        raise ValueError('invalid trace metadata')
    root = Path(directory).resolve()
    path = (root / trace['file']).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('trace path outside grader')
    if hashlib.sha256(path.read_bytes()).hexdigest() != trace['sha256']:
        raise ValueError('trace checksum mismatch')
    header, widths, sizes = layout(inputs, outputs)
    row_size = sum(sizes)
    deadline = time.monotonic() + wall_timeout
    with gzip.open(path, 'rb') as stream:
        if stream.read(len(header)) != header:
            raise ValueError('trace schema mismatch')
        for cycle in range(trace['cycles']):
            if cycle % 256 == 0 and time.monotonic() > deadline:
                raise RuntimeError('trace replay timeout')
            data = stream.read(row_size)
            if len(data) != row_size:
                raise ValueError('truncated trace')
            fields, offset = [], 0
            for width, size in zip(widths, sizes):
                value = int.from_bytes(data[offset:offset+size], 'little')
                if value >= 1 << width:
                    raise ValueError('out-of-range trace bits')
                fields.append(value)
                offset += size
            observed = sim.step(fields[:len(inputs)])
            for index, (name, width) in enumerate(outputs.items()):
                expected, mask = fields[len(inputs)+2*index:len(inputs)+2*index+2]
                actual, actual_mask = known_bits(observed[name], width)
                if (actual_mask & mask) != mask or ((actual ^ expected) & mask):
                    return {'passed': False, 'cycles': cycle+1,
                            'mismatch': {'cycle': cycle, 'port': name, 'expected': expected,
                                         'known_mask': mask, 'actual': observed[name]}}
        if stream.read(1):
            raise ValueError('extra trace rows')
    return {'passed': True, 'cycles': trace['cycles']}
