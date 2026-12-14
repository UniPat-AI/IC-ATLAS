"""Find routed metal islands below the LEF minimum area and emit patch commands.

DRT leaves via-only met3 islands (a met2->met4 transition jogs 0.23um between the
offset met2/met4 tracks: M2M3_PR + M3M4_PR pads, 0.585 x 0.33 = 0.19um^2 < 0.24).
This reads the routed DEF, merges each net's shapes per layer, and for every island
below the layer's AREA rule emits a Tcl `fix_minarea_patch` call that adds a
rectangle covering the island's bbox, stretched along the preferred direction to
the required area, placed so it keeps the min spacing to all other nets' shapes.

usage: fix_minarea.py <routed.def> <tech.lef> <out.tcl>
"""
import re
import sys

LAYERS = ("met2", "met3", "met4")


def parse_tlef(path):
    txt = open(path).read()
    layers = {}
    for m in re.finditer(r"^LAYER (\S+)\s*\n(.*?)^END \1", txt, re.M | re.S):
        body = m.group(2)
        if not re.search(r"TYPE ROUTING", body):
            continue
        g = lambda k: re.search(r"^\s*%s ([\d.]+)" % k, body, re.M)
        layers[m.group(1)] = dict(
            dir=re.search(r"DIRECTION (\w+)", body).group(1),
            width=float(g("WIDTH").group(1)),
            area=float(g("AREA").group(1)) if g("AREA") else 0.0,
            space=float(re.search(r"WIDTH 0 ([\d.]+)", body).group(1))
            if "SPACINGTABLE" in body else float(g("SPACING").group(1)))
    vias = {}
    for m in re.finditer(r"^VIA (\S+)( DEFAULT)?\s*\n(.*?)^END \1", txt, re.M | re.S):
        rects = {}
        for lm in re.finditer(r"LAYER (\S+) ;\s*\n\s*RECT ([-\d. ]+) ;", m.group(3)):
            rects[lm.group(1)] = tuple(float(v) for v in lm.group(2).split())
        vias[m.group(1)] = rects
    return layers, vias


def tokens(s):
    return re.findall(r"\(|\)|[^\s()]+", s)


