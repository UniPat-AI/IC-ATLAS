"""Reference-output qualification v2; never applied to candidate outputs.

A spec names the session pins, the hidden-trace row fields (gold_fields) and the probe batch row fields
(probe_fields). Field names without a suffix are sampled at 4 ns, names ending in '@9' at 9 ns. Every group
applies within one sample: mask_when_zero masks its data when the qualifier is exactly 0, mask_unless_one
masks its data unless the qualifier is exactly 1.
"""
import json
from pathlib import Path

RULES = ('mask_when_zero', 'mask_unless_one')


def load_spec(path=None):
    spec = json.loads(Path(path or Path(__file__).with_name('qualification.json')).read_text())
    if spec.get('format') != 'chip-reference-output-qualification-v2':
        raise ValueError('unsupported reference qualification')
    for key in ('pins', 'gold_fields', 'probe_fields'):
        names = [row[0] for row in spec[key]]
        if len(names) != len(set(names)) or any(type(row[1]) is not int or row[1] < 1 for row in spec[key]):
            raise ValueError('invalid output schema ' + key)
    pins = dict(spec['pins'])
    used = set()
    for group in spec['groups']:
        if group.get('rule') not in RULES or pins.get(group['qualifier']) != 1 or not group['data']:
            raise ValueError('qualification requires a known rule, a one-bit qualifier and data')
        for name in group['data']:
            if name not in pins or name in used or name == group['qualifier']:
                raise ValueError('qualification data overlaps or is absent')
            used.add(name)
    return spec


def _masked(rule, qualifier):
    return qualifier == '0' if rule == 'mask_when_zero' else qualifier != '1'


def _apply(values, widths, spec, suffixes):
    for suffix in suffixes:
        for group in spec['groups']:
            qualifier = values.get(group['qualifier'] + suffix)
            if qualifier is None or not _masked(group['rule'], qualifier):
                continue
            for name in group['data']:
                if name + suffix in values:
                    values[name + suffix] = 'x' * widths[name + suffix]
    return values


def qualify_words(words, spec, schema='probe_fields'):
    fields = dict(spec[schema])
    if len(words) != len(fields):
        raise ValueError('reference output field count differs')
    values = {}
    for (name, width), word in zip(fields.items(), words):
        if len(word) != width or set(word) - set('01xz'):
            raise ValueError('invalid reference output word')
        values[name] = word
    _apply(values, fields, spec, ('', '@9'))
    return [values[name] for name in fields]


def qualify_line(line, spec, *, prefixed=False, schema='probe_fields'):
    words = line.split()
    if prefixed:
        if not words or words.pop(0) != 'C':
            raise ValueError('reference output prefix differs')
    result = qualify_words(words, spec, schema)
    return ('C ' if prefixed else '') + ' '.join(result) + '\n'


def qualify_bytes(data, spec, *, prefixed=True, schema='probe_fields'):
    return ''.join(qualify_line(line, spec, prefixed=prefixed, schema=schema)
                   for line in data.decode('ascii').splitlines()).encode('ascii')


def qualify_snapshot(values, spec):
    pins = dict(spec['pins'])
    if set(values) != set(pins):
        raise ValueError('reference snapshot ports differ')
    words = {name: format(values[name], '0%db' % width) if type(values[name]) is int else values[name]
             for name, width in pins.items()}
    _apply(words, pins, spec, ('',))
    return {name: int(words[name], 2) if not set(words[name]) - set('01') else words[name] for name in pins}
