"""Independent reader for frozen pin traces; never imports an authored grader."""
import gzip
import hashlib
import json
from pathlib import Path
import struct


def trace_rows(directory, trace, interface, *, input_pins=None):
    inputs = ({k: v for k, v in interface['inputs'].items() if k != 'clk'}
              if input_pins is None else {k: interface['inputs'][k] for k in input_pins})
    outputs = interface['outputs']
    widths = list(inputs.values()) + [w for w in outputs.values() for _ in range(2)]
    version = {'pin-cycles-v1': 1, 'pin-cycles-v2': 2}.get(trace['format'])
    if version is None or (version == 1 and max(widths) > 32):
        raise ValueError('unsupported/lossy frozen trace format')
    schema = ([list(inputs), outputs] if version == 1 else [inputs, outputs])
    header = b'CIRCBENCH-CYCLES' + bytes([version])
    header += hashlib.sha256(json.dumps(schema, separators=(',', ':')).encode()).digest()
    sizes = [4 if version == 1 else (w + 7) // 8 for w in widths]
    row_size = sum(sizes)
    root = Path(directory).resolve()
    path = (root/trace['file']).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('trace path escapes hidden directory')
    if hashlib.sha256(path.read_bytes()).hexdigest() != trace['sha256']:
        raise ValueError('trace checksum mismatch')
    if type(trace['cycles']) is not int or trace['cycles'] <= 0:
        raise ValueError('empty or invalid trace')
    unpack = struct.Struct('<' + 'I' * len(widths)) if version == 1 else None
    with gzip.open(path, 'rb') as stream:
        if stream.read(len(header)) != header:
            raise ValueError('trace header/interface mismatch')
        for _ in range(trace['cycles']):
            data = stream.read(row_size)
            if len(data) != row_size:
                raise ValueError('truncated trace')
            if unpack:
                values = unpack.unpack(data)
            else:
                values, offset = [], 0
                for size in sizes:
                    values.append(int.from_bytes(data[offset:offset+size], 'little'))
                    offset += size
            if any(v >= 1 << w for v, w in zip(values, widths)):
                raise ValueError('trace contains out-of-range pin bits')
            yield list(values[:len(inputs)]), list(values[len(inputs):])
        if stream.read(1):
            raise ValueError('extra trace rows')


def known_bits(value, width):
    if type(value) is int and 0 <= value < 1 << width:
        return value, (1 << width) - 1
    if not isinstance(value, str) or len(value) != width or set(value) - set('01xz'):
        raise ValueError('invalid observed output')
    bits = mask = 0
    for digit in value:
        bits = bits * 2 + (digit == '1')
        mask = mask * 2 + (digit in '01')
    return bits, mask
