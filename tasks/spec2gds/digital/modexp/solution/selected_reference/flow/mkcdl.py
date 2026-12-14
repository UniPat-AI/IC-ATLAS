#!/usr/bin/env python3
                                                                                      
import re, sys
top, masters, out = sys.argv[1:4]
                                                                       
t = re.sub(r'^X\S+ [^\n]*sky130_fd_sc_hd__tapvpwrvgnd_1\n', '', open(top).read(), flags=re.M)
used = set(re.findall(r'sky130_fd_sc_hd__\w+', t))
blocks, cur, name = {}, [], None
for l in open(masters):
    m = re.match(r'\.SUBCKT\s+(\S+)', l, re.I)
    if m:
        name, cur = m.group(1), []
    if name:
        cur.append(l)
    if re.match(r'\.ENDS', l, re.I) and name:
        blocks[name] = ''.join(cur)
        name = None
                                                                                   
                                                                              
pins = {u: blocks[u].split('\n')[0].split()[2:] for u in used if u in blocks}
def fix_vnb(m):
    toks = m.group(0).replace('\n+', ' ').split()
    p = pins.get(toks[-1], [])
    if 'VNB' in p:
        toks[1 + p.index('VNB')] = 'VNB'
    return ' '.join(toks) + '\n'
t = re.sub(r'^X\S+ [^\n]*(?:\n\+[^\n]*)*\n', fix_vnb, t, flags=re.M)
t = re.sub(r'(\.SUBCKT montprod\b[^\n]*(?:\n\+[^\n]*)*)', r'\1 VNB', t, count=1)
with open(out, 'w') as f:
    f.write(t + '\n')
    for u in sorted(used):
        f.write(blocks[u] + '\n')
