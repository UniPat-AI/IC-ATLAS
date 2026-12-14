#!/usr/bin/env python3
"""Fail-closed same-cell parasitic-C conservation check for native flat PEX.

Only numeric wire resistors are contracted. Source conductor equivalences and
exported resistor components are separate: an exported short must not erase
the reference capacitance. Full source names (including '#') or explicit .ext
equiv aliases are required. This check must accompany native device/port
physical-partition verification; matching names alone do not prove attachment.
"""
import argparse
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
from pathlib import Path
import re
import shlex

# Native extraction can print signed machine-roundoff residuals (~1e-17 aF).
# Keep those exact source values; never clamp or modify the .ext/PEX. The total
# negative source magnitude is bounded fourteen orders below the C tolerance.
# Exported scalar C remains strictly nonnegative, without a roundoff exception.
SOURCE_NEGATIVE_ROUNDOFF_BUDGET_PF = 1e-18


class AuditError(ValueError):
    pass


class DSU:
    def __init__(self):
        self.parent = {}

    def find(self, node):
        self.parent.setdefault(node, node)
        root = node
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[node] != node:
            nxt = self.parent[node]
            self.parent[node] = root
            node = nxt
        return root

    def union(self, left, right):
        self.parent[self.find(left)] = self.find(right)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def finite_nonnegative(value, description, positive=False):
    try:
        value = float(value)
    except (ValueError, TypeError) as exc:
        raise AuditError('Invalid number for ' + description) from exc
    if not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise AuditError('Nonfinite or invalid sign for ' + description)
    return value


def spice_value(token):
    match = re.fullmatch(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)([a-z]*)', token.lower())
    scales = {'': 1., 'f': 1e-15, 'p': 1e-12, 'n': 1e-9, 'u': 1e-6,
              'm': 1e-3, 'k': 1e3, 'meg': 1e6, 'g': 1e9}
    if not match or match[2] not in scales:
        raise AuditError('Unsupported numeric SPICE value: ' + token)
    try:
        exact = Decimal(match[1])
    except InvalidOperation as exc:
        raise AuditError('Invalid numeric SPICE value: ' + token) from exc
    if not exact.is_finite() or exact < 0:
        raise AuditError('Nonfinite or invalid sign for SPICE value ' + token)
    value = finite_nonnegative(float(exact) * scales[match[2]], 'SPICE value ' + token)
    if exact != 0 and value == 0:
        raise AuditError('Nonzero SPICE value underflows floating representation: ' + token)
    return value


