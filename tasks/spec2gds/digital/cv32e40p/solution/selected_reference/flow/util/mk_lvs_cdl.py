#!/usr/bin/env python3
                                                                                 
                                                                 
import re, sys
top = open(sys.argv[1]).read()
used = set(re.findall(r"\b(sky130_fd_sc_hd__\w+)\s*$", top, re.M))
used |= set(re.findall(r"\s(sky130_fd_sc_hd__\w+)\s*\n", top))
blocks, cur, name = {}, [], None
for ln in open("/app/pdk/cdl/sky130hd.cdl"):
    m = re.match(r"\.SUBCKT\s+(\S+)", ln, re.I)
    if m:
        name, cur = m.group(1), [ln]
        continue
    if name:
        cur.append(ln)
        if re.match(r"\.ENDS", ln, re.I):
            blocks[name] = "".join(cur)
            name = None
missing = sorted(u for u in used if u not in blocks)
if missing:
    print("missing masters:", missing)
with open(sys.argv[2], "w") as f:
    for u in sorted(used):
        if u in blocks:
            f.write(blocks[u] + "\n")
    f.write(top)
print("masters", len(used))
