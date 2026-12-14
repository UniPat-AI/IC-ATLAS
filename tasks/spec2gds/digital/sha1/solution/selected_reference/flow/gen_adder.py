#!/usr/bin/env python3
"""Generate a parallel-prefix adder netlist on standard output.

Usage: gen_adder.py <module> <width> <ks|sk|bk|hc>
"""
import sys

PFX = "sky130_fd_sc_hd__"


class Gen:
    def __init__(self, name, n):
        self.name, self.n = name, n
        self.cells = []                                                
        self.wires = []
        self.k = 0
        self.inv_cache = {}

    def wire(self, base):
        self.k += 1
        w = f"{base}_{self.k}"
        self.wires.append(w)
        return w

    def cell(self, typ, pins, outpin, base):
        o = self.wire(base)
        pins = dict(pins)
        pins[outpin] = o
        self.cells.append((typ, f"u_{o}", pins, o))
        return o

    def inv(self, sig):
        if sig not in self.inv_cache:
            self.inv_cache[sig] = self.cell(PFX + "inv_1", {"A": sig}, "Y", "iv")
        return self.inv_cache[sig]


def prefix_pairs(n, kind):
    """Yield levels; each level is a list of (i, j) meaning node i <- (i, j)."""
    levels = []
    if kind == "ks":
        d = 1
        while d < n:
            levels.append([(i, i - d) for i in range(d, n)])
            d *= 2
    elif kind == "sk":
        l = 0
        while (1 << l) < n:
            lv = []
            for i in range(n):
                if (i >> l) & 1:
                    j = ((i >> l) << l) - 1
                    lv.append((i, j))
            levels.append(lv)
            l += 1
    elif kind == "hc":
                                                                            
        levels.append([(i, i - 1) for i in range(1, n, 2)])
        d = 2
        while d < n:
            levels.append([(i, i - d) for i in range(1, n, 2) if i - d >= 0])
            d *= 2
        levels.append([(i, i - 1) for i in range(2, n, 2)])
    elif kind == "bk":
        d = 1
        while d < n:
            levels.append([(i, i - d) for i in range(2 * d - 1, n, 2 * d)])
            d *= 2
        d //= 2
        while d >= 1:
            levels.append([(i, i - d) for i in range(3 * d - 1, n, 2 * d)])
            d //= 2
    else:
        raise SystemExit("unknown kind " + kind)
    return levels


def build(name, n, kind):
    levels = prefix_pairs(n, kind)
                                                             
                                             
                                                                        
    nl = len(levels)
                                                                           
    ver = [[0] * (nl + 1) for _ in range(n)]
    upd = [dict() for _ in range(nl)]
    for l, lv in enumerate(levels):
        for i, j in lv:
            upd[l][i] = j
        for i in range(n):
            ver[i][l + 1] = l + 1 if i in upd[l] else ver[i][l]
    needG = set()                 
    needT = set()
    for i in range(n - 1):
        needG.add((i, ver[i][nl]))
    for l in reversed(range(nl)):
        for i, j in upd[l].items():
            v = l + 1
            hv, lvv = ver[i][l], ver[j][l]
            if (i, v) in needG:
                needG.add((i, hv)); needT.add((i, hv)); needG.add((j, lvv))
            if (i, v) in needT:
                needT.add((i, hv)); needT.add((j, lvv))

    g = Gen(name, n)
    G = {}                                
    T = {}
    P = []
    for i in range(n):
        P.append(g.cell(PFX + "xor2_1", {"A": f"x[{i}]", "B": f"y[{i}]"}, "X", "p"))
        if (i, 0) in needG:
            G[(i, 0)] = (g.cell(PFX + "nand2_1", {"A": f"x[{i}]", "B": f"y[{i}]"}, "Y", "gn"), True)
        if (i, 0) in needT:
            T[(i, 0)] = (g.cell(PFX + "nor2_1", {"A": f"x[{i}]", "B": f"y[{i}]"}, "Y", "tn"), True)

    def pol(sigpair, want_inv):
        net, inv = sigpair
        return net if inv == want_inv else g.inv(net)

    for l in range(nl):
        for i, j in upd[l].items():
            v = l + 1
            hv, lvv = ver[i][l], ver[j][l]
            if (i, v) not in needG and (i, v) not in needT:
                continue
                                               
            hin = G[(i, hv)][1]
            if (i, v) in needG:
                gh = pol(G[(i, hv)], hin)
                th = pol(T[(i, hv)], hin)
                gl = pol(G[(j, lvv)], hin)
                if hin:
                    o = g.cell(PFX + "o21ai_1", {"A1": th, "A2": gl, "B1": gh}, "Y", "g")
                else:
                    o = g.cell(PFX + "a21oi_1", {"A1": th, "A2": gl, "B1": gh}, "Y", "gn")
                G[(i, v)] = (o, not hin)
            if (i, v) in needT:
                th = pol(T[(i, hv)], hin)
                tl = pol(T[(j, lvv)], hin)
                if hin:
                    o = g.cell(PFX + "nor2_1", {"A": th, "B": tl}, "Y", "t")
                else:
                    o = g.cell(PFX + "nand2_1", {"A": th, "B": tl}, "Y", "tn")
                T[(i, v)] = (o, not hin)

    sums = [None] * n
    sums[0] = P[0]
    for i in range(1, n):
        cnet, cinv = G[(i - 1, ver[i - 1][nl])]
        if cinv:
            sums[i] = g.cell(PFX + "xnor2_1", {"A": P[i], "B": cnet}, "Y", "s")
        else:
            sums[i] = g.cell(PFX + "xor2_1", {"A": P[i], "B": cnet}, "X", "s")

    out = []
    out.append(f"module {name} (input wire [{n-1}:0] x, input wire [{n-1}:0] y, output wire [{n-1}:0] s);")
    for w in g.wires:
        out.append(f"  wire {w};")
    for typ, inst, pins, o in g.cells:
        conn = ", ".join(f".{p}({v})" for p, v in pins.items())
        out.append(f"  {typ} {inst} ({conn});")
    for i in range(n):
        out.append(f"  assign s[{i}] = {sums[i]};")
    out.append("endmodule")
    return "\n".join(out) + "\n", len(g.cells)


if __name__ == "__main__":
    name, n, kind = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    text, nc = build(name, n, kind)
    sys.stdout.write(text)
    sys.stderr.write(f"{name}: {nc} cells\n")
