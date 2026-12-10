"""Deterministic P-only external-driver declaration initialization.

The complete original procedural body is retained byte for byte. This does
not initialize candidate state, suppress events, or alter vendor semantics.
"""
import hashlib
import json
from pathlib import Path
import re

RULE = 'chip-power-only-static-external-startup-v1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def need(value, reason):
    if not value:
        raise ValueError(reason)


def derive(source_path, interface_path, inventory_path, policy_path):
    source_path, interface_path, inventory_path, policy_path = map(
        Path, (source_path, interface_path, inventory_path, policy_path))
    inventory = json.loads(inventory_path.read_text())
    need(inventory.get('format') == 'chip-power-startup-driver-inventory-v1'
         and inventory.get('rule') == RULE, 'exact P startup inventory required')
    for field, path in [('source_driver_sha256', source_path),
                        ('interface_sha256', interface_path),
                        ('approved_policy_sha256', policy_path)]:
        need(inventory.get(field) == sha(path), 'P startup source/policy changed: ' + field)
    interface = json.loads(interface_path.read_text())
    inputs = [(x['name'], x['width']) for x in interface['ports'] if x['direction'] == 'input']
    rows = inventory['drivers']
    need([(x['name'], x['width']) for x in rows] == inputs,
         'P startup inventory must cover every external input once in original order')
    text = source_path.read_bytes().decode('ascii')
    need(text.count('initial begin\n') == 2, 'unexpected original driver structure')
    declaration, procedural = text.split('initial begin\n', 1)
    prefix = procedural.split('rows=0; #1;', 1)[0]
    need(len(prefix) < len(procedural), 'original one-nanosecond settle interval required')
    replacements = []
    for row in rows:
        name, width, bits = row['name'], row['width'], row['initial_bits']
        need(re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', name) is not None
             and type(width) is int and width > 0
             and type(bits) is str and len(bits) == width and set(bits) <= {'0','1'},
             'only original deterministic binary external-driver values are admitted')
        old = 'reg ' + (('[%d:0] ' % (width - 1)) if width > 1 else '') + name + ';'
        need(declaration.splitlines().count(old) == 1,
             'original plain external driver declaration absent or duplicated: ' + name)
        assignment = row['original_initial_assignment']
        need(prefix.splitlines().count(assignment) == 1,
             'original procedural initialization absent or duplicated: ' + name)
        need(assignment == name + '=0;' and set(bits) == {'0'},
             'this source inventory admits exactly its original zero initialization')
        need(row['role'] in ['primary_clock','external_input','P_zero_storage_response'],
             'explicit source-derived external input role required')
        new = old[:-1] + " = %d'b%s;" % (width, bits)
        declaration = declaration.replace(old + '\n', new + '\n', 1)
        replacements.append((old, new))
    need([x['name'] for x in rows if x['role'] == 'primary_clock'] == inventory['primary_clocks'],
         'explicit clock inventory differs')
    output = (declaration + 'initial begin\n' + procedural).encode('ascii')
    restored = output.decode('ascii')
    for old, new in replacements:
        restored = restored.replace(new + '\n', old + '\n', 1)
    need(restored.encode('ascii') == source_path.read_bytes(),
         'startup transform changed more than external driver declarations')
    receipt = dict(format='chip-power-startup-transform-receipt-v1', rule=RULE,
        source_driver_sha256=sha(source_path), interface_sha256=sha(interface_path),
        inventory_sha256=sha(inventory_path), policy_sha256=sha(policy_path),
        transform_sha256=sha(__file__), power_driver_sha256=hashlib.sha256(output).hexdigest(),
        declared_external_drivers=len(rows), declared_external_bits=sum(x['width'] for x in rows),
        primary_clocks=inventory['primary_clocks'],
        storage_zero_from_t0=[x['name'] for x in rows if x['role']=='P_zero_storage_response'],
        original_procedural_body_sha256=hashlib.sha256(procedural.encode('ascii')).hexdigest(),
        original_procedural_body_preserved=True, original_event_timestamps_preserved=True,
        added_cycles=0, added_resets=0, internal_force_or_deposit=False,
        internal_X_runtime_replacement=False, vendor_semantics_unchanged=True)
    return output, receipt


def write(source, interface, inventory, policy, destination, receipt_path):
    data, receipt = derive(source, interface, inventory, policy)
    with Path(destination).open('xb') as stream:
        stream.write(data)
    with Path(receipt_path).open('x') as stream:
        stream.write(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    return receipt
