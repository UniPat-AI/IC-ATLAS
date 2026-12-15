#!/usr/bin/env python3
"""vvp_build.py SPEC.json -- regenerate Icarus .vvp models byte-identically (public build).

SPEC.json: {"models": [{"argv": [...], "cwd": "/", "output": "/x/model.vvp", "inputs": {"/path": "sha256", ...},
                        "label_base": {"heap": "55558fe43c20", "mmap": "7f3c43e13018"}, "sha256": "<expected>"}]}

Heap labels use a base offset. Mapped objects may live in independently
allocated regions. Their labels are restored by first occurrence, preserving
all references to each object. The entire result must match the model SHA-256."""
import hashlib, json, os, re, subprocess, sys

PAT = re.compile(rb'(?<![0-9A-Za-z])([A-Za-z_]*0x)([0-9a-f]{12})(?![0-9a-f])')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def region(v):
    return 'mmap' if v >= 0x700000000000 else 'heap'


def rebase(path, bases, mapped_labels):
    if isinstance(bases, str): bases = {'heap': bases}
    data = open(path, 'rb').read()
    lows = {}
    mapped = {}
    n = 0
    for m in PAT.finditer(data):
        v = int(m.group(2), 16); r = region(v); n += 1
        if r not in lows or v < lows[r]: lows[r] = v
        if r == 'mmap' and v not in mapped:
            if len(mapped) >= len(mapped_labels):
                raise SystemExit(f'{path}: unexpected mapped object')
            mapped[v] = int(mapped_labels[len(mapped)], 16)
    if len(mapped) != len(mapped_labels) or len(set(mapped.values())) != len(mapped):
        raise SystemExit(f'{path}: mapped object count or identity differs')
    if set(lows) != set(bases): raise SystemExit(f'{path}: label regions {sorted(lows)} != {sorted(bases)}')
    delta = {r: int(bases[r], 16) - lows[r] for r in lows}
    def canonical(match):
        value = int(match.group(2), 16)
        label = mapped[value] if value in mapped else value + delta['heap']
        return match.group(1) + b'%012x' % label
    out = PAT.sub(canonical, data)
    if len(out) != len(data): raise SystemExit(f'{path}: label width changed')
    with open(path, 'wb') as f: f.write(out)
    return n, ' '.join(f'{r}{d:+x}' for r, d in sorted(delta.items()))


for m in json.load(open(sys.argv[1]))['models']:
    for p, want in m.get('inputs', {}).items():
        got = sha256(p)
        if got != want: raise SystemExit(f'input {p}: sha256 {got} != {want}')
    os.makedirs(os.path.dirname(m['output']), exist_ok=True)
    r = subprocess.run(m['argv'], cwd=m.get('cwd', '/'))
    if r.returncode: raise SystemExit(f'compile failed ({r.returncode}): {m["argv"]}')
    n, delta = rebase(m['output'], m['label_base'], m['mapped_labels'])
    got = sha256(m['output'])
    print(f'{m["output"]}: {n} labels, delta {delta}, sha256 {got}', flush=True)
    if got != m['sha256']: raise SystemExit(f'{m["output"]}: sha256 {got} != expected {m["sha256"]}')
print('all models reproduced')
