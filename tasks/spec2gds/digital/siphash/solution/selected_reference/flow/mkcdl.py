#!/usr/bin/env python3
                                                                                        
                                                                                   
                                                                             
import re, sys
masters, design, out = sys.argv[1:4]
blocks, cur, name = {}, [], None
for line in open(masters):
    m = re.match(r'\.SUBCKT\s+(\S+)', line, re.I)
    if m: name, cur = m.group(1), []
    if name: cur.append(line)
    if name and re.match(r'\.ENDS', line, re.I):
        blocks[name] = ''.join(cur); name = None
empty = {n for n, b in blocks.items() if not re.search(r'^M', b, re.M)}
                                                               
stmts = []
for l in open(design):
    if l.startswith('+') and stmts: stmts[-1] = stmts[-1].rstrip('\n') + ' ' + l[1:].lstrip()
    else: stmts.append(l)
keep, dropped = [], 0
for l in stmts:
    m = re.search(r'\b(sky130_fd_sc_hd__\w+)\s*$', l)
    if m and m.group(1) in empty:
        dropped += 1
        continue
    keep.append(l)
dtxt = ''.join(keep)
used = set(re.findall(r'\b(sky130_fd_sc_hd__\w+)\s*$', dtxt, re.M))
with open(out, 'w') as f:
    for c in sorted(used):
        if c in blocks: f.write(blocks[c] + '\n')
        else: print('no master for', c)
    f.write(dtxt)
print('mkcdl: %d cells used, %d device-less instances dropped' % (len(used), dropped))
