import random, sys
sys.path.insert(0, '.')
import slp
from crcdeps import K

def run(seed, eps):
    rnd = random.Random(seed)
    sig = {}
    for k in range(8): sig['x%d' % k] = 1
    targets = {}
    for j in range(32):
        t = set('x%d' % k for k in K[j])
        if j < 24: sig['h%d' % j] = 0; t.add('h%d' % j)
        targets[j] = t
    gates = []; n = 0
    while True:
        cnt = {}
        for t in targets.values():
            if len(t) < 2: continue
            l = sorted(t)
            for a in range(len(l)):
                for b in range(a + 1, len(l)):
                    p = (l[a], l[b]); cnt[p] = cnt.get(p, 0) + 1
        if not cnt: break
        best = max(cnt.values())
        thr = best - 1 if (best > 2 and rnd.random() < eps) else best
        cands = [p for p, c in cnt.items() if c >= thr]
        if best == 1:
            md = min(max(sig[a], sig[b]) for a, b in cands)
            cands = [p for p in cands if max(sig[p[0]], sig[p[1]]) == md]
        elif rnd.random() < 0.7:
            md = min(max(sig[a], sig[b]) for a, b in cands)
            cands = [p for p in cands if max(sig[p[0]], sig[p[1]]) == md]
        a, b = rnd.choice(cands)
        nm = 'g%d' % n; n += 1
        sig[nm] = max(sig[a], sig[b]) + 1
        gates.append((nm, a, b))
        for t in targets.values():
            if a in t and b in t:
                t.discard(a); t.discard(b); t.add(nm)
    outs = {j: next(iter(t)) for j, t in targets.items()}
    return len(gates), max(sig[o] for o in outs.values()), gates, outs

if __name__ == '__main__':
    N = int(sys.argv[1]); eps = float(sys.argv[2]); off = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    best = {}
    for s in range(off, off + N):
        g, d, _, _ = run(s, eps)
        if d not in best or g < best[d][0]:
            best[d] = (g, s)
    print(eps, {d: best[d] for d in sorted(best)})