def main(def_path, tlef_path, out_path):
    layers, vias = parse_tlef(tlef_path)
    txt = open(def_path).read()
    dbu = float(re.search(r"UNITS DISTANCE MICRONS (\d+)", txt).group(1))
    die = [float(v) / dbu for v in
           re.search(r"DIEAREA \( (\S+) (\S+) \) \( (\S+) (\S+) \)", txt).groups()]
                                                                
    vgeo = {n: dict(r) for n, r in vias.items()}
    vsec = re.search(r"^VIAS \d+ ;(.*?)^END VIAS", txt, re.M | re.S)
    if vsec:
        for vd in vsec.group(1).split(";"):
            t = tokens(vd)
            if len(t) < 2 or t[0] != "-":
                continue
            name, rects = t[1], {}
            if "VIARULE" in t:
                k = lambda key, n: [float(v) / dbu for v in t[t.index(key) + 1:t.index(key) + 1 + n]]
                cw, ch = k("CUTSIZE", 2)
                sx, sy = k("CUTSPACING", 2)
                ebx, eby, etx, ety = k("ENCLOSURE", 4)
                bot, cut, top = t[t.index("LAYERS") + 1:t.index("LAYERS") + 4]
                rows, cols = (int(v) for v in t[t.index("ROWCOL") + 1:t.index("ROWCOL") + 3]) \
                    if "ROWCOL" in t else (1, 1)
                w = cols * cw + (cols - 1) * sx
                h = rows * ch + (rows - 1) * sy
                rects[bot] = (-w / 2 - ebx, -h / 2 - eby, w / 2 + ebx, h / 2 + eby)
                rects[top] = (-w / 2 - etx, -h / 2 - ety, w / 2 + etx, h / 2 + ety)
            else:
                for i, tok in enumerate(t):
                    if tok == "RECT":
                        lay = t[i + 1]
                        c = [float(v) / dbu for v in (t[i + 3], t[i + 4], t[i + 7], t[i + 8])]
                        rects[lay] = (min(c[0], c[2]), min(c[1], c[3]), max(c[0], c[2]), max(c[1], c[3]))
            vgeo[name] = rects

                
    ndr = {}
    nsec = re.search(r"^NONDEFAULTRULES \d+ ;(.*?)^END NONDEFAULTRULES", txt, re.M | re.S)
    if nsec:
        for rd in nsec.group(1).split(";\n"):
            m = re.search(r"-\s+(\S+)", rd)
            if m:
                ndr[m.group(1)] = {l: float(w) / dbu for l, w in
                                   re.findall(r"\+ LAYER (\S+)\s+WIDTH (\d+)", rd)}

    shapes = {l: [] for l in LAYERS}                              
    net_shapes = {}                                                 

    def add(net, lay, r):
        if lay in shapes:
            shapes[lay].append((r[0], r[1], r[2], r[3], net))
            net_shapes.setdefault(net, {}).setdefault(lay, []).append(r)

    def parse_routes(sec, special):
        for nd in re.split(r"\n\s*- ", sec)[1:]:
            t = tokens(nd)
            net = t[0]
            rule = ndr.get(t[t.index("NONDEFAULTRULE") + 1]) if "NONDEFAULTRULE" in t else None
            i, lay, width, pt = 0, None, 0.0, None
            while i < len(t):
                tok = t[i]
                if tok in ("ROUTED", "NEW", "FIXED", "COVER") and i + 1 < len(t) and t[i + 1] in layers:
                    lay = t[i + 1]
                    i += 2
                    if special:
                        width = float(t[i]) / dbu
                        i += 1
                    else:
                        width = (rule or {}).get(lay, layers[lay]["width"])
                    pt = None
                    continue
                if tok == "(" and lay is not None:
                    j = t.index(")", i)
                    vals = t[i + 1:j]
                    if len(vals) >= 2 and lay is not None:
                        x = pt[0] if vals[0] == "*" else float(vals[0]) / dbu
                        y = pt[1] if vals[1] == "*" else float(vals[1]) / dbu
                        if pt is not None:
                                                                                   
                                                           
                            hw = width / 2
                            e = 0.0 if special else hw
                            ex, ey = (e, hw) if pt[1] == y else (hw, e)
                            add(net, lay, (min(pt[0], x) - ex, min(pt[1], y) - ey,
                                           max(pt[0], x) + ex, max(pt[1], y) + ey))
                        pt = (x, y)
                    i = j + 1
                    continue
                if tok == "RECT" and pt is not None and i + 5 < len(t) and t[i + 1] == "(":
                    d = [float(v) / dbu for v in t[i + 2:i + 6]]
                    add(net, lay, (pt[0] + d[0], pt[1] + d[1], pt[0] + d[2], pt[1] + d[3]))
                    i += 7
                    continue
                if tok in vgeo and pt is not None:
                    for vl, r in vgeo[tok].items():
                        add(net, vl, (pt[0] + r[0], pt[1] + r[1], pt[0] + r[2], pt[1] + r[3]))
                    other = [vl for vl in vgeo[tok] if vl in layers and vl != lay]
                    if other:
                        lay = other[0]
                        width = (rule or {}).get(lay, layers[lay]["width"]) if not special else width
                    i += 1
                    continue
                if tok == "+" and i + 1 < len(t) and t[i + 1] in ("SHAPE", "USE", "SOURCE", "WEIGHT"):
                    i += 3 if t[i + 1] != "SHAPE" else 3
                    continue
                i += 1

    m = re.search(r"^SPECIALNETS \d+ ;(.*?)^END SPECIALNETS", txt, re.M | re.S)
    if m:
        parse_routes(m.group(1), True)
    m = re.search(r"^NETS \d+ ;(.*?)^END NETS", txt, re.M | re.S)
    parse_routes(m.group(1), False)
             
    m = re.search(r"^PINS \d+ ;(.*?)^END PINS", txt, re.M | re.S)
    if m:
        for pd in re.split(r"\n\s*- ", m.group(1))[1:]:
            t = tokens(pd)
            net = t[t.index("NET") + 1] if "NET" in t else t[0]
            if "LAYER" in t and ("PLACED" in t or "FIXED" in t):
                k = t.index("LAYER")
                lay = t[k + 1]
                c = [float(v) / dbu for v in (t[k + 3], t[k + 4], t[k + 7], t[k + 8])]
                p = t.index("PLACED") if "PLACED" in t else t.index("FIXED")
                px, py = float(t[p + 2]) / dbu, float(t[p + 3]) / dbu
                o = t[p + 5]
                if o in ("N", "S", "FN", "FS"):
                    r = (px + min(c[0], -c[2]) if o in ("S", "FN") else px + c[0],
                         py + (min(c[1], -c[3]) if o in ("S", "FS") else c[1]),
                         px + (max(-c[0], c[2]) if o in ("S", "FN") else c[2]),
                         py + (max(-c[1], c[3]) if o in ("S", "FS") else c[3]))
                else:
                    r = (px - max(abs(c[1]), abs(c[3])), py - max(abs(c[0]), abs(c[2])),
                         px + max(abs(c[1]), abs(c[3])), py + max(abs(c[0]), abs(c[2])))
                add(net, lay, r)

                                         
    BIN = 5.0
    bins = {l: {} for l in LAYERS}
    for l in LAYERS:
        for s in shapes[l]:
            for bx in range(int(s[0] // BIN), int(s[2] // BIN) + 1):
                for by in range(int(s[1] // BIN), int(s[3] // BIN) + 1):
                    bins[l].setdefault((bx, by), []).append(s)

    def clear(l, r, net, sp):
        q = (r[0] - sp, r[1] - sp, r[2] + sp, r[3] + sp)
        if q[0] < die[0] or q[1] < die[1] or q[2] > die[2] or q[3] > die[3]:
            return False
        for bx in range(int(q[0] // BIN), int(q[2] // BIN) + 1):
            for by in range(int(q[1] // BIN), int(q[3] // BIN) + 1):
                for s in bins[l].get((bx, by), ()):
                    dx = max(s[0] - r[2], r[0] - s[2], 0.0)
                    dy = max(s[1] - r[3], r[1] - s[3], 0.0)
                                                                           
                    if s[4] == net and dx == 0.0 and dy == 0.0:
                        continue
                    if dx * dx + dy * dy < sp * sp - 1e-9:
                        return False
        return True

    def union_area(rs):
        xs = sorted({v for r in rs for v in (r[0], r[2])})
        a = 0.0
        for x1, x2 in zip(xs, xs[1:]):
            iv = sorted((r[1], r[3]) for r in rs if r[0] <= x1 and r[2] >= x2)
            cov, cur = 0.0, None
            for y1, y2 in iv:
                if cur is None or y1 > cur[1]:
                    if cur:
                        cov += cur[1] - cur[0]
                    cur = [y1, y2]
                else:
                    cur[1] = max(cur[1], y2)
            if cur:
                cov += cur[1] - cur[0]
            a += cov * (x2 - x1)
        return a

    snap = lambda v: round(v / 0.005) * 0.005
    out, nfail = [], 0
    for net, per in net_shapes.items():
        for l, rs in per.items():
            area_min = layers[l]["area"]
            if not area_min:
                continue
                                                                
            n = len(rs)
            parent = list(range(n))

            def find(a):
                while parent[a] != a:
                    parent[a] = parent[parent[a]]
                    a = parent[a]
                return a
            for a in range(n):
                for b in range(a + 1, n):
                    ra, rb = rs[a], rs[b]
                    if ra[0] <= rb[2] and rb[0] <= ra[2] and ra[1] <= rb[3] and rb[1] <= ra[3]:
                        parent[find(a)] = find(b)
            groups = {}
            for a in range(n):
                groups.setdefault(find(a), []).append(rs[a])
            for g in groups.values():
                if union_area(g) >= area_min - 1e-6:
                    continue
                bb = (min(r[0] for r in g), min(r[1] for r in g),
                      max(r[2] for r in g), max(r[3] for r in g))
                horiz = layers[l]["dir"] == "HORIZONTAL"
                sp = layers[l]["space"]
                cands = []
                for along in (horiz, not horiz):
                    w0 = (bb[3] - bb[1]) if along else (bb[2] - bb[0])                   
                    L0 = (bb[2] - bb[0]) if along else (bb[3] - bb[1])
                                                                         
                    for cx_ in (0.0, 0.05, 0.1, 0.14, 0.2):
                        for cf in ((0.5,) if cx_ == 0 else (0.0, 1.0, 0.5)):
                            w = w0 + cx_
                            need = snap(area_min * 1.03 / w + 0.0049)
                            ext = max(need - L0, 0.0)
                            clo = snap(cx_ * cf)
                            chi = cx_ - clo
                            for f in (0.5, 0.0, 1.0, 0.25, 0.75, 0.125, 0.375, 0.625, 0.875):
                                lo = snap(ext * f)
                                hi = max(snap(ext - lo), ext - lo)
                                r = (bb[0] - lo, bb[1] - clo, bb[2] + hi, bb[3] + chi) if along else \
                                    (bb[0] - clo, bb[1] - lo, bb[2] + chi, bb[3] + hi)
                                cands.append(((r[2] - r[0]) * (r[3] - r[1]), len(cands), r))
                                                                      
                cands = [c[2] for c in sorted(cands)]
                for r in cands:
                    if clear(l, r, net, sp):
                        cx = int(round((bb[0] + bb[2]) / 2 * dbu / 5)) * 5
                        cy = int(round((bb[1] + bb[3]) / 2 * dbu / 5)) * 5
                        d = [int(round(v * dbu)) for v in (r[0], r[1], r[2], r[3])]
                        out.append("fix_minarea_patch {%s} %s %d %d %d %d %d %d" % (
                            net, l, cx, cy, d[0] - cx, d[1] - cy, d[2] - cx, d[3] - cy))
                                                             
                        s = (r[0], r[1], r[2], r[3], net)
                        for bx in range(int(s[0] // BIN), int(s[2] // BIN) + 1):
                            for by in range(int(s[1] // BIN), int(s[3] // BIN) + 1):
                                bins[l].setdefault((bx, by), []).append(s)
                        break
                else:
                    nfail += 1
                    sys.stderr.write("fix_minarea: no legal patch for %s on %s at %.3f %.3f\n"
                                     % (net, l, bb[0], bb[1]))
    open(out_path, "w").write("\n".join(out) + "\n")
    print("fix_minarea: %d patches, %d unfixable" % (len(out), nfail))


if __name__ == "__main__":
    main(*sys.argv[1:4])
