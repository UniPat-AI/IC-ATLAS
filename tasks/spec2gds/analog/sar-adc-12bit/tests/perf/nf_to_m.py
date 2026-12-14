#!/usr/bin/env python3
"""Expand folded `w=<total> nf=N` fet lines into per-finger w + m=N for ngspice.

    python3 nf_to_m.py <in.spice> <out.spice>

The bench netlists carry multi-finger transistors as `w=<total width> nf=N`
(BSIM4 / xschem convention, which is what netgen and the grader want). ngspice
picks the sky130_fd_pr model bin from the TOTAL w, so a folded device like
`w=88 nf=44` lands outside every bin and the model solves to nonsense
("Vsat at current temperature is not positive"). Rewriting it as
`w=2 nf=1 m=44` is electrically identical and stays inside the bins.

Existing `m=` multipliers are preserved (multiplied through). Resistors,
capacitors, subcircuit instances and unfolded devices are left alone.
"""
import re
import sys

FET = re.compile(r"sky130_fd_pr__(n|p)fet", re.I)

src, dst = sys.argv[1], sys.argv[2]
out, changed = [], 0
text = open(src).read()
# join continuation lines so one device = one line
text = re.sub(r"\n\+\s*", " ", text)

for line in text.splitlines():
    if not line[:1].upper() == "X" or not FET.search(line):
        out.append(line)
        continue
    toks = line.split()
    kv = {}
    for i, t in enumerate(toks):
        if "=" in t:
            k, v = t.split("=", 1)
            kv[k.lower()] = (i, v)
    if "nf" not in kv or "w" not in kv:
        out.append(line)
        continue
    try:
        nf = int(float(kv["nf"][1]))
        w = float(kv["w"][1])
    except ValueError:
        out.append(line)
        continue
    if nf <= 1:
        out.append(line)
        continue
    m = 1
    if "m" in kv:
        try:
            m = int(float(kv["m"][1]))
        except ValueError:
            m = 1
    toks[kv["w"][0]] = f"w={w / nf:g}"
    toks[kv["nf"][0]] = "nf=1"
    if "m" in kv:
        toks[kv["m"][0]] = f"m={m * nf}"
    else:
        toks.append(f"m={m * nf}")
    out.append(" ".join(toks))
    changed += 1

open(dst, "w").write("\n".join(out) + "\n")
print(f"nf_to_m: expanded {changed} folded fet lines -> {dst}")
