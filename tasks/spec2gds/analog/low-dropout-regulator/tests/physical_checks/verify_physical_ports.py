#!/usr/bin/env python3
"""Qualify physical port connectivity using pinned Magic/PDK native evidence.

No hand-written layer whitelist or rectangle-only attachment rule. The native
check works on a disposable clone and never modifies the submitted layout.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys

OFFSETS = ((0, 0), (0, -1), (-1, -1), (-1, 0))
TYPE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
INTEGER = re.compile(r"-?[0-9]+\Z")
SECTION = re.compile(r"<< ([A-Za-z_][A-Za-z0-9_]*) >>\Z")


class QualificationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise QualificationError(message)


def integer(token, context):
    require(bool(INTEGER.fullmatch(token)), f"{context}: expected integer, got {token!r}")
    return int(token)


def read_ports(path):
    result = []
    for line in path.read_text().splitlines():
        result.extend(line.split("#", 1)[0].split())
    require(bool(result), "declared ports list is empty")
    require(len(result) == len(set(result)), "duplicate names in declared ports list")
    for name in result:
        require(not any(c in name for c in "\"'{};\\") and not name.endswith(("@", "$", "^")),
                f"unsupported declared port token {name!r}")
    return result


def parse_mag(path, native_lambda):
    lines = path.read_text().splitlines()
    require(lines and lines[0] == "magic", f"{path.name}: missing magic header")
    section = None
    seen_sections = set()
    technology = None
    scale = Fraction(1, 1)
    scale_seen = False
    timestamp_seen = False
    ended = False
    labels = []
    paint = []
    properties = []
    pending_label = None
    for number, line in enumerate(lines[1:], 2):
        context = f"{path.name}:{number}"
        require(bool(line), f"{context}: unexpected empty record")
        require(not ended, f"{context}: record after end")
        match = SECTION.fullmatch(line)
        if match:
            section = match.group(1)
            require(section not in seen_sections, f"{context}: duplicate section {section}")
            seen_sections.add(section)
            pending_label = None
            if section == "end":
                ended = True
            continue
        parts = line.split()
        if section is None:
            if parts[0] == "tech":
                require(len(parts) == 2 and technology is None, f"{context}: malformed/duplicate tech")
                require(parts[1] == "sky130A", f"{context}: unsupported technology {parts[1]!r}")
                technology = parts[1]
            elif parts[0] == "magscale":
                require(len(parts) == 3 and not scale_seen, f"{context}: malformed/duplicate magscale")
                n, d = (integer(x, context) for x in parts[1:])
                require(n > 0 and d > 0, f"{context}: nonpositive magscale")
                scale = Fraction(n, d)
                scale_seen = True
            elif parts[0] == "timestamp":
                require(len(parts) == 2 and not timestamp_seen, f"{context}: malformed/duplicate timestamp")
                integer(parts[1], context)
                timestamp_seen = True
            else:
                raise QualificationError(f"{context}: unsupported header/hierarchy record {parts[0]!r}")
        elif section == "labels":
            if parts[0] in ("rlabel", "flabel"):
                k = 3 if len(parts) > 2 and parts[2] == "s" else 2
                expected = k + (6 if parts[0] == "rlabel" else 11)
                require(len(parts) == expected, f"{context}: malformed {parts[0]} or whitespace in label text")
                require(TYPE.fullmatch(parts[1]), f"{context}: malformed label layer")
                rect = tuple(integer(x, context) for x in parts[k:k + 4])
                require(rect[0] <= rect[2] and rect[1] <= rect[3], f"{context}: inverted label rectangle")
                orient = integer(parts[k + 4], context)
                require(0 <= orient <= 8, f"{context}: unsupported label orientation")
                font = None
                if parts[0] == "flabel":
                    font = (parts[k + 5], *(integer(x, context) for x in parts[k + 6:k + 10]))
                pending_label = {
                    "kind": parts[0], "layer": parts[1], "sticky": k == 3,
                    "rect": rect, "orientation": orient, "font": font,
                    "name": parts[-1], "port": None, "source_line": number,
                }
                labels.append(pending_label)
            elif parts[0] == "port":
                require(pending_label is not None and pending_label["port"] is None,
                        f"{context}: orphan/duplicate port record")
                # normalize_labels emits this exact supported port representation.
                require(len(parts) == 3 and parts[2] == "nsew",
                        f"{context}: unsupported normalized port attributes")
                index = integer(parts[1], context)
                require(index > 0, f"{context}: nonpositive port index")
                pending_label["port"] = (index, parts[2])
                pending_label = None
            else:
                raise QualificationError(f"{context}: unsupported labels record {parts[0]!r}")
        elif section == "properties":
            require(len(parts) >= 3 and parts[0] == "string", f"{context}: malformed property")
            require(parts[1].lower() != "lefview", f"{context}: LEFview bypass is prohibited")
            properties.append(tuple(parts))
        else:
            require(TYPE.fullmatch(section), f"{context}: malformed paint section")
            if parts[0] == "rect":
                require(len(parts) == 5, f"{context}: malformed rect")
                rect = tuple(integer(x, context) for x in parts[1:])
                extra = ()
            elif parts[0] == "tri":
                require(len(parts) == 6 and parts[-1] in ("nw", "sw", "se", "ne"), f"{context}: malformed tri")
                rect = tuple(integer(x, context) for x in parts[1:5])
                extra = (parts[-1],)
            else:
                raise QualificationError(f"{context}: unsupported paint/hierarchy record {parts[0]!r}")
            require(rect[0] < rect[2] and rect[1] < rect[3], f"{context}: nonpositive paint rectangle")
            paint.append((section, parts[0], rect, extra))
    require(ended and technology is not None and timestamp_seen, f"{path.name}: incomplete native MAG")
    factor = scale / native_lambda

    def units(value):
        converted = value * factor
        require(converted.denominator == 1, f"{path.name}: MAG coordinate does not map exactly to native grid")
        return converted.numerator

    for label in labels:
        label["rect"] = tuple(units(v) for v in label["rect"])
        if label["font"] is not None:
            name, size, angle, dx, dy = label["font"]
            label["font"] = (name, units(size), angle, units(dx), units(dy))
    paint = [(layer, kind, tuple(units(v) for v in rect), extra) for layer, kind, rect, extra in paint]
    return {"technology": technology, "magscale": scale, "factor": factor,
            "labels": labels, "paint": paint, "properties": properties}


def label_key(label):
    return tuple(label[key] for key in ("kind", "layer", "sticky", "rect", "orientation", "font", "name", "port"))


def read_queries(path):
    rows = defaultdict(list)
    native_lambda = None
    for number, line in enumerate(path.read_text().splitlines(), 1):
        fields = line.split('\t')
        if fields[0] == '@lambda':
            require(native_lambda is None and len(fields) == 2, 'invalid/duplicate native scale')
            values = fields[1].split()
            require(len(values) == 2, 'native scale must have two integers')
            n, d = (integer(x, '@lambda') for x in values)
            require(n > 0 and d > 0, 'native scale must be positive')
            native_lambda = Fraction(n, d)
            continue
        require(len(fields) == 4, f'query line {number}: expected four fields')
        index, x, y = (integer(v, 'query coordinate') for v in fields[:3])
        types = fields[3].split()
        require(all(TYPE.fullmatch(t) for t in types), 'malformed native paint query')
        rows[index].append({'sample': (x, y), 'native_types': types})
    require(native_lambda is not None, 'native scale is absent')
    return rows, native_lambda


def read_ext(path):
    # Read raw regions before ext2spice can collapse label names or aliases.
    import shlex
    regions = []
    ports = []
    for line in path.read_text().splitlines():
        fields = shlex.split(line)
        if not fields:
            continue
        if fields[0] in ('node', 'substrate'):
            require(len(fields) >= 7, 'incomplete native region record')
            regions.append(fields)
        elif fields[0] == 'port':
            require(len(fields) == 8, 'incomplete native port record')
            ports.append({'name': fields[1], 'index': integer(fields[2], 'native port index'),
                          'rect': tuple(integer(v, 'native port coordinate') for v in fields[3:7]),
                          'type': fields[7]})
    require(regions, 'native extraction contains no physical regions')
    return regions, ports


def read_types(path):
    aliases = {}
    for line in path.read_text().splitlines():
        fields = line.split('\t')
        require(len(fields) == 2 and TYPE.fullmatch(fields[0]), 'invalid native paint type row')
        values = fields[1].split()
        require(fields[0] not in aliases and len(values) == 1 and TYPE.fullmatch(values[0]),
                'unknown or ambiguous native paint type')
        aliases[fields[0]] = values[0]
    return aliases


def point_in_paint(kind, rect, extra, point):
    x1, y1, x2, y2 = rect
    x, y = point
    if not (x1 <= x < x2 and y1 <= y < y2):
        return False
    if kind == 'rect':
        return True
    # Exact integer cross products, including the drawn diagonal. This only
    # rules out a native selection box touching paint away from its sample;
    # electrical compatibility still comes from the PDK's native query.
    u, v = (x - x1) * (y2 - y1), (y - y1) * (x2 - x1)
    total = (x2 - x1) * (y2 - y1)
    return {'sw': u + v <= total, 'ne': u + v >= total,
            'nw': v >= u, 'se': v <= u}[extra[0]]


def qualify(before, after, bare_mag, ports, queries, native_lambda, labeled_ext, bare_ext, types):
    a = parse_mag(before, native_lambda)
    b = parse_mag(after, native_lambda)
    bare = parse_mag(bare_mag, native_lambda)
    for other, description in ((b, 'unique copy'), (bare, 'unlabeled copy')):
        require(a['technology'] == other['technology'], description + ' changed technology')
        require(Counter(a['paint']) == Counter(other['paint']), description + ' changed physical paint')
        require(Counter(a['properties']) == Counter(other['properties']), description + ' changed properties')
    require(not bare['labels'], 'unlabeled control still contains labels')
    expected = {name: i + 1 for i, name in enumerate(ports)}
    require(a['labels'], 'normalized MAG contains no external labels')
    counts = Counter()
    for label in a['labels']:
        name = label['name']
        require(name in expected, f'unexpected normalized label {name!r}')
        require(label['port'] == (expected[name], 'nsew'), f'port {name!r} has noncanonical metadata')
        counts[name] += 1
    require(set(counts) == set(expected), f'missing labels: {sorted(set(expected) - set(counts))}')
    require(Counter(map(label_key, a['labels'])) == Counter(map(label_key, b['labels'])),
            'unique all changed external labels or indexes: disconnected duplicate or invalid native attachment')
    require(set(queries) == set(range(len(a['labels']))), 'native geometry queries do not cover all labels')
    by_type = defaultdict(list)
    require({p[0] for p in a['paint']} <= set(types), 'native paint type query does not cover the saved geometry')
    for layer, kind, rect, extra in a['paint']:
        by_type[types[layer]].append((kind, rect, extra))
    witnesses = []
    for index, label in enumerate(a['labels']):
        x1, y1, x2, y2 = label['rect']
        center = ((x1 + x2) // 2, (y1 + y2) // 2)
        expected_points = [(center[0] + dx, center[1] + dy) for dx, dy in OFFSETS]
        require([r['sample'] for r in queries[index]] == expected_points,
                'native geometry queries used different coordinates or sample order')
        attached = any(point_in_paint(kind, rect, extra, row['sample'])
                       for row in queries[index] for paint_type in row['native_types']
                       for kind, rect, extra in by_type[paint_type])
        require(attached,
                f'port {label["name"]!r} has no compatible real geometry at its native attachment position')
        witnesses.append({'name': label['name'], 'layer': label['layer'], 'native_rect': label['rect'],
                          'source_line': label['source_line'], 'queries': queries[index]})
    labeled_regions, emitted_ports = read_ext(labeled_ext)
    bare_regions, bare_ports = read_ext(bare_ext)
    require(not bare_ports, 'unlabeled control emitted external ports')
    expected_ports = Counter((label['name'], label['port'][0], label['rect'], types[label['layer']])
                             for label in a['labels'])
    require(all(port['type'] in types for port in emitted_ports), 'missing native exported port type query')
    actual_ports = Counter((port['name'], port['index'], port['rect'], types[port['type']])
                           for port in emitted_ports)
    require(actual_ports == expected_ports,
            'native extraction did not preserve every electrical port name, index, location and type')
    # ExtLabelRegions may create a synthetic region for a sticky floating label.
    # A real attachment names an existing geometry region; it cannot add one.
    # Counting raw regions also supports real MIM plates with no resist-class
    # area/perimeter entry. Positive area alone would wrongly reject those.
    require(len(labeled_regions) == len(bare_regions),
            'native extraction added a label-only region; at least one port did not bind to real geometry')
    return {'status': 'pass', 'declared_ports': len(ports), 'label_occurrences': len(witnesses),
            'occurrences_by_name': dict(counts), 'native_lambda': str(native_lambda),
            'labeled_region_count': len(labeled_regions), 'unlabeled_region_count': len(bare_regions),
            'unique_records_unchanged': True, 'physical_paint_unchanged': True,
            'attachment_witnesses': witnesses, 'routing_layer_whitelist': False,
            'rectangle_only_requirement': False,
            'scope': 'Pinned-PDK native geometry and extraction connectivity; external-net aliases are separately audited against explicit interface rules.'}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise QualificationError(message)


def main(argv=None):
    parser = Parser(description=__doc__)
    inputs = ('before', 'after', 'bare_mag', 'ports', 'queries', 'labeled_ext', 'bare_ext', 'types')
    for name in (*inputs, 'output'):
        parser.add_argument('--' + name.replace('_', '-'), required=True, type=Path)
    report = {'status': 'fail', 'inputs': {}}
    writable_output = None
    try:
        args = parser.parse_args(argv)
        paths = {key: getattr(args, key) for key in inputs}
        require(args.output.resolve() not in {p.resolve() for p in paths.values()}, 'output overwrites input')
        writable_output = args.output
        for key, path in paths.items():
            report['inputs'][key] = {'path': str(path.resolve()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        ports = read_ports(args.ports)
        queries, native_lambda = read_queries(args.queries)
        report.update(qualify(args.before, args.after, args.bare_mag, ports, queries, native_lambda,
                              args.labeled_ext, args.bare_ext, read_types(args.types)))
        writable_output.write_text(json.dumps(report, indent=2) + '\n')
        print(f'physical ports: PASS ({len(ports)} names, {report["label_occurrences"]} occurrences)')
        return 0
    except (ValueError, OSError, UnicodeError) as error:
        report['error'] = str(error)
        if writable_output is not None:
            writable_output.write_text(json.dumps(report, indent=2) + '\n')
        print('physical ports: FAIL: ' + str(error), file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
