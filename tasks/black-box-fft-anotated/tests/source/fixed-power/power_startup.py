"""Exact, private P-only startup projection of the original functional TB.

Only inventory-listed declaration initializers may change. The original source,
policy and implementation are pinned. Verification regenerates the complete TB;
all procedural statements, event times, binary/Z values and later X stay exact.
"""
import hashlib
import json
from pathlib import Path

FORMAT = 'chip-power-only-stable-external-startup-v1'

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def ref(path):
    path = Path(path).resolve(strict=True)
    return {'path': str(path), 'sha256': sha(path)}

def checked(item):
    path = Path(item['path']).resolve(strict=True)
    if sha(path) != item['sha256']:
        raise ValueError('power startup artifact changed')
    return path

def policy_path():
    return Path(__file__).with_name('power-startup-policy.json')

def derive(source):
    raw = Path(source).read_bytes()
    policy = json.loads(policy_path().read_text())
    if policy['format'] != FORMAT or sha(source) != policy['functional_testbench_sha256']:
        raise ValueError('power startup requires the exact inventoried F testbench')
    result = raw
    for row in policy['unchanged_declaration_groups']:
        if raw.count(row.encode()) != 1:
            raise ValueError('inventoried external initial values differ')
    for change in policy['declaration_changes']:
        old, new = change['before'].encode(), change['after'].encode()
        if result.count(old) != 1 or new in result:
            raise ValueError('ambiguous P-only startup declaration')
        result = result.replace(old, new, 1)
    return result

def write(source, output, receipt):
    Path(output).write_bytes(derive(source))
    document = {'format': FORMAT, 'functional_testbench': ref(source),
                'power_testbench': ref(output), 'transform': ref(__file__),
                'policy': ref(policy_path()),
                'procedural_assignments_and_absolute_event_times_unchanged': True}
    with Path(receipt).open('x') as stream:
        stream.write(json.dumps(document, indent=2, sort_keys=True) + '\n')
    return document

def verify(receipt, original):
    document = json.loads(checked(receipt).read_text())
    if (document.get('format') != FORMAT
            or document['transform'] != ref(__file__)
            or document['policy'] != ref(policy_path())
            or document['functional_testbench'] != original
            or document.get('procedural_assignments_and_absolute_event_times_unchanged') is not True):
        raise ValueError('power startup provenance differs')
    source = checked(original)
    actual = checked(document['power_testbench'])
    if actual == source or actual.samefile(source) or actual.read_bytes() != derive(source):
        raise ValueError('P testbench differs beyond exact declaration initialization')
    return document