def audit(ext_path, netlist_path, ground, tolerance_pf):
    tolerance_pf = finite_nonnegative(tolerance_pf, 'tolerance', positive=True)
    ext_path, netlist_path = Path(ext_path), Path(netlist_path)
    before = {'ext': digest(ext_path), 'netlist': digest(netlist_path)}
    ext_rows = [shlex.split(line, comments=False) for line in ext_path.read_text().splitlines()]
    scales = [r for r in ext_rows if r and r[0] == 'scale']
    if len(scales) != 1 or len(scales[0]) < 3:
        raise AuditError('Exactly one native capacitance scale is required')
    cscale = finite_nonnegative(scales[0][2], 'native capacitance scale', positive=True)
    source = DSU()
    node_caps, ext_caps, substrate, ports, resistor_models = {}, [], [], set(), set()
    source_negative_roundoff = []

    def source_cap_value(token, description):
        try:
            exact = Decimal(token)
            value = float(token) * cscale / 1e6
        except (ValueError, TypeError, InvalidOperation) as exc:
            raise AuditError('Invalid native C number: ' + description) from exc
        if not math.isfinite(value):
            raise AuditError('Nonfinite native C: ' + description)
        if exact != 0 and value == 0:
            raise AuditError('Nonzero native C underflows floating representation: ' + description)
        if value < 0:
            if -value > SOURCE_NEGATIVE_ROUNDOFF_BUDGET_PF:
                raise AuditError('Negative native C exceeds machine-roundoff budget: ' + description)
            source_negative_roundoff.append({'record': description, 'native_token': token, 'value_pf': value})
        return value

    def finite_expected(value, description):
        if not math.isfinite(value) or value < -SOURCE_NEGATIVE_ROUNDOFF_BUDGET_PF:
            raise AuditError('Invalid accumulated source C: ' + description)
    for row in ext_rows:
        if not row:
            continue
        kind = row[0]
        if kind in ('node', 'substrate'):
            if len(row) < 7 or row[1] in node_caps:
                raise AuditError('Malformed or duplicate native node: ' + str(row[:7]))
            value = source_cap_value(row[3], 'native node C ' + row[1])
            node_caps[row[1]] = value
            source.find(row[1])
            if kind == 'substrate':
                substrate.append(row[1])
        elif kind == 'cap':
            if len(row) != 4:
                raise AuditError('Malformed native cap: ' + str(row))
            value = source_cap_value(row[3], 'native coupling C ' + row[1] + ' / ' + row[2])
            ext_caps.append((row[1], row[2], value))
            source.find(row[1]); source.find(row[2])
        elif kind == 'equiv':
            if len(row) != 3:
                raise AuditError('Malformed native equiv: ' + str(row))
            source.union(row[1], row[2])
        elif kind == 'port':
            if len(row) < 3:
                raise AuditError('Malformed native port: ' + str(row))
            ports.add(row[1]); source.find(row[1])
        elif kind == 'device' and len(row) >= 3 and row[1] == 'devres':
            if row[2].lower() == 'none':
                raise AuditError('Numeric native devres cannot be distinguished from wire R; separate native provenance required')
            resistor_models.add(row[2].lower())
        elif kind in ('use', 'merge', 'connect'):
            raise AuditError('Hierarchical or unsupported source mapping record: ' + kind)
    if len(substrate) != 1 or not node_caps:
        raise AuditError('One native substrate node and nonempty source nodes are required')
    source_negative_total = math.fsum(-row['value_pf'] for row in source_negative_roundoff)
    if source_negative_total > SOURCE_NEGATIVE_ROUNDOFF_BUDGET_PF:
        raise AuditError('Total negative native C exceeds machine-roundoff budget')
    if ground not in source.parent or source.find(ground) != source.find(substrate[0]):
        raise AuditError('Requested ground is not the native substrate or its explicit equiv alias')

    # Parse one flat native .subckt. A model name or parameter is not a node.
    lines = []
    for line in netlist_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('*'):
            continue
        line = line.split('$', 1)[0].strip()
        if not line:
            continue
        if line.startswith('+'):
            if not lines:
                raise AuditError('Orphan SPICE continuation')
            lines[-1] += ' ' + line[1:]
        else:
            lines.append(line)
    wire = DSU()
    raw_nodes, seen_ids, caps = set(), set(), []
    wire_count, model_r_count, x_count, headers, endings = 0, 0, 0, 0, 0
    top_name = None
    for line in lines:
        row = line.split()
        token = row[0].lower()
        if token == '.subckt':
            headers += 1
            if headers != 1 or len(row) < 2 or endings:
                raise AuditError('Expected one flat .subckt')
            top_name = row[1].lower()
            if any('=' in word or word.lower() == 'params:' for word in row[2:]):
                raise AuditError('Parameterized top-level .subckt is outside the native flat contract')
            continue
        if token == '.ends':
            endings += 1
            if headers != 1 or endings != 1 or (len(row) > 1 and row[1].lower() != top_name):
                raise AuditError('Mismatched native .ends')
            continue
        if token == '.global':
            continue
        if token.startswith('.'):
            raise AuditError('Unsupported directive can hide circuit content: ' + token)
        if headers != 1 or endings:
            raise AuditError('Device outside the native top-level .subckt')
        if token in seen_ids:
            raise AuditError('Duplicate SPICE element identifier: ' + row[0])
        seen_ids.add(token)
        kind = token[0]
        if kind in ('r', 'c'):
            if row[-1] == '**FLOATING':
                row = row[:-1]
            if len(row) < 4:
                raise AuditError('Malformed native R/C element: ' + line)
            left, right = row[1].lower(), row[2].lower()
            raw_nodes.update((left, right))
            if kind == 'r' and row[3].lower() in resistor_models:
                model_r_count += 1
                continue
            if len(row) != 4:
                raise AuditError('Unsupported numeric R/C tail parameters: ' + line)
            value = spice_value(row[3])
            if kind == 'r':
                wire.union(left, right); wire_count += 1
            else:
                value = finite_nonnegative(value * 1e12, 'exported capacitance in pF')
                caps.append((left, right, value))
        elif kind == 'x':
            end = next((i for i, t in enumerate(row[1:], 1) if '=' in t or t.lower() == 'params:'), len(row))
            if end < 3:
                raise AuditError('Malformed model subcircuit instance: ' + line)
            raw_nodes.update(t.lower() for t in row[1:end - 1]); x_count += 1
        elif kind == 'm':
            if len(row) < 6:
                raise AuditError('Malformed native MOS: ' + line)
            raw_nodes.update(t.lower() for t in row[1:5])
        elif kind == 'd':
            if len(row) < 4:
                raise AuditError('Malformed native diode: ' + line)
            raw_nodes.update(t.lower() for t in row[1:3])
        else:
            raise AuditError('Unsupported native element class: ' + row[0])
    if headers != 1 or endings != 1:
        raise AuditError('Complete single native .subckt/.ends required')

    aliases = defaultdict(set)
    for name in list(source.parent):
        aliases[source.find(name)].add(name)
    declared_roots = {source.find(name) for name in node_caps}
    incident = defaultdict(float)
    for name, value in node_caps.items():
        incident[source.find(name)] += abs(value)
    for left, right, value in ext_caps:
        if source.find(left) not in declared_roots or source.find(right) not in declared_roots:
            raise AuditError('Coupling endpoint lacks a native node or explicit node alias')
        incident[source.find(left)] += abs(value)
        incident[source.find(right)] += abs(value)
    source_ground = source.find(substrate[0])
    required = {r for r, v in incident.items() if v > 0} | {source_ground}
    mapping, reverse_mapping, omitted = {}, {}, []
    for root, names in aliases.items():
        # Full names only, including '#'. SPICE node spelling is case-insensitive.
        present = {name.lower() for name in names if name.lower() in raw_nodes}
        components = {wire.find(n) for n in present}
        if len(components) > 1:
            raise AuditError('One source equiv class is split across exported R components: ' + str(sorted(names)))
        if not components:
            if root in required:
                raise AuditError('Unmapped nonzero-C/ground source class; no prefix guessing: ' + str(sorted(names)))
            omitted.append(sorted(names))
            continue
        component = next(iter(components))
        if component in reverse_mapping and reverse_mapping[component] != root:
            other = reverse_mapping[component]
            raise AuditError('Exported wire R merges distinct native source conductors: ' + str([sorted(aliases[other]), sorted(names)]))
        reverse_mapping[component] = root
        mapping[root] = component
    ground_root = mapping[source_ground]
    expected, actual, substrate_by_wire = defaultdict(float), defaultdict(float), defaultdict(float)

    def mapped(name):
        root = source.find(name)
        return mapping.get(root)

    def add(table, left, right, value):
        if value == 0:
            return
        if left is None or right is None:
            raise AuditError('Nonzero capacitance has an unmapped endpoint')
        if left != right:
            table[tuple(sorted((left, right)))] += value

    for name, value in node_caps.items():
        root = mapped(name)
        add(expected, root, ground_root, value)
        if root is not None and root != ground_root:
            substrate_by_wire[root] += value
    for left, right, value in ext_caps:
        add(expected, mapped(left), mapped(right), value)
    for left, right, value in caps:
        add(actual, wire.find(left), wire.find(right), value)
    for pair, value in expected.items():
        finite_expected(value, 'accumulated source C pair ' + str(pair))
    for pair, value in actual.items():
        finite_nonnegative(value, 'accumulated exported C pair ' + str(pair))

    def display(root):
        old = reverse_mapping.get(root)
        names = sorted(aliases[old], key=lambda n: (n.endswith('#'), len(n), n)) if old is not None else []
        return names[0] if names else root

    expected_diag, actual_diag = defaultdict(float), defaultdict(float)
    for table, diagonal in ((expected, expected_diag), (actual, actual_diag)):
        for (left, right), value in table.items():
            if left != ground_root: diagonal[left] += value
            if right != ground_root: diagonal[right] += value
    rows = []
    for root in set(expected_diag) | set(actual_diag):
        finite_expected(expected_diag[root], 'geometric diagonal')
        finite_nonnegative(actual_diag[root], 'exported diagonal')
        delta = actual_diag[root] - expected_diag[root]
        rows.append({'node': display(root), 'geometric_diagonal_pf': expected_diag[root],
                     'exported_diagonal_pf': actual_diag[root], 'delta_pf': delta,
                     'geometric_substrate_pf': substrate_by_wire[root], 'within_tolerance': abs(delta) <= tolerance_pf})
    rows.sort(key=lambda row: (-abs(row['delta_pf']), row['node']))
    pairs = [{'nodes': [display(n) for n in pair], 'geometric_pf': expected[pair], 'exported_pf': actual[pair],
              'delta_pf': actual[pair] - expected[pair]} for pair in set(expected) | set(actual)]
    pairs.sort(key=lambda row: (-abs(row['delta_pf']), row['nodes']))
    if before != {'ext': digest(ext_path), 'netlist': digest(netlist_path)}:
        raise AuditError('Inputs changed while auditing')
    return {'schema': 'ams.pex-capacitance-audit.v2',
            'ext': {'path': str(ext_path), 'sha256': before['ext']},
            'netlist': {'path': str(netlist_path), 'sha256': before['netlist']},
            'ground': ground, 'native_substrate': substrate[0], 'wire_resistors_contracted': wire_count,
            'native_modeled_R_not_contracted': model_r_count, 'X_model_instances_not_contracted': x_count,
            'tolerance_pf': tolerance_pf, 'strict_source_mapping': True,
            'all_nonzero_C_source_classes_mapped': True, 'source_to_wire_mapping_injective': True,
            'mapped_source_class_count': len(mapping), 'zero_C_unmapped_source_classes': omitted,
            'native_source_negative_roundoff': {'budget_pf': SOURCE_NEGATIVE_ROUNDOFF_BUDGET_PF,
                'total_magnitude_pf': source_negative_total, 'records': source_negative_roundoff,
                'original_values_retained': True, 'PEX_negative_C_allowed': False},
            'all_diagonals_preserved': all(r['within_tolerance'] for r in rows),
            'all_pairs_preserved': all(abs(r['delta_pf']) <= tolerance_pf for r in pairs),
            'diagonals': rows, 'pairs': pairs,
            'scope': 'Coarsened parasitic C only. Native model devices excluded. Exact names/native equiv aliases required. Independent native model/port physical-partition guard remains mandatory; this report alone does not prove physical anchoring, R accuracy, topology, or simulation qualification.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ext', required=True, type=Path)
    parser.add_argument('--netlist', required=True, type=Path)
    parser.add_argument('--ground', required=True)
    parser.add_argument('--tolerance-pf', type=float, default=.0001)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--require-preserved', action='store_true')
    parser.add_argument('--require-pairs', action='store_true')
    args = parser.parse_args()
    try:
        report = audit(args.ext, args.netlist, args.ground, args.tolerance_pf)
    except (AuditError, OSError, ValueError, IndexError, KeyError) as exc:
        report = {'schema': 'ams.pex-capacitance-audit.v2', 'all_diagonals_preserved': False,
                  'all_pairs_preserved': False, 'input_validation_failed': True,
                  'error_type': type(exc).__name__, 'error': str(exc),
                  'ext': {'path': str(args.ext)}, 'netlist': {'path': str(args.netlist)}}
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
        print(json.dumps(report, ensure_ascii=False))
        raise SystemExit(65)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'all_diagonals_preserved': report['all_diagonals_preserved'],
                      'all_pairs_preserved': report['all_pairs_preserved'],
                      'largest_diagonal_errors': report['diagonals'][:3]}, ensure_ascii=False))
    if (args.require_preserved and not report['all_diagonals_preserved']) or (args.require_pairs and not report['all_pairs_preserved']):
        raise SystemExit(65)


if __name__ == '__main__':
    main()
