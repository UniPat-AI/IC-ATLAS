"""Private output-view transform. It never consumes candidate control values in grading."""
import json
from pathlib import Path
from output_qualify import Qualification
_SPEC = json.loads(Path(__file__).with_name('qualification.json').read_text())
_LAYOUT = _SPEC['outputs']
_QUAL = Qualification(_SPEC)

def field_bits(text, width):
    text = text.lower()
    if width == 1:
        if text not in ('0', '1', 'x', 'z'): raise ValueError('invalid one-bit observation')
        return text
    if len(text) != (width + 3) // 4 or set(text) - set('0123456789abcdefxz'):
        raise ValueError('invalid vector observation')
    return ''.join(c * 4 if c in 'xz' else format(int(c, 16), '04b') for c in text)[-width:]

def _field(bits):
    if len(bits)==1: return bits
    result=[]
    for i in range(0,len(bits),4):
        nibble=bits[i:i+4]
        if set(nibble)<=set('01'): result.append(format(int(nibble,2),'x'))
        elif len(set(nibble))==1 and nibble[0] in 'xz': result.append(nibble[0])
        else: raise ValueError('output view cannot encode a mixed unknown nibble')
    return ''.join(result)

# All current qualifiers are scalar outputs and every target is a complete field.
# Validate that property once, then retain native fields instead of expanding data.
_OFFSETS = {}; _offset = 0
for _index, (_name, _width) in enumerate(_LAYOUT):
    if _width == 1: _OFFSETS[_offset] = _index
    _offset += _width
_FIELDS = {name: index for index, (name, _) in enumerate(_LAYOUT)}
def _refs(tree):
    if tree[0] == 'bit': return {tree[1]}
    if tree[0] == 'not': return _refs(tree[1])
    if tree[0] in ('or', 'and'): return _refs(tree[1]) | _refs(tree[2])
    raise ValueError('native scalar qualifier expected')
_FAST = []
for _group in _QUAL.groups:
    if not _refs(_group['tree']) <= _OFFSETS.keys():
        raise ValueError('native qualifier must use scalar outputs')
    _FAST.append((_group['test'], [_FIELDS[name] for name in _group['data']]))

def _control_row(fields):
    row = bytearray(b'0' * _QUAL.width)
    for offset, index in _OFFSETS.items():
        value = fields[index]
        if value not in ('0', '1', 'x', 'z'): raise ValueError('invalid scalar observation')
        row[offset] = ord(value)
    return row

def mask_fields(fields):
    if len(fields)!=len(_LAYOUT): raise ValueError('wrong observation field count')
    row = _control_row(fields); result = list(fields)
    for test, targets in _FAST:
        if test(row) == 0:
            for index in targets:
                result[index] = 'x' * ((_LAYOUT[index][1] + 3) // 4)
    return result

def mask_sample_line(line):
    fields=line.strip().split()
    if len(fields)!=2+len(_LAYOUT): raise ValueError('wrong native sample field count')
    return ' '.join(fields[:2]+mask_fields(fields[2:]))+'\n'

def mask_values(values):
    fields = ['0'] * len(_LAYOUT)
    for index in _OFFSETS.values():
        value = values[_LAYOUT[index][0]]
        fields[index] = str(value) if type(value) is int else value.lower()
    row = _control_row(fields); result = dict(values)
    for test, targets in _FAST:
        if test(row) == 0:
            for index in targets:
                name, width = _LAYOUT[index]
                result[name] = 'x' * width
    return result
