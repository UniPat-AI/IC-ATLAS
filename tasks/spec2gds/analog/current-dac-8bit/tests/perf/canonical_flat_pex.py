"""Lossless deterministic ordering of one flat, numeric X/R/C PEX subcircuit.

Reject unsupported input rather than interpreting behavioral statements or
changing connectivity. Only instance identifiers, row order, parameter order,
and the orientation of plain numeric passive two-terminal elements may change.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

NUMBER = re.compile(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?(?:meg|[afpnumkg])?', re.I)

def parse(text):
    logical = []
    for line in text.splitlines():
        line = line.strip()
        # Magic's existing ngspice-safe annotation is an inert inline comment.
        # No other comment/expression syntax is interpreted here.
        line = re.sub(r'\s+\$\s+\*\*FLOATING\s*$', '', line)
        if not line or line.startswith('*'):
            continue
        if line.startswith('+'):
            if not logical:
                raise ValueError('Orphan continuation')
            logical[-1] += ' ' + line[1:].strip()
        else:
            logical.append(line)
    if len(logical) < 2 or not logical[0].lower().startswith('.subckt ') or not logical[-1].lower().startswith('.ends'):
        raise ValueError('Expected a single flat subcircuit')
    header = tuple(logical[0].lower().split())
    if len(header) < 3 or any('=' in t for t in header):
        raise ValueError('Unsupported parameterized header')
    records = []
    names = set()
    for line in logical[1:-1]:
        tokens = line.lower().split()
        if not tokens or tokens[0][0] not in 'xrc' or tokens[0] in names:
            raise ValueError('Unsupported or duplicate element: ' + line[:80])
        names.add(tokens[0])
        kind, body = tokens[0][0], tokens[1:]
        if any(c in line for c in ('@', "'", '"', '{', '}', '$', ';')):
            raise ValueError('Unsupported expression/comment/reference')
        if kind in 'rc':
            if len(body) != 3 or not NUMBER.fullmatch(body[2]):
                raise ValueError('Only numeric two-terminal parasitics accepted')
            body[:2] = sorted(body[:2])
        else:
            first_param = next((i for i,t in enumerate(body) if '=' in t),len(body))
            if first_param < 3 or not body[first_param-1].startswith('sky130_fd_'):
                raise ValueError('Only native sky130 device instances accepted')
            params = body[first_param:]
            keys = [p.split('=',1)[0] for p in params]
            if len(set(keys)) != len(keys) or any(p.count('=') != 1 or not NUMBER.fullmatch(p.split('=',1)[1]) for p in params):
                raise ValueError('Only unique numeric device parameters accepted')
            body[first_param:] = sorted(params)
        records.append((kind, tuple(body)))
    return header, Counter(records)

def canonical(text):
    header, records = parse(text)
    lines = ['* Deterministic lossless flat PEX serialization', ' '.join(header)]
    counts = Counter()
    for (kind, body), number in sorted(records.items()):
        for _ in range(number):
            lines.append(kind.upper()+str(counts[kind])+' '+' '.join(body))
            counts[kind] += 1
    lines.append('.ends '+header[1])
    result = '\n'.join(lines)+'\n'
    if parse(result) != (header, records):
        raise ValueError('Roundtrip invariant failed')
    return result, {'counts':dict(counts),'lossless_element_multiset':True,
                    'ordered_X_ports_preserved':True,'all_values_preserved':True,
                    'node_names_and_header_ports_preserved_case_insensitively':True}

def main():
    src, dest = map(Path, sys.argv[1:3])
    original = src.read_bytes()
    result, audit = canonical(original.decode())
    dest.write_text(result)
    audit.update(input_sha256=hashlib.sha256(original).hexdigest(),
                 output_sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
    dest.with_suffix(dest.suffix+'.canonical.actual.json').write_text(json.dumps(audit,indent=2)+'\n')

if __name__ == '__main__':
    main()
