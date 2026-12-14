"""Lossless typed hierarchy expansion for public source-netlist self-check.

Only the input representation is adapted. The result enters the same folded-FET
conversion, namespace, port meters and fixtures as a GDS-derived DUT. Local X
instances are expanded positionally; leaf X/R/C terminals and literal model /
parameter tokens are preserved. This adapter never opens an oracle netlist.
"""
import hashlib
import json
from pathlib import Path
import re
import sys


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse(text):
    definitions = {}
    active = None
    for number, line in enumerate(re.sub(r'\n[ \t]*\+[ \t]*', ' ', text).splitlines(), 1):
        body = re.split(r'(?<!\S)[$;]', line, maxsplit=1)[0]
        tokens = body.split()
        if not tokens or tokens[0].startswith('*'):
            continue
        head = tokens[0].casefold()
        if head == '.subckt':
            if active is not None or len(tokens) < 3 or tokens[1].casefold() in definitions:
                raise ValueError(f'Ambiguous source subcircuit at logical line {number}')
            if any('=' in token or token.casefold() == 'params:' for token in tokens[2:]):
                raise ValueError('Parameterized local source subcircuits require an explicit typed adapter')
            ports = tokens[2:]
            if len({p.casefold() for p in ports}) != len(ports) or any(p.casefold() in ('0', 'gnd') for p in ports):
                raise ValueError('Source subcircuit ports must be distinct non-global names')
            active = {'name': tokens[1], 'ports': ports, 'elements': []}
            definitions[tokens[1].casefold()] = active
        elif head == '.ends':
            if active is None or len(tokens) > 2 or len(tokens) == 2 and tokens[1].casefold() != active['name'].casefold():
                raise ValueError('Mismatched source subcircuit end')
            active = None
        elif head.startswith('.') or active is None:
            raise ValueError('Unsupported source directive or top-level card: ' + tokens[0])
        else:
            if head[0] in 'rc' and len(tokens) >= 4:
                terminal_end = 3
            elif head[0] == 'x':
                terminal_end = next((i for i, token in enumerate(tokens[1:], 1)
                                     if '=' in token or token.casefold() == 'params:'), len(tokens)) - 1
                if terminal_end < 2:
                    raise ValueError('Incomplete source X card')
            else:
                raise ValueError('Unsupported source leaf card: ' + tokens[0])
            if any(re.search(r'(?i)\b[vi]\s*\(', token) for token in tokens[terminal_end:]):
                raise ValueError('Source node/device expressions need a typed expression adapter')
            if any(token.casefold() in ('0', 'gnd') for token in tokens[1:terminal_end]):
                raise ValueError('Implicit global source ground must be an explicit interface pin')
            if any(element['name'].casefold() == head for element in active['elements']):
                raise ValueError('Duplicate source element identifier')
            active['elements'].append({'name': tokens[0], 'nodes': tokens[1:terminal_end],
                                       'tail': tokens[terminal_end:], 'line': number})
    if active is not None or not definitions:
        raise ValueError('Incomplete source subcircuit definitions')
    return definitions


