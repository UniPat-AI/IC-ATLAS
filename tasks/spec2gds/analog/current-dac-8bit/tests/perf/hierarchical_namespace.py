"""Preserve a declared source hierarchy while isolating its local SPICE nodes.

Flat native PEX uses the original namespace function without modification.
For a hierarchical source, each declared cell uses that same typed local-node
bijection. Instance names, cell names, positional calls and model parameters are
unchanged; no flattening, circuit repair or reference matching is performed.
"""
import hashlib
from pathlib import Path
import re
import tempfile

from physical_checks.spice_namespace import NamespaceError, namespace_native_spice


def namespace_candidate_spice(source, destination, *, top_name, expected_ports,
                              namespace='specdut', forbidden_nodes=()):
    source, destination = Path(source), Path(destination)
    original = source.read_bytes()
    source_sha = hashlib.sha256(original).hexdigest()
    text = original.decode()
    starts = re.findall(r'^\s*\.subckt\s+', text, re.M | re.I)
    if len(starts) == 1:
        return namespace_native_spice(source, destination, expected_ports=expected_ports,
                                      namespace=namespace, forbidden_nodes=forbidden_nodes)
    if source.resolve() == destination.resolve():
        raise NamespaceError('The original hierarchical source must remain immutable')
    rows = re.sub(r'\n[ \t]*\+[ \t]*', ' ', text).splitlines()
    cells, active = {}, None
    for index, row in enumerate(rows):
        fields = row.split()
        if not fields or fields[0].startswith('*'):
            continue
        head = fields[0].casefold()
        if head == '.subckt':
            if active is not None or len(fields) < 3 or fields[1].casefold() in cells:
                raise NamespaceError('Malformed or duplicate source cell')
            if any('=' in pin for pin in fields[2:]):
                raise NamespaceError('Parameterized source-cell headers require an explicit typed contract')
            active = fields[1].casefold()
            cells[active] = {'name': fields[1], 'ports': fields[2:], 'start': index, 'calls': []}
        elif head == '.ends':
            if active is None or len(fields) > 2 or len(fields) == 2 and fields[1].casefold() != active:
                raise NamespaceError('Unmatched source cell boundary')
            cells[active]['end'] = index + 1
            active = None
        elif active is None:
            raise NamespaceError('Source statements outside declared cells are unsupported')
        elif head.startswith('.'):
            raise NamespaceError('Source cell directives require an explicit typed contract')
    if active is not None or top_name.casefold() not in cells:
        raise NamespaceError('Incomplete hierarchical source')
    root = top_name.casefold()
    if cells[root]['ports'] != list(expected_ports):
        raise NamespaceError('Hierarchical source top ports differ from the declared order')
    called = set()
    for key, cell in cells.items():
        for row in rows[cell['start'] + 1:cell['end'] - 1]:
            fields = re.split(r'(?<!\S)[$;]', row, maxsplit=1)[0].split()
            if not fields or fields[0].startswith('*') or not fields[0].lower().startswith('x'):
                continue
            end = next((i for i, token in enumerate(fields[1:], 1)
                        if '=' in token or token.casefold() == 'params:'), len(fields)) - 1
            child = fields[end].casefold()
            if child in cells:
                if end - 1 != len(cells[child]['ports']) or end != len(fields) - 1:
                    raise NamespaceError('Local source call has wrong arity or unsupported parameters')
                cell['calls'].append({'instance': fields[0], 'child': child, 'ports': fields[1:end]})
                called.add(child)
    if set(cells) - called != {root}:
        raise NamespaceError('Hierarchical source needs exactly one root')
    reached, visiting = set(), set()

    def visit(key):
        if key in visiting:
            raise NamespaceError('Recursive source-cell hierarchy is unsupported')
        if key in reached:
            return
        visiting.add(key)
        for call in cells[key]['calls']:
            visit(call['child'])
        visiting.remove(key)
        reached.add(key)

    visit(root)
    if reached != set(cells):
        raise NamespaceError('Source contains cells outside the declared root hierarchy')
    output, audits, cursor = [], {}, 0
    with tempfile.TemporaryDirectory(prefix='namespace_cells_', dir=destination.parent) as tmp:
        temp = Path(tmp)
        for number, (key, cell) in enumerate(cells.items()):
            output.extend(rows[cursor:cell['start']])
            local_source, local_output = temp / (str(number) + '.source.spice'), temp / (str(number) + '.safe.spice')
            local_source.write_text('\n'.join(rows[cell['start']:cell['end']]) + '\n')
            proof = namespace_native_spice(local_source, local_output, expected_ports=cell['ports'],
                                           namespace=namespace + '_cell' + str(number),
                                           forbidden_nodes=forbidden_nodes)
            assert proof['native_graph_preserved']
            output.extend(local_output.read_text().splitlines())
            audits[key] = {'namespace': proof, 'local_calls': cell['calls']}
            cursor = cell['end']
        output.extend(rows[cursor:])
    if source.read_bytes() != original:
        raise NamespaceError('Original hierarchical input changed during preparation')
    destination.write_text('\n'.join(output) + '\n')
    top = audits[root]['namespace']
    return {'schema': 'ams.cdac.hierarchical-node-namespace.v1',
            'source_sha256': source_sha, 'output_sha256': hashlib.sha256(destination.read_bytes()).hexdigest(),
            'native_top': top_name, 'native_ports': list(expected_ports), 'safe_ports': top['safe_ports'],
            'formal_map': top['formal_map'], 'cells': audits,
            'exact_graph_audit': {'passed': True, 'subcircuits': len(cells),
                'all_local_bijections_passed': True, 'complete_acyclic_hierarchy': True,
                'ordered_local_call_terminals_preserved': True,
                'local_cell_identifiers_and_instance_names_unchanged': True,
                'model_identifiers_parameters_unchanged': True,
                'source_hierarchy_preserved': True, 'port_order_preserved': True},
            'native_graph_preserved': True, 'GDS_geometry_or_labels_changed': False,
            'reference_netlist_used': False, 'raw_SPICE_implicit_global_semantics_preserved': False}
