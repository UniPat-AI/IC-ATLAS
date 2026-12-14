                                                                            
import re, bisect, pickle, os
LIB = '/app/pdk/lib/sky130_fd_sc_hd__tt_025C_1v80.lib'
CACHE = '/tmp/libmodel2.pkl'
CELLS = ['xor2_1', 'xnor2_1', 'xor2_2', 'xnor2_2', 'xor2_4', 'xnor2_4', 'inv_4', 'nor2_1', 'nor2_2', 'nor2_4',
         'nand2_1', 'nand2_2', 'nand2_4', 'inv_2',
         'dfxtp_1', 'dfxtp_2', 'dfxtp_4', 'buf_1', 'buf_2', 'clkbuf_1', 'inv_1',
         'nand2b_1', 'nand2b_2', 'nand2b_4', 'nor2b_1', 'nor2b_2', 'nor2b_4',
         'and2b_1', 'and2b_2', 'and2b_4', 'or2b_1', 'or2b_2', 'or2b_4']

def _group(s, i):
                                                   
    d = 0
    while True:
        c = s[i]
        if c == '{': d += 1
        elif c == '}':
            d -= 1
            if d == 0: return i + 1
        i += 1

def _nums(t):
    return [float(x) for x in re.findall(r'[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?', t)]

def _table(body, name):
    m = re.search(name + r'\s*\(\s*"?\w+"?\s*\)\s*\{', body)
    if not m: return None
    e = _group(body, m.end() - 1); t = body[m.end():e]
    i1 = _nums(re.search(r'index_1\s*\(([^)]*)\)', t).group(1))
    m2 = re.search(r'index_2\s*\(([^)]*)\)', t)
    v = _nums(re.search(r'values\s*\((.*?)\)\s*;', t, re.S).group(1))
    if not m2: return (i1, [0.0, 1.0], [[x, x] for x in v])
    i2 = _nums(m2.group(1))
    return (i1, i2, [v[r * len(i2):(r + 1) * len(i2)] for r in range(len(i1))])

def load():
    if os.path.exists(CACHE): return pickle.load(open(CACHE, 'rb'))
    s = open(LIB).read(); M = {}
    for c in CELLS:
        m = re.search(r'cell\s*\(\s*"?sky130_fd_sc_hd__%s"?\s*\)\s*\{' % c, s)
        e = _group(s, m.end() - 1); body = s[m.end():e]
        cell = {'area': float(re.search(r'area\s*:\s*([\d.]+)', body).group(1)), 'pins': {}, 'arcs': {}}
        for pm in re.finditer(r'\n\s*pin\s*\(\s*"?(\w+)"?\s*\)\s*\{', body):
            pe = _group(body, pm.end() - 1); pb = body[pm.end():pe]; pn = pm.group(1)
            cm = re.search(r'\n\s*capacitance\s*:\s*([\d.]+)', pb)
            if cm: cell['pins'][pn] = float(cm.group(1))
            for tm in re.finditer(r'timing\s*\(\s*\)\s*\{', pb):
                te = _group(pb, tm.end() - 1); tb = pb[tm.end():te]
                rp = re.search(r'related_pin\s*:\s*"?(\w+)"?', tb).group(1)
                tt = re.search(r'timing_type\s*:\s*"?(\w+)"?', tb)
                tt = tt.group(1) if tt else 'combinational'
                g = {k: _table(tb, k) for k in
                    ('cell_rise', 'cell_fall', 'rise_transition', 'fall_transition', 'rise_constraint', 'fall_constraint')}
                ts = re.search(r'timing_sense\s*:\s*"?(\w+)"?', tb)
                g['sense'] = ts.group(1) if ts else 'non_unate'
                cell['arcs'].setdefault((rp, pn, tt), []).append(g)
        M[c] = cell
    pickle.dump(M, open(CACHE, 'wb')); return M

def lut(t, x, y):
    i1, i2, v = t
    def seg(ix, a):
        k = min(max(bisect.bisect_right(ix, a) - 1, 0), len(ix) - 2)
        return k, (a - ix[k]) / (ix[k + 1] - ix[k])
    r, fr = seg(i1, x); c, fc = seg(i2, y)
    return (v[r][c] * (1 - fr) * (1 - fc) + v[r + 1][c] * fr * (1 - fc) +
            v[r][c + 1] * (1 - fr) * fc + v[r + 1][c + 1] * fr * fc)

if __name__ == '__main__':
    M = load()
    for c in M:
        print(c, M[c]['area'], M[c]['pins'], list(M[c]['arcs'].keys())[:6])
    for c in M:
        print(c, {k: len(v) for k, v in M[c]['arcs'].items()})

def arc(M, c, pin, sl, ld):
    """worst (delay, out slew) over all timing groups pin->output, rise/fall"""
    out = 'Q' if c.startswith('df') else ('X' if c.startswith(('xor', 'buf', 'clkbuf', 'and', 'or')) else 'Y')
    tt = 'rising_edge' if c.startswith('df') else 'combinational'
    d = s = 0.0
    for a in M[c]['arcs'][(pin, out, tt)]:
        for k in ('cell_rise', 'cell_fall'):
            if a[k]: d = max(d, lut(a[k], sl, ld))
        for k in ('rise_transition', 'fall_transition'):
            if a[k]: s = max(s, lut(a[k], sl, ld))
    return d, s

def arc_rf(M, c, pin, arr, slew, ld):
    """rise/fall propagation through all timing groups pin->output.
    arr, slew: (rise, fall) at the input.  returns (arr_r, arr_f), (slew_r, slew_f)"""
    out = 'Q' if c.startswith('df') else ('X' if c.startswith(('xor', 'buf', 'clkbuf', 'and', 'or')) else 'Y')
    tt = 'rising_edge' if c.startswith('df') else 'combinational'
    ar = af = sr = sf = -1e9
    for a in M[c]['arcs'][(pin, out, tt)]:
        sense = a['sense']
        srcs_r = {'positive_unate': [0], 'negative_unate': [1]}.get(sense, [0, 1])
        srcs_f = {'positive_unate': [1], 'negative_unate': [0]}.get(sense, [0, 1])
        if tt == 'rising_edge': srcs_r = srcs_f = [0]
        for i in srcs_r:
            ar = max(ar, arr[i] + lut(a['cell_rise'], slew[i], ld)); sr = max(sr, lut(a['rise_transition'], slew[i], ld))
        for i in srcs_f:
            af = max(af, arr[i] + lut(a['cell_fall'], slew[i], ld)); sf = max(sf, lut(a['fall_transition'], slew[i], ld))
    return (ar, af), (sr, sf)
