#!/usr/bin/env python3
"""Clock-network depth check of a sky130hd netlist for zero-delay GL simulation.

With -DUNIT_DELAY=#0 every clock buffer is two zero-delay `buf` primitives and
an ICG one `and`; a capture flop whose clock arrives >= 2 primitive evaluations
after its launch flop's clock can sample the new data (simulation race).
Prints the primitive depth of every flop / clock-gate CLK pin (and latch GATE
pin), then checks every flop -> (combinational logic) -> flop/clock-gate/latch
path and fails if a capture clock is >= 2 levels later than its launch clock.
  clkdepth.py <netlist.v> [clock_port]
"""
import re, sys, collections

net_file = sys.argv[1]
root = sys.argv[2] if len(sys.argv) > 2 else "clk"
txt = open(net_file).read()

                                                               
def cell_levels(cell):
    c = cell.replace("sky130_fd_sc_hd__", "")
    if c.startswith(("clkbuf", "buf")): return 2
    if c.startswith(("clkinv", "inv")): return 1
    if c.startswith("dlclkp"): return 1
    return None

loads = collections.defaultdict(list)                                     
for cell, inst, body in re.findall(r'(sky130_fd_sc_hd__\w+)\s+(\S+)\s*\((.*?)\);', txt, re.S):
    pins = dict((p, n.strip()) for p, n in re.findall(r'\.(\w+)\((.*?)\)', body, re.S))
    for p, n in pins.items():
        if p in ("X", "Y", "Q", "Q_N", "GCLK"): continue
        loads[n].append((cell, inst, p, pins))

depth = {}
hist = collections.Counter()
seq = []
stack = [(root, 0)]
seen = set()
while stack:
    net, d = stack.pop()
    if net in seen: continue
    seen.add(net)
    for cell, inst, pin, pins in loads.get(net, []):
        lv = cell_levels(cell)
        short = cell.replace("sky130_fd_sc_hd__", "")
        if short.startswith("dlclkp") and pin == "CLK":
            seq.append((d, "icg", inst))
            stack.append((pins["GCLK"], d + 1))
        elif pin == "CLK":
            seq.append((d, "flop", inst))
        elif short.startswith("dlx") and pin == "GATE":
            seq.append((d, "latch", inst))
        elif lv is not None and pin == "A":
            out = pins.get("X", pins.get("Y"))
            stack.append((out, d + lv))
        else:
            seq.append((d, "other:" + short + "/" + pin, inst))

kinds = collections.Counter((k, d) for d, k, _ in seq)
for (k, d), n in sorted(kinds.items(), key=lambda x: (x[0][1], x[0][0])):
    print(f"depth {d:3d}  {k:24s} {n}")
flop_d = [d for d, k, _ in seq if k == "flop"]
icg_d = [d for d, k, _ in seq if k == "icg"]
latch_d = [d for d, k, _ in seq if k == "latch"]
others = [x for x in seq if x[1].startswith("other")]
spread = max(flop_d + icg_d) - min(flop_d + icg_d) if flop_d else 0

                                                                
sdepth = {inst: d for d, k, inst in seq if k in ("flop", "icg", "latch")}
cells = {}
driver = {}
for cell, inst, body in re.findall(r'(sky130_fd_sc_hd__\w+)\s+(\S+)\s*\((.*?)\);', txt, re.S):
    pins = dict((p, n.strip()) for p, n in re.findall(r'\.(\w+)\((.*?)\)', body, re.S))
    cells[inst] = (cell, pins)
    for p in ("X", "Y", "Q", "Q_N", "GCLK", "HI", "LO"):
        if p in pins: driver[pins[p]] = inst

memo = {}
def sources(net):
    """sequential instances whose outputs reach `net` combinationally"""
    if net in memo: return memo[net]
    memo[net] = set()
    inst = driver.get(net)
    if inst is None: return memo[net]                                    
    if inst in sdepth:
        res = {inst}
    else:
        res = set()
        for p, n in cells[inst][1].items():
            if p not in ("X", "Y", "Q", "Q_N", "HI", "LO"):
                res |= sources(n)
    memo[net] = res
    return res

bad = []
worst = -99
for inst, dc in sdepth.items():
    for p, n in cells[inst][1].items():
        if p in ("CLK", "Q", "Q_N", "GCLK"): continue
        if p == "GATE" and cells[inst][0].startswith("sky130_fd_sc_hd__dlx"): continue
        for src in sources(n):
            diff = dc - sdepth[src]
            worst = max(worst, diff)
            if diff > 1: bad.append((src, inst, p, diff))
for b in bad[:10]:
    print("RACE", *b)
ok = not bad and not others
print(f"CLKDEPTH {'OK' if ok else 'FAIL'} spread={spread} worst_path_diff={worst} races={len(bad)} flops={len(flop_d)} icgs={len(icg_d)} latches={len(latch_d)} other={len(others)}")
sys.exit(0 if ok else 1)
