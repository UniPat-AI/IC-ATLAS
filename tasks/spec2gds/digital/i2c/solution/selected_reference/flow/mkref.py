#!/usr/bin/env python3
"""LVS reference netlist: the cell-library subckts used by the design + the design.
Unused cells are left out (some, e.g. conb_1 and probec_p_8, contain 'short'
resistors that klayout's netlist reader rejects).  Instances of device-less
cells (tap, diode_2, fill) are dropped from the design netlist: the extracted
layout netlist has no counterpart for them after simplification.
  mkref.py <library.cdl> <design.cdl> <out.cdl>"""
import re, sys
lib, des, out = sys.argv[1:4]
subckts, cur = {}, None
for line in open(lib):
    m = re.match(r'\.SUBCKT\s+(\S+)', line, re.I)
    if m: cur = m.group(1); subckts[cur] = []
    if cur: subckts[cur].append(line)
    if re.match(r'\.ENDS', line, re.I): cur = None
empty = {n for n, body in subckts.items()
         if not any(re.match(r'[MRCDXQ]', l, re.I) for l in body[1:-1] if not l.startswith('*'))}
pins = {n: ''.join(b).replace('\n+', ' ').split('\n')[0].split()[2:]
        for n, b in subckts.items()}
                                                                           
                                                                          
                                                         
dlines, used, dropped = [], set(), 0
for l in open(des).read().replace('\n+', ' ').splitlines():
    if l.startswith('X') and len(l.split()) > 1:
        t = l.split()
        master = t[-1]
        if master in empty: dropped += 1; continue
        used.add(master)
        if master in pins and len(pins[master]) == len(t) - 2:
            t[1:-1] = ['VNB' if p == 'VNB' else n for p, n in zip(pins[master], t[1:-1])]
            l = ' '.join(t)
    dlines.append(l)
missing = sorted(u for u in used if u not in subckts)
with open(out, 'w') as f:
    for u in sorted(used):
        if u in subckts: f.writelines(subckts[u])
    f.write('\n'.join(dlines) + '\n')
print(f"mkref: {len(used)} cell types, {dropped} device-less instances dropped"
      + (f", MISSING {missing}" if missing else ""))
