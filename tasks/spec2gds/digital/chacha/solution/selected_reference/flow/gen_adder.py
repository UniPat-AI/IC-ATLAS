#!/usr/bin/env python3
"""Generate a 32-bit adder netlist on standard output.

Usage: gen_adder.py [topology [module_name]]
"""
import sys

W = 32
N = W - 1                                                                


def schedule(topo):
    """List of levels; each level is a list of (j, lo) meaning node j <- j o lo."""
    levels = []
    if topo == "ks":
        d = 1
        while d < N:
            levels.append([(j, j - d) for j in range(d, N)])
            d *= 2
    elif topo == "sk":
        d = 1
        while d < N:
            lv = []
            for j in range(N):
                if (j // d) % 2 == 1:
                    lv.append((j, (j // d) * d - 1))
            levels.append(lv)
            d *= 2
    elif topo == "hc":
        levels.append([(j, j - 1) for j in range(1, N, 2)])
        d = 2
        while d < N:
            levels.append([(j, j - d) for j in range(1, N, 2) if j - d >= 1])
            d *= 2
        levels.append([(j, j - 1) for j in range(2, N, 2)])
    elif topo == "bk":
        d = 1
        while d < N:            
            levels.append([(j, j - d) for j in range(2 * d - 1, N, 2 * d)])
            d *= 2
        d //= 2
        while d >= 1:              
            lv = [(j, j - d) for j in range(3 * d - 1, N, 2 * d)]
            if lv:
                levels.append(lv)
            d //= 2
    else:
        raise SystemExit("unknown topology " + topo)
    return levels


def main():
    topo = sys.argv[1] if len(sys.argv) > 1 else "ks"
    mname = sys.argv[2] if len(sys.argv) > 2 else "chacha_add32"
    levels = schedule(topo)
    out = []
    w = out.append
    cnt = [0]

    cells = []

    def inst(cell, **pins):
        cells.append((cell, pins))

    wires = []
    ncnt = [0]

    def net(prefix):
        ncnt[0] += 1
        name = "%s%d" % (prefix, ncnt[0])
        wires.append(name)
        return name

                                                                              
    g = {}
    p = {}
    pol = {}
    lo_bit = {}
    dep = {}
    inv_cache = {}

                                                                                 
                                                                                   
    hi_levels = {}
    for li, lv in enumerate(levels):
        for (j, lo) in lv:
            hi_levels.setdefault(j, []).append(li)
                                                           
    def p_needed_after(j, li):
        return any(l > li for l in hi_levels.get(j, []))

    for j in range(N):
        g[j] = net("g")
        inst("nand2", a="a[%d]" % j, b="b[%d]" % j, y=g[j])
        p[j] = net("p")
        inst("nor2", a="a[%d]" % j, b="b[%d]" % j, y=p[j])
        pol[j] = False
        lo_bit[j] = j
        dep[j] = 1

    def inverted(nm):
        if nm not in inv_cache:
            o = net("i")
            inst("inv", a=nm, y=o)
            inv_cache[nm] = o
        return inv_cache[nm]

    for li, lv in enumerate(levels):
        new = {}
        for (j, lo) in lv:
            assert lo_bit[j] == lo + 1, (topo, li, j, lo, lo_bit[j])
            gh, ph, polh = g[j], p[j], pol[j]
            gl, pl = g[lo], p[lo]
            dh, dl = dep[j], dep[lo]
            if pol[lo] != polh:
                                                  
                if dl <= dh:
                    gl = inverted(gl)
                    dl += 1
                    if pl is not None:
                        pl = inverted(pl)
                else:
                    gh = inverted(gh)
                    ph = inverted(ph)
                    dh += 1
                    polh = not polh
            need_p = ph is not None and pl is not None
            ng = net("g")
            npn = None
            if polh:
                inst("aoi21", a1=ph, a2=gl, b1=gh, y=ng)
                if need_p:
                    npn = net("p")
                    inst("nand2", a=ph, b=pl, y=npn)
            else:
                inst("oai21", a1=ph, a2=gl, b1=gh, y=ng)
                if need_p:
                    npn = net("p")
                    inst("nor2", a=ph, b=pl, y=npn)
            new[j] = (ng, npn, not polh, lo_bit[lo], max(dh, dl) + 1)
        for j, (ng, npn, npol, lb, dd) in new.items():
            g[j], p[j], pol[j], lo_bit[j], dep[j] = ng, npn, npol, lb, dd
    for j in range(N):
        assert lo_bit[j] == 0, (topo, j, lo_bit[j])

                                                                
    used = set()
    for j in range(N):
        used.add(g[j])
    while True:
        live = [(c, pins) for (c, pins) in cells if pins["y"] in used]
        nused = set(used)
        for (c, pins) in live:
            for k, v in pins.items():
                if k != "y":
                    nused.add(v)
        if nused == used:
            break
        used = nused
    live = [(c, pins) for (c, pins) in cells if pins["y"] in used]
    wires[:] = [x for x in wires if x in used]
    for i, (c, pins) in enumerate(live):
        conns = ", ".join(".%s(%s)" % (k, v) for k, v in pins.items())
        w("  chacha_g_%s u%d (%s);" % (c, i, conns))
    cnt[0] = len(live)
    body = out
    hdr = []
    hdr.append("// s = a + b (mod 2^32), t = s ^ e; t uses the early (a ^ b ^ e).")
    hdr.append("module %s #(parameter WITH_S = 1)" % mname)
    hdr.append("  (input wire [31:0] a, b, e, output wire [31:0] s, t);")
    hdr.append("`ifdef CHACHA_SIM_BEHAV_ADD")
    hdr.append("  // fast behavioural model for RTL simulation only")
    hdr.append("  wire [31:0] sum = a + b;")
    hdr.append("  assign s = WITH_S ? sum : 32'd0;")
    hdr.append("  assign t = sum ^ e;")
    hdr.append("`else")
    hdr.append("  wire [31:0] x, y;")
    for i in range(0, len(wires), 16):
        hdr.append("  wire " + ", ".join(wires[i:i + 16]) + ";")
    tail = []
    tail.append("  genvar k;")
    tail.append("  generate")
    tail.append("    for (k = 0; k < 32; k = k + 1) begin : g_x")
    tail.append("      chacha_g_xor2 ux (.a(a[k]), .b(b[k]), .y(x[k]));")
    tail.append("      chacha_g_xor2 uy (.a(x[k]), .b(e[k]), .y(y[k]));")
    tail.append("    end")
    tail.append("  endgenerate")
    tail.append("  assign s[0] = WITH_S ? x[0] : 1'b0;")
    tail.append("  assign t[0] = y[0];")
    for j in range(1, W):
        c = g[j - 1]
        cell = "xor2" if pol[j - 1] else "xnor2"
        tail.append("  chacha_g_%s ut%d (.a(y[%d]), .b(%s), .y(t[%d]));" % (cell, j, j, c, j))
    tail.append("  generate")
    tail.append("    if (WITH_S) begin : g_s")
    for j in range(1, W):
        c = g[j - 1]
        cell = "xor2" if pol[j - 1] else "xnor2"
        tail.append("      chacha_g_%s us%d (.a(x[%d]), .b(%s), .y(s[%d]));" % (cell, j, j, c, j))
    tail.append("    end else begin : g_ns")
    tail.append("      assign s[31:1] = 31'd0;")
    tail.append("    end")
    tail.append("  endgenerate")
    tail.append("`endif")
    tail.append("endmodule")
    print("\n".join(hdr + body + tail))
    sys.stderr.write("%s: %d levels, %d prefix/inv cells, max depth %d\n"
                     % (topo, len(levels), cnt[0], max(dep.values())))


if __name__ == "__main__":
    main()
