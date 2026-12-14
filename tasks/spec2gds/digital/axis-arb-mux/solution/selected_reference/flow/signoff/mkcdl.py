#!/usr/bin/env python3
"""Build the KLayout LVS reference netlist for the self-check:
design CDL (from write_cdl) + only the library subckts it uses.

Adjustments, each mirroring what the layout extractor sees:
 * tap cells contain no devices and are flattened away in the layout: dropped;
 * the LVS deck has no substrate layer, so the p-substrate is a separate
   global net "VNB" in the layout: VNB body pins go to a top-level VNB pin;
 * ports with no device connection (unused inputs) are purged from the
   extracted netlist: dropped from the top-level pin list.
The sky130 conb_1 subckt ('short' resistors) is unreadable by KLayout; the flow
replaces conb_1 by real gates, so it is never needed."""
import re, sys
design, lib, out = sys.argv[1:4]

def logical_lines(t):
    t = re.sub(r'\n\+', ' ', t)
    return t.split('\n')

subs, pins = {}, {}
for m in re.finditer(r'^\.SUBCKT\s+(\S+).*?^\.ENDS[^\n]*\n', open(lib).read(), re.S | re.M | re.I):
    subs[m.group(1)] = m.group(0)
    pins[m.group(1)] = logical_lines(m.group(0))[0].split()[2:]

top_hdr, body, tail = None, [], []
for l in logical_lines(open(design).read()):
    tok = l.split()
    if not tok: continue
    if tok[0].upper() == '.SUBCKT': top_hdr = tok; continue
    if tok[0].upper() == '.ENDS': continue
    if tok[0][0] in 'Xx':
        cell = tok[-1]
        if cell == 'sky130_fd_sc_hd__tapvpwrvgnd_1': continue
        nets = tok[1:-1]
        for i, p in enumerate(pins[cell]):
            if p == 'VNB': nets[i] = 'VNB'
        body.append(' '.join([tok[0]] + nets + [cell]))
    elif not l.startswith('*'):
        body.append(l)

used = set(t for l in body for t in l.split()[1:-1])
ports = [p for p in top_hdr[2:] if p in used] + ['VNB']
need, todo, seen = [], [l.split()[-1] for l in body], set()
while todo:
    c = todo.pop()
    if c in seen or c not in subs: continue
    seen.add(c); need.append(c)
    todo += re.findall(r'sky130_fd_sc_hd__\w+', subs[c])
with open(out, 'w') as f:
    f.write('.SUBCKT %s %s\n' % (top_hdr[1], ' '.join(ports)))
    f.write('\n'.join(body) + '\n.ENDS %s\n\n' % top_hdr[1])
    for c in need:
        f.write(subs[c] + '\n')
print('%d ports (%d unused dropped), %d subckts' % (len(ports) - 1, len(top_hdr) - 2 - len(ports) + 1, len(need)))
