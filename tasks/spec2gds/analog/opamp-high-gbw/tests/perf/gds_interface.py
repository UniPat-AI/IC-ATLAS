"""Bind a native GDS extraction through explicit ports, with series ammeters.

No reference schematic, internal-node rename, device resizing or topology repair.
The zero-volt sources measure existing port currents without joining two ports.
"""
import hashlib
from pathlib import Path
import re

NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_.$:/#\[\]+-]*\Z')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def bind_gds_netlist(source, destination, ports, *, instance_path, wrapper='sgds_interface'):
    text = re.sub(r'\n[ \t]*\+[ \t]*', ' ', Path(source).read_text())
    definitions = {}
    used = set()
    current = None
    rows = text.splitlines()
    for row in rows:
        tokens = row.split()
        if not tokens or tokens[0].startswith('*'):
            continue
        head = tokens[0].lower()
        if head == '.subckt':
            if current is not None or len(tokens) < 3 or tokens[1].lower() in definitions:
                raise ValueError('Ambiguous native subcircuit definition')
            current = tokens[1].lower()
            if not all(NAME.fullmatch(p) for p in tokens[1:]):
                raise ValueError('Unsupported native subcircuit/port spelling')
            if len(set(p.lower() for p in tokens[2:])) != len(tokens[2:]):
                raise ValueError('Duplicate extracted port')
            definitions[current] = (tokens[1], tokens[2:])
        elif head == '.ends':
            if current is None or len(tokens) > 2 or len(tokens) == 2 and tokens[1].lower() != current:
                raise ValueError('Mismatched native subcircuit end')
            current = None
        elif head in ('.param', '.global'):
            continue
        elif head.startswith('.') or current is None:
            raise ValueError('Native extraction contains unsupported directive or top-level element')
        elif head.startswith('x'):
            end = next((i for i, p in enumerate(tokens) if '=' in p or p.lower() == 'params:'), len(tokens))
            used.add(tokens[end - 1].lower())
    if current is not None:
        raise ValueError('Unclosed native subcircuit')
    tops = set(definitions) - used
    if len(tops) != 1:
        raise ValueError('Native extraction must have exactly one top subcircuit')
    top = tops.pop()
    actual = definitions[top][1]
    if len(set(ports)) != len(ports) or set(actual) != set(ports):
        raise ValueError('Extracted top must expose exactly the declared physical interface: ' + repr(actual))
    # Isolate candidate cell names from the disclosed fixture's local cells.
    aliases = {name: 'sgds_candidate_' + str(i) for i, name in enumerate(definitions)}
    result = []
    for row in rows:
        tokens = row.split()
        if not tokens or tokens[0].startswith('*'):
            result.append(row)
            continue
        head = tokens[0].lower()
        if head in ('.subckt', '.ends') and len(tokens) > 1:
            tokens[1] = aliases[tokens[1].lower()]
            row = ' '.join(tokens)
        elif head.startswith('x'):
            end = next((i for i, p in enumerate(tokens) if '=' in p or p.lower() == 'params:'), len(tokens))
            if tokens[end - 1].lower() in aliases:
                tokens[end - 1] = aliases[tokens[end - 1].lower()]
                row = ' '.join(tokens)
        result.append(row)
    pins = {port: '__sgds_pin_' + str(i) for i, port in enumerate(ports)}
    result += ['', '* Series zero-volt port ammeters; no port-to-port ties.',
               '.subckt ' + wrapper + ' ' + ' '.join(ports)]
    for i, port in enumerate(ports):
        result.append(f'Vsense_{i} {port} {pins[port]} 0')
    result += ['X_CANDIDATE ' + ' '.join(pins[p] for p in actual) + ' ' + aliases[top], '.ends ' + wrapper]
    Path(destination).write_text('\n'.join(result) + '\n')
    channels = [{'port': p, 'voltage': f'v({instance_path}.{pins[p]})',
                 'current': f'i(v.{instance_path}.vsense_{i})'} for i, p in enumerate(ports)]
    return {'schema': 'spec-gds-native-interface-v1', 'input_sha256': digest(source),
            'bound_dut_sha256': digest(destination), 'native_top': definitions[top][0],
            'extracted_port_order': actual, 'public_port_order': ports,
            'wrapper': wrapper, 'instance_path': instance_path, 'channels': channels,
            'internal_nodes_renamed': False, 'parameters_changed': False,
            'reference_netlist_used': False, 'implicit_ties_or_port_promotion': False}


def audit_control(binding, phase):
    vectors = ' '.join(v for c in binding['channels'] for v in (c['voltage'], c['current']))
    return 'set wr_singlescale\nwrdata port_audit_' + phase + '.data ' + vectors + '\n'
