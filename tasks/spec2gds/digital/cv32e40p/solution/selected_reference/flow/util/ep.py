#!/usr/bin/env python3
                                                                                             
import re, sys
net = open(sys.argv[1]).read()
q = {}
for m in re.finditer(r"(sky130_fd_sc_hd__\w+)\s+(\S+)\s*\((.*?)\);", net, re.S):
    mm = re.search(r"\.Q\(([^)]*)\)", m.group(3))
    if mm: q[m.group(2)] = mm.group(1).strip()
for ln in open(sys.argv[2]):
    m = re.match(r"(\S+)/(\w+) \((\S+)\)\s+(\S+)\s+(\S+)\s+(\S+)", ln)
    if m: print(f"{m.group(6):>8} {q.get(m.group(1), m.group(1))} ({m.group(3)})")
    else:
        m = re.match(r"(\w+(?:\[\d+\])?) \(output\)\s+(\S+)\s+(\S+)\s+(\S+)", ln)
        if m: print(f"{m.group(4):>8} {m.group(1)} (out)")
