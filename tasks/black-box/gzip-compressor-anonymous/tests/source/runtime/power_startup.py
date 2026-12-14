"""Derive a P-only driver by promoting its existing binary input initializers.

No procedural statement or event is edited.  The original driver remains the
functional compiler input.  Verification can regenerate the exact P source.
"""
from pathlib import Path
import hashlib
import json
import re

RULE = 'chip-power-input-declaration-startup-v1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def derive_text(source, inventory):
    if inventory['format'] != 'chip-power-driver-input-inventory-v1':
        raise ValueError('explicit power driver inventory required')
    if hashlib.sha256(source.encode()).hexdigest() != inventory['source_sha256']:
        raise ValueError('original functional driver changed')
    result = source
    reverse = []
    for port in inventory['inputs']:
        name, width, value = port['name'], port['width'], port['value']
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name) or type(width) is not int or width < 1 or type(value) is not int or not 0 <= value < 2**width:
            raise ValueError('invalid explicit input initial value')
        if port['origin'] != 'existing_procedural_binary_assignment':
            raise ValueError('unsupported input initialization origin')
        if len(re.findall(r'(?m)^' + re.escape(name) + r'\s*=\s*' + str(value) + r'\s*;', source)) != 1:
            raise ValueError('existing initial assignment is not unique: ' + name)
        declaration = 'reg ' + (f'[{width-1}:0] ' if width > 1 else '') + name + ';'
        replacement = declaration[:-1] + f" = {width}'d{value};"
        if source.count(declaration + '\n') != 1:
            raise ValueError('original input declaration is not unique: ' + name)
        result = result.replace(declaration + '\n', replacement + '\n', 1)
        reverse.append((replacement, declaration))
    restored = result
    for replacement, declaration in reverse:
        restored = restored.replace(replacement + '\n', declaration + '\n', 1)
    if restored != source:
        raise ValueError('P startup transform edited procedural behavior')
    return result


def write(source_path, inventory_path, policy_path, output_path, receipt_path):
    source_path, inventory_path, policy_path = map(Path, (source_path, inventory_path, policy_path))
    inventory = json.loads(inventory_path.read_text())
    source = derive_text(source_path.read_text(), inventory)
    Path(output_path).write_text(source)
    result = dict(format=RULE, functional_driver=dict(path=str(source_path), sha256=sha(source_path)),
                  transform=dict(path=str(Path(__file__).resolve()), sha256=sha(__file__)),
                  inventory=dict(path=str(inventory_path), sha256=sha(inventory_path)),
                  policy=dict(path=str(policy_path), sha256=sha(policy_path)),
                  power_driver=dict(path=str(output_path), sha256=sha(output_path)),
                  declaration_inputs=inventory['inputs'], procedural_bytes_preserved=True,
                  all_original_events_and_absolute_times_preserved=True,
                  added_clock_cycles=0, internal_state_touched=False)
    Path(receipt_path).write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    return result
