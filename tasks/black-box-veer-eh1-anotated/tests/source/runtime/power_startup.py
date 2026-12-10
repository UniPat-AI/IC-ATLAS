"""P-only external-driver declaration initialization; no event or state rewrite."""
import hashlib
import json
from pathlib import Path
import re

RULE = 'chip-power-external-driver-declaration-startup-v1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ref(path):
    return dict(path=str(Path(path).resolve(strict=True)), sha256=sha(path))


def need(ok, message):
    if not ok:
        raise ValueError(message)


def derive(source, interface, policy):
    source, interface, policy = map(Path, (source, interface, policy))
    original = source.read_text()
    p = json.loads(policy.read_text())
    need(p['rule'] == RULE and p['source_sha256'] == sha(source)
         and p['interface_sha256'] == sha(interface), 'startup policy source mismatch')
    ports = [dict(name=x['name'], width=x['width'])
             for x in json.loads(interface.read_text())['ports'] if x['direction'] == 'input']
    need(ports == [dict(name=x['name'], width=x['width']) for x in p['drivers']],
         'startup inventory must exactly cover external input drivers')
    output = original
    replacements = []
    for item in p['drivers']:
        name, width, value = item['name'], item['width'], item['value']
        need(type(value) is int and 0 <= value < 2 ** width, 'binary startup value required')
        need(re.search(r'^' + re.escape(name) + r'\s*=\s*' + str(value) + r';', original, re.M),
             'startup value is not an existing procedural initial assignment')
        pattern = r'^reg\s+' + (r'\[' + str(width - 1) + r':0\]\s+' if width != 1 else '') + re.escape(name) + r';$'
        matches = list(re.finditer(pattern, output, re.M))
        need(len(matches) == 1, 'exact original uninitialized external declaration required')
        before = matches[0].group(0)
        after = before[:-1] + ' = ' + str(width) + "'b" + format(value, '0' + str(width) + 'b') + ';'
        output = output.replace(before, after, 1)
        replacements.append((before, after))
    restored = output
    for before, after in replacements:
        need(restored.count(after) == 1, 'ambiguous inverse declaration proof')
        restored = restored.replace(after, before, 1)
    need(restored == original, 'startup changed content beyond external declarations')
    return output.encode(), dict(format=RULE, source=ref(source), interface=ref(interface),
        policy=ref(policy), transform=ref(__file__), declaration_count=len(replacements),
        original_procedural_events_byte_identical=True, absolute_time_shift_fs=0,
        added_cycles=0, internal_state_writes=0)


def write(source, interface, policy, output, receipt):
    data, proof = derive(source, interface, policy)
    Path(output).write_bytes(data)
    proof['generated_driver'] = ref(output)
    Path(receipt).write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n')
    return proof


def verify(source, interface, policy, output, receipt):
    data, expected = derive(source, interface, policy)
    expected['generated_driver'] = ref(output)
    need(Path(output).read_bytes() == data and json.loads(Path(receipt).read_text()) == expected,
         'actual startup source or receipt does not independently reproduce')
    return expected