def prepare(source, destination, ports):
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError('Source netlist must remain immutable')
    source_sha = digest(source)
    definitions = parse(source.read_text())
    used = {element['tail'][0].casefold() for cell in definitions.values()
            for element in cell['elements'] if element['name'][0].casefold() == 'x'
            and element['tail'][0].casefold() in definitions}
    tops = set(definitions) - used
    if len(tops) != 1:
        raise ValueError('Source must contain exactly one unambiguous top subcircuit')
    top = tops.pop()
    top_ports = definitions[top]['ports']
    if len(ports) != len(set(p.casefold() for p in ports)) or {p.casefold() for p in top_ports} != {p.casefold() for p in ports}:
        raise ValueError('Source top must expose exactly the common physical interface')
    # Top formals retain the public spelling; all internal nodes are unique to
    # their lexical hierarchy scope. This permits the common flat namespace
    # adapter to validate the same exact graph grammar for both input kinds.
    public = {p.casefold(): p for p in ports}
    node_origins, leaves, expanded, visited = {}, [], [], set()

    def expand(cell_name, instance_path, mapping, stack):
        if cell_name in stack or len(stack) >= 128:
            raise ValueError('Recursive or excessively deep source hierarchy')
        visited.add(cell_name)
        cell = definitions[cell_name]
        local = {key.casefold(): value for key, value in mapping.items()}

        def node(name):
            key = name.casefold()
            if key not in local:
                safe = '__source_internal_' + str(len(node_origins))
                if safe.casefold() in public:
                    raise ValueError('Generated source node collides with a public port')
                local[key] = safe
                node_origins[safe] = {'instance_path': list(instance_path), 'local_node': name}
            return local[key]

        for element in cell['elements']:
            nodes = [node(name) for name in element['nodes']]
            path = instance_path + (element['name'],)
            model = element['tail'][0].casefold()
            if element['name'][0].casefold() == 'x' and model in definitions:
                child = definitions[model]
                if len(element['tail']) != 1 or len(nodes) != len(child['ports']):
                    raise ValueError('Local source instance has parameters or mismatched ports')
                expanded.append({'instance_path': list(path), 'definition': child['name'],
                                 'ordered_actual_nodes': nodes, 'ordered_formals': child['ports']})
                expand(model, path, dict(zip(child['ports'], nodes)), stack + (cell_name,))
            else:
                if len(leaves) >= 1000000:
                    raise ValueError('Source expansion exceeds the bounded leaf count')
                name = element['name'][0].upper() + 'source_' + str(len(leaves))
                leaves.append({'flat_name': name, 'source_instance_path': list(path),
                               'source_definition': cell['name'], 'source_logical_line': element['line'],
                               'ordered_source_local_nodes': element['nodes'], 'ordered_flat_nodes': nodes,
                               'unchanged_model_and_parameters': element['tail']})

    expand(top, (), {p: public[p.casefold()] for p in top_ports}, ())
    if visited != set(definitions):
        raise ValueError('Unused source definitions are not part of a single DUT hierarchy')
    rows = ['* Typed positional source hierarchy expansion; common simulation input.',
            '.subckt source_flat ' + ' '.join(public[p.casefold()] for p in top_ports)]
    rows += [' '.join([leaf['flat_name'], *leaf['ordered_flat_nodes'], *leaf['unchanged_model_and_parameters']]) for leaf in leaves]
    rows.append('.ends source_flat')
    text = '\n'.join(rows) + '\n'
    check = parse(text)['source_flat']
    expected = [(leaf['flat_name'], leaf['ordered_flat_nodes'], leaf['unchanged_model_and_parameters']) for leaf in leaves]
    actual = [(element['name'], element['nodes'], element['tail']) for element in check['elements']]
    if actual != expected or digest(source) != source_sha:
        raise ValueError('Typed source expansion verification failed')
    destination.write_text(text)
    receipt = {'schema': 'ams.opamp-source-expansion.v1', 'source_sha256': source_sha,
               'output_sha256': digest(destination), 'source_top': definitions[top]['name'],
               'source_top_ports': top_ports, 'expanded_local_instances': expanded,
               'internal_node_origins': node_origins, 'leaves': leaves,
               'leaf_count': len(leaves), 'definitions': len(definitions),
               'positional_connections_preserved': True, 'leaf_models_and_parameters_preserved': True,
               'source_unchanged': True, 'reference_netlist_used': False,
               'science_selected_by_input_kind': False}
    Path(str(destination) + '.source_expansion.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('usage: prepare_source.py source.spice flat_source.spice')
    contract = json.loads((Path(__file__).resolve().parent / 'interface.json').read_text())
    prepare(sys.argv[1], sys.argv[2], contract['physical_ports'])
