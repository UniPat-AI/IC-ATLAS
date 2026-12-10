#!/usr/bin/env python3
"""vvp_build.py SPEC.json -- regenerate Icarus .vvp models byte-identically (WP-B, 2026-11-26).

SPEC.json: {"models": [{"argv": [...], "cwd": "/", "output": "/x/model.vvp", "inputs": {"/path": "sha256", ...},
                        "label_base": {"heap": "55558fe43c20", "mmap": "7f3c43e13018"}, "sha256": "<expected>"}]}

The .vvp text Icarus writes is deterministic except for its object labels (S_0x..., v0x..._0, L_0x..., LS_0x...),
which are addresses of compiler objects: most live on the brk heap, a few (constant functors) in an mmap'd block. With
ASLR each of the two bases differs per run; inside a region every label of one compile shifts by the same constant,
provided argv (including the output path) is identical. label_base holds the smallest label of each region in the
original compile; the regenerated file is shifted region by region so its smallest labels equal those (same width). The result must then hash
to the recorded sha256 (the compile receipt's model hash), otherwise the build fails."""
import hashlib, json, os, re, subprocess, sys

PAT = re.compile(rb'(?<![0-9A-Za-z])([A-Za-z_]*0x)([0-9a-f]{12})(?![0-9a-f])')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def region(v):
    return 'mmap' if v >= 0x700000000000 else 'heap'


def rebase(path, bases):
    if isinstance(bases, str): bases = {'heap': bases}
    data = open(path, 'rb').read()
    lows = {}
    n = 0
    for m in PAT.finditer(data):
        v = int(m.group(2), 16); r = region(v); n += 1
        if r not in lows or v < lows[r]: lows[r] = v
    if set(lows) != set(bases): raise SystemExit(f'{path}: label regions {sorted(lows)} != {sorted(bases)}')
    delta = {r: int(bases[r], 16) - lows[r] for r in lows}
    out = PAT.sub(lambda m: m.group(1) + b'%012x' % (int(m.group(2), 16) + delta[region(int(m.group(2), 16))]), data)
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
    n, delta = rebase(m['output'], m['label_base'])
    got = sha256(m['output'])
    print(f'{m["output"]}: {n} labels, delta {delta}, sha256 {got}', flush=True)
    if got != m['sha256']: raise SystemExit(f'{m["output"]}: sha256 {got} != expected {m["sha256"]}')
print('all models reproduced')
