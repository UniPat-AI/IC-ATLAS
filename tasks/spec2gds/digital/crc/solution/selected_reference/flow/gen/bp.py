                                                                              
                                                              
import random, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from crcdeps import K

TGT = {}
for j in range(32):
    m = sum(1 << k for k in K[j])
    TGT.setdefault(m, []).append(j)
TARGETS = [m for m in TGT if bin(m).count('1') >= 2]

def dists(base):
                                                                         
    INF = 99
    d = [INF] * 256
    d[0] = -1
    frontier = [0]
    lvl = -1
    while frontier:
        lvl += 1
        nf = []
        for f in frontier:
            for b in base:
                g = f ^ b
                if d[g] == INF:
                    d[g] = lvl; nf.append(g)
        frontier = nf
    return d

def tdepth(m, depth, last):
                                                              
    js = TGT[m]
    a, b = last[m]
    da, db = depth[a], depth[b]
    res = {}
    for j in js:
        if j >= 24: res[j] = depth[m]
        else:
            if bin(m).count('1') == 1: res[j] = depth[m] + 1
            elif len(js) > 1: res[j] = depth[m] + 1                        
            else: res[j] = max(da, db) + 1 if da != db else da + 2
    return res

def run(seed, maxd=4, noise=0.0):
    rnd = random.Random(seed)
    base = [1 << k for k in range(8)]
    depth = {1 << k: 1 for k in range(8)}
    last = {}
    gates = []
    remaining = set(TARGETS)
    while remaining:
        d = dists(base)
                                                                          
        bestc = None
        cands = []
        for i in range(len(base)):
            for k2 in range(i + 1, len(base)):
                a, b = base[i], base[k2]
                m = a ^ b
                if m in depth: continue
                nd = max(depth[a], depth[b]) + 1
                if nd > maxd: continue
                if m in remaining:
                                                     
                    shared = len(TGT[m]) > 1 or any(j >= 24 for j in TGT[m])
                    lim = maxd if all(j >= 24 for j in TGT[m]) else (maxd - 1)
                    if nd <= lim or (not shared and (depth[a] != depth[b] and nd <= maxd)) or (not shared and max(depth[a], depth[b]) <= maxd - 2):
                        cands.append((-1000, 0, a, b, nd)); continue
                    else:
                        continue
                if nd > maxd - 1: continue
                nb = base + [m]
                                                                         
                tot = 0
                for t in remaining:
                    tot += min(d[t], d[t ^ m] + 1)
                cands.append((tot + rnd.random() * noise, -bin(m).count('1') + nd * 0.3, a, b, nd))
        if not cands:
            return None
        cands.sort(key=lambda c: (c[0], c[1]))
        top = [c for c in cands if c[0] == cands[0][0] and c[1] == cands[0][1]]
        c = rnd.choice(top) if rnd.random() < 0.9 else rnd.choice(cands[:5])
        _, _, a, b, nd = c
        m = a ^ b
        base.append(m); depth[m] = nd; last[m] = (a, b); gates.append((m, a, b))
        remaining.discard(m)
    od = {}
    for m in TGT:
        if bin(m).count('1') == 1:
            for j in TGT[m]: od[j] = 2
        else:
            od.update(tdepth(m, depth, last))
    return len(gates), max(od.values()), gates, od

if __name__ == '__main__':
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    best = None
    for s in range(N):
        r = run(s, noise=float(sys.argv[2]) if len(sys.argv) > 2 else 0.0)
        if r is None: continue
        g, dmax, gates, od = r
        if dmax <= 4 and (best is None or g < best[0]):
            best = (g, s); print('seed', s, 'xgates', g, 'total xor', g + 8 + 24, 'depth', dmax, flush=True)
