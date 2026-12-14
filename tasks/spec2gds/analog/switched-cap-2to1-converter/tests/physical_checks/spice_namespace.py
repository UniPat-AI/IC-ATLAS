"""Candidate-only alpha conversion for the pinned flat native X/R/C grammar.

This does not alter the physical layout or use a reference circuit. The original
native extraction must remain available. Literal SPICE 0 needs an independently
bound physical ownership/graph proof; a node's spelling alone is insufficient.
"""
import hashlib
import json
from pathlib import Path
import re
import shlex


class NamespaceError(ValueError):
    """Unsupported or unproved simulator binding: a grading infrastructure error."""


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _parse(text):
    rows = re.sub(r'\n[ \t]*\+[ \t]*', ' ', text).splitlines()
    parsed, ports, top, active, ended = [], None, None, False, False
    nodes, elements, globals_ = {}, [], []

    def node(name):
        if not name or any(c in name for c in "(),;='\"{}"):
            raise NamespaceError('Unsupported native node spelling: ' + name)
        nodes.setdefault(name.lower(), name)

    for row in rows:
        t = row.split()
        if not t or t[0].startswith('*'):
            parsed.append(('comment', row, None, ''))
            continue
        # Magic emits `$ **FLOATING` after native capacitors. Only a comment
        # marker at a whitespace token boundary is recognized; `$` inside an
        # identifier stays part of that identifier. Keep the comment text exact.
        comment_match = re.search(r'(?<!\S)[$;].*$', row)
        comment = comment_match.group(0) if comment_match else ''
        if comment_match:
            t = row[:comment_match.start()].split()
        if not t:
            parsed.append(('comment', row, None, ''))
            continue
        h = t[0].lower()
        if h == '.subckt':
            if top is not None or len(t) < 3:
                raise NamespaceError('One flat native subcircuit is required')
            top, ports, active = t[1], t[2:], True
            if len(set(p.lower() for p in ports)) != len(ports):
                raise NamespaceError('Duplicate case-insensitive native formal node')
            for n in ports:
                node(n)
            parsed.append(('header', t, None, comment))
        elif h == '.ends':
            if not active or len(t) > 2 or len(t) == 2 and t[1].lower() != top.lower():
                raise NamespaceError('Mismatched flat subcircuit end')
            active, ended = False, True
            parsed.append(('end', t, None, comment))
        elif h == '.global':
            if len(t) < 2:
                raise NamespaceError('Empty native global directive')
            globals_ += t[1:]
            parsed.append(('global', t, None, comment))
        elif h.startswith('.'):
            raise NamespaceError('Unsupported native directive: ' + t[0])
        else:
            if not active:
                raise NamespaceError('Top-level native element is unsupported')
            kind = h[0]
            if kind in 'rc':
                if len(t) < 4:
                    raise NamespaceError('Incomplete native R/C card')
                end = 3
            elif kind == 'x':
                end = next((i for i, x in enumerate(t[1:], 1)
                            if '=' in x or x.lower() == 'params:'), len(t)) - 1
                if end < 2:
                    raise NamespaceError('Incomplete native model card')
            else:
                raise NamespaceError('Unsupported pinned native card: ' + t[0])
            if any(re.search(r'(?i)\b[vi]\s*\(', x) for x in t[end:]):
                raise NamespaceError('Node/device references in native parameters require a typed parser')
            for n in t[1:end]:
                node(n)
            elements.append((t[0], t[1:end], t[end:]))
            parsed.append(('element', t, end, comment))
    if top is None or active or not ended:
        raise NamespaceError('Incomplete native flat subcircuit')
    identifiers = [e[0].lower() for e in elements]
    if len(set(identifiers)) != len(identifiers):
        raise NamespaceError('Duplicate native element identifier')
    return {'rows': parsed, 'top': top, 'ports': ports, 'nodes': nodes,
            'elements': elements, 'globals': globals_}


def _zero_proof(proof_path, source_sha):
    """Validate a trusted same-candidate incidence audit, never infer 0 by name."""
    if proof_path is None:
        raise NamespaceError('Literal native node 0 needs a bound physical ownership and full X/R/C incidence audit')
    path = Path(proof_path)
    p = json.loads(path.read_text())
    if (p.get('schema') != 'ams.spec-gds.zero-node-physical-proof.v1'
            or p.get('source_spice_sha256') != source_sha
            or p.get('extracted_node') != '0'
            or p.get('semantics') != 'native-physical-node'):
        raise NamespaceError('Invalid zero-node physical ownership proof')
    native_ext = Path(p['native_ext_path'])
    if _sha(native_ext) != p['native_ext_sha256']:
        raise NamespaceError('Zero-node native ext SHA mismatch')
    actual_nodes = set()
    for row in native_ext.read_text().splitlines():
        t = shlex.split(row)
        if t and t[0] in ('node', 'substrate'):
            actual_nodes.add(t[1])
    if p['native_physical_node'] not in actual_nodes:
        raise NamespaceError('Zero-node physical owner is absent from native ext')
    audit_path = Path(p['incidence_audit_path'])
    if _sha(audit_path) != p['incidence_audit_sha256']:
        raise NamespaceError('Zero-node incidence audit SHA mismatch')
    audit = json.loads(audit_path.read_text())
    if (audit.get('passed') is not True
            or audit.get('terminal_models_and_rc_incidence_verified') is not True
            or audit.get('source_spice_sha256') != source_sha
            or audit.get('native_ext_sha256') != p['native_ext_sha256']
            or audit.get('native_to_extracted_nodes', {}).get(p['native_physical_node']) != '0'):
        raise NamespaceError('Zero-node same-candidate full graph audit is incomplete')
    return {'proof_path': str(path), 'proof_sha256': _sha(path),
            'native_ext_sha256': p['native_ext_sha256'],
            'incidence_audit_sha256': p['incidence_audit_sha256'],
            'native_physical_node': p['native_physical_node']}


