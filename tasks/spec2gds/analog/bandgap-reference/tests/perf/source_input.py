"""Exact positional source-hierarchy adapter before the common flat interface.

This is only for explicit source-netlist diagnostics. The GDS path never reads
the supplied fixed reference circuit. Local subcircuit calls must have no
parameters; primitive X/R/C terminal order, model and parameter tokens survive.
"""
import hashlib
import json
from pathlib import Path
import re


def flatten_source(source, destination, ports):
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError('Source diagnostic input must remain immutable')
    raw = source.read_bytes()
    definitions, current = {}, None
    for line in re.sub(r'\n[ \t]*\+[ \t]*', ' ', raw.decode()).splitlines():
        line = re.split(r'(?<!\S)[$;]', line, maxsplit=1)[0].strip()
        if not line or line.startswith('*'):
            continue
        tokens = line.split()
        head = tokens[0].lower()
        if head == '.subckt':
            if current is not None or len(tokens) < 3 or tokens[1].lower() in definitions or any('=' in x for x in tokens[2:]):
                raise ValueError('Ambiguous or parameterized source subcircuit')
            current = tokens[1].lower()
            if len(set(p.lower() for p in tokens[2:])) != len(tokens[2:]):
                raise ValueError('Duplicate source formal port')
            definitions[current] = {'name': tokens[1], 'ports': tokens[2:], 'cards': []}
        elif head == '.ends':
            if current is None or len(tokens) > 2 or len(tokens) == 2 and tokens[1].lower() != current:
                raise ValueError('Mismatched source subcircuit end')
            current = None
        elif head == '.end' and current is None:
            continue
        elif current is None or head.startswith('.') or head[0] not in 'xrc':
            raise ValueError('Unsupported source diagnostic card: ' + tokens[0])
        else:
            definitions[current]['cards'].append(tokens)
    if current is not None:
        raise ValueError('Unclosed source subcircuit')
    expected = [p.lower() for p in ports]
    tops = [key for key, definition in definitions.items()
            if [p.lower() for p in definition['ports']] == expected]
    if len(tops) != 1:
        raise ValueError('Source diagnostic must have one top with the exact ordered physical interface')
    top = tops[0]
    flattened, lineage, node_lineage = [], [], []
    counter = [0]

    def expand(name, mapping, path, stack):
        if name in stack:
            raise ValueError('Recursive source hierarchy')
        definition = definitions[name]
        seen = set()

        def node(token):
            key = token.lower()
            if key in ('0', 'gnd'):
                raise ValueError('Source global ground requires an explicit public port; no implicit rebinding')
            if key not in mapping:
                mapped = '__source_n' + str(counter[0])
                counter[0] += 1
                mapping[key] = mapped
                node_lineage.append({'instance_path': path, 'source_node': token, 'flat_node': mapped})
            return mapping[key]

        for tokens in definition['cards']:
            identifier = tokens[0]
            if identifier.lower() in seen:
                raise ValueError('Duplicate source instance identifier')
            seen.add(identifier.lower())
            kind = identifier[0].lower()
            end = (next((i for i, t in enumerate(tokens[1:], 1)
                         if '=' in t or t.lower() == 'params:'), len(tokens)) - 1) if kind == 'x' else 3
            if end < 2 or len(tokens) <= end:
                raise ValueError('Incomplete source primitive')
            actual = [node(t) for t in tokens[1:end]]
            instance_path = path + '/' + identifier
            model = tokens[end].lower() if kind == 'x' else None
            if model in definitions:
                if end != len(tokens) - 1:
                    raise ValueError('Parameterized local source instance is not supported')
                formals = definitions[model]['ports']
                if len(formals) != len(actual):
                    raise ValueError('Source instance/formal pin count mismatch')
                expand(model, dict(zip((p.lower() for p in formals), actual)), instance_path, stack + [name])
            else:
                flat_id = kind.upper() + '_source_' + str(len(flattened))
                card = [flat_id, *actual, *tokens[end:]]
                flattened.append(card)
                lineage.append({'source_instance_path': instance_path, 'source_tokens': tokens,
                                'flat_tokens': card, 'ordered_terminals_preserved': True,
                                'model_and_parameter_tokens_unchanged': card[1+len(actual):] == tokens[end:]})

    expand(top, dict(zip(expected, ports)), top, [])
    if not flattened:
        raise ValueError('Empty source diagnostic circuit')
    output = '* Exact positional source hierarchy expansion; no device/model/parameter changes.\n'
    output += '.subckt ' + definitions[top]['name'] + ' ' + ' '.join(ports) + '\n'
    output += '\n'.join(' '.join(card) for card in flattened) + '\n.ends\n'
    if source.read_bytes() != raw:
        raise ValueError('Source diagnostic input changed during expansion')
    destination.write_text(output)
    record = {'schema': 'ams.source-positional-hierarchy-expansion.v1',
              'source_sha256': hashlib.sha256(raw).hexdigest(),
              'output_sha256': hashlib.sha256(output.encode()).hexdigest(),
              'top': definitions[top]['name'], 'ports': ports, 'primitive_count': len(flattened),
              'lineage': lineage, 'internal_node_lineage': node_lineage,
              'source_unchanged': True, 'model_parameter_values_changed': False,
              'scope': 'Explicit source-netlist diagnostic input adapter; not GDS extraction or reference substitution.'}
    Path(str(destination) + '.flatten.json').write_text(json.dumps(record, indent=2) + '\n')
    return record
