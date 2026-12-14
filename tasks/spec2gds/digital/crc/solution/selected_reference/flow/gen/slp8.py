                                                                              
                                                                               
 
                                                                                 
                                                                          
                                                                               
                                                                            
                                                                            
                                                                           
                                                                        
                                           
                                       
import sys, math, random
import numpy as np
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from crcdeps import K

DEPTH = 4
CAP = 1 << DEPTH
INF = 99
TGT = [sum(1 << k for k in K[j]) for j in range(32)]
HAS_H = [j < 24 for j in range(32)]
IDX = np.arange(256)

def levels(pool):
    """minimal level of every pool vector (dict vec -> level), None if some
    element cannot be derived as the xor of two others"""
    lv = {1 << k: 1 for k in range(8)}
    rest = [v for v in pool if v not in lv]
    changed = True
    while changed:
        changed = False
        for v in rest:
            best = lv.get(v, INF)
            for a in lv:
                b = a ^ v
                if b in lv and b != a:
                    l = max(lv[a], lv[b]) + 1
                    if l < best: best = l
            if best < lv.get(v, INF):
                lv[v] = best; changed = True
    if len(lv) != len(pool): return None
    return lv

def table(lv):
    """dp[w, v] = min number of pool elements xoring to v with sum 2^level <= w"""
    dp = np.full((CAP + 1, 256), INF, dtype=np.int16)
    dp[:, 0] = 0
    for v, l in lv.items():
        w = 1 << l
        if w > CAP: continue
        sh = dp[:CAP + 1 - w][:, IDX ^ v] + 1
        dp[w:] = np.minimum(dp[w:], sh)
    return dp

def cost(pool):
    lv = levels(pool)
    if lv is None: return None
    dp = table(lv)
    tot = len(pool) - 8
    for j in range(32):
        if HAS_H[j]:
            m = dp[CAP - 1, TGT[j]]
            tot += m                                            
        else:
            m = dp[CAP, TGT[j]]
            tot += m - 1
    return tot

def anneal(seed, iters=4000, T0=1.0, T1=0.05):
    rnd = random.Random(seed)
    pool = set(1 << k for k in range(8))
    cur = cost(pool)
    best = (cur, set(pool))
    for it in range(iters):
        T = T0 * (T1 / T0) ** (it / iters)
        p2 = set(pool)
        r = rnd.random()
        extra = [v for v in pool if v & (v - 1)]
        if r < 0.5 or not extra:
            a, b = rnd.sample(sorted(pool), 2)
            if a ^ b in pool: continue
            p2.add(a ^ b)
        elif r < 0.8:
            p2.discard(rnd.choice(extra))
        else:            
            p2.discard(rnd.choice(extra))
            a, b = rnd.sample(sorted(p2), 2)
            if a ^ b in p2: continue
            p2.add(a ^ b)
        c2 = cost(p2)
        if c2 is None: continue
        if c2 <= cur or rnd.random() < math.exp((cur - c2) / T):
            pool, cur = p2, c2
            if c2 < best[0]: best = (c2, set(p2))
    return best

def decompose(dp, lv, v, w):
    """pool elements (vec, level) xoring to v within weight w, min count"""
    items = sorted(lv.items())
                                                
    tabs = [None] * (len(items) + 1)
    d = np.full((CAP + 1, 256), INF, dtype=np.int16); d[:, 0] = 0
    tabs[0] = d
    for i, (e, l) in enumerate(items):
        ww = 1 << l
        d = d.copy()
        if ww <= CAP:
            d[ww:] = np.minimum(d[ww:], tabs[i][:CAP + 1 - ww][:, IDX ^ e] + 1)
        tabs[i + 1] = d
    out = []
    for i in range(len(items), 0, -1):
        if tabs[i][w, v] == tabs[i - 1][w, v]: continue
        e, l = items[i - 1]
        out.append((e, l)); v ^= e; w -= 1 << l
    assert v == 0
    return out

def build(pool):
    """explicit gates (name, a, b) over leaves x<k>/h<j> + outs, like paar2.run"""
    lv = levels(pool)
    dp = table(lv)
    name = {1 << k: 'x%d' % k for k in range(8)}
    sig = {('x%d' % k): 1 for k in range(8)}
    for j in range(24): sig['h%d' % j] = 0
    gates = []
    n = [0]
    def gate(a, b):
        nm = 'g%d' % n[0]; n[0] += 1
        gates.append((nm, a, b)); sig[nm] = max(sig[a], sig[b]) + 1
        return nm
    for v in sorted((v for v in pool if v not in name), key=lambda v: lv[v]):
        for a in sorted(name):
            b = a ^ v
            if b in name and max(lv[a], lv[b]) + 1 == lv[v]:
                name[v] = gate(name[a], name[b]); break
    outs = {}
    for j in range(32):
        w = CAP - 1 if HAS_H[j] else CAP
        parts = [name[e] for e, l in decompose(dp, lv, TGT[j], w)]
        if HAS_H[j]: parts.append('h%d' % j)
                                                                                
        while len(parts) > 1:
            parts.sort(key=lambda s: sig[s])
            a, b = parts.pop(0), parts.pop(0)
            parts.append(gate(a, b))
        outs[j] = parts[0]
    depth = max(sig[o] for o in outs.values())
    return len(gates), depth, gates, outs

def run(seed, iters=4000):
    c, pool = anneal(seed, iters)
    g = build(pool)
    assert g[0] == c, (g[0], c)
    return g

if __name__ == '__main__':
    seed = int(sys.argv[1]); iters = int(sys.argv[2]) if len(sys.argv) > 2 else 4000
    ng, d, gates, outs = run(seed, iters)
    print(seed, ng, d)