def namespace_native_spice(source, destination, *, expected_ports=None,
                           namespace='sgds', forbidden_nodes=(), zero_node_proof=None):
    """Write a simulation copy and return a source-bound exact node bijection.

    All wrapper formals must use formal_map positionally too. Public physical
    names belong in metadata; reintroducing formal GND in a wrapper is unsafe.
    forbidden_nodes should include the actual fixture's .GLOBAL names. A failure
    is an infrastructure/unsupported-export error, never a candidate reward 0.
    """
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise NamespaceError('The original native extraction must remain immutable')
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', namespace):
        raise NamespaceError('Invalid safe namespace prefix')
    source_sha = _sha(source)
    native = _parse(source.read_text())
    if expected_ports is not None and list(expected_ports) != native['ports']:
        raise NamespaceError('Expected ports do not match the native ordered header')
    zero = _zero_proof(zero_node_proof, source_sha) if '0' in native['nodes'] else None
    prefix = '__' + namespace + '_' + source_sha[:20] + '_n'
    mapping = {key: prefix + str(i) for i, key in enumerate(native['nodes'])}
    forbidden = {str(x).lower() for x in forbidden_nodes} | {'0', 'gnd'}
    if set(v.lower() for v in mapping.values()) & forbidden:
        raise NamespaceError('Generated node namespace collides with a fixture global')
    output = []
    for kind, row, end, comment in native['rows']:
        if kind == 'comment':
            output.append(row)
        elif kind == 'global':
            continue
        else:
            t = list(row)
            if kind == 'header':
                t[2:] = [mapping[n.lower()] for n in t[2:]]
            elif kind == 'element':
                t[1:end] = [mapping[n.lower()] for n in t[1:end]]
            output.append(' '.join(t) + (' ' + comment if comment else ''))
    text = '\n'.join(output) + '\n'
    converted = _parse(text)
    expected_elements = [(name, [mapping[n.lower()] for n in nodes], tail)
                         for name, nodes, tail in native['elements']]
    if (expected_elements != converted['elements']
            or [mapping[n.lower()] for n in native['ports']] != converted['ports']
            or native['top'] != converted['top'] or converted['globals']
            or len(set(mapping.values())) != len(mapping)):
        raise NamespaceError('Exact candidate node-bijection audit failed')
    if ([r[3] for r in native['rows'] if r[0] != 'global']
            != [r[3] for r in converted['rows']]):
        raise NamespaceError('Native inline comment preservation audit failed')
    # Reversing every terminal must reproduce the complete original typed graph.
    inverse = {safe: native['nodes'][key] for key, safe in mapping.items()}
    inverse_elements = [(name, [inverse[n] for n in nodes], tail)
                        for name, nodes, tail in converted['elements']]
    original_folded = [(name, [native['nodes'][n.lower()] for n in nodes], tail)
                       for name, nodes, tail in native['elements']]
    if inverse_elements != original_folded:
        raise NamespaceError('Inverse node-bijection audit failed')
    if _sha(source) != source_sha:
        raise NamespaceError('Native source changed during namespace preparation')
    destination.write_text(text)
    node_map = {native['nodes'][key]: value for key, value in mapping.items()}
    return {'schema': 'ams.spec-gds.spice-node-namespace.v1',
            'source_sha256': source_sha, 'output_sha256': _sha(destination),
            'native_top': native['top'], 'native_ports': native['ports'],
            'safe_ports': converted['ports'],
            'node_map': node_map, 'node_map_casefold': mapping,
            'formal_map': {p: mapping[p.lower()] for p in native['ports']},
            'inverse_map': inverse, 'removed_flat_globals': native['globals'],
            'forbidden_nodes': sorted(forbidden), 'zero_node_proof': zero,
            'exact_graph_audit': {'passed': True, 'flat_subcircuits': 1,
                                  'elements': len(native['elements']), 'nodes': len(mapping),
                                  'ordered_model_terminals_preserved': True,
                                  'model_identifiers_parameters_unchanged': True,
                                  'R_C_incidence_and_literal_values_preserved': True,
                                  'port_order_preserved': True,
                                  'inline_comments_preserved': True,
                                  'case_insensitive_node_bijection': True},
            'native_graph_preserved': True, 'GDS_geometry_or_labels_changed': False,
            'reference_netlist_used': False,
            'raw_SPICE_implicit_global_semantics_preserved': False}
