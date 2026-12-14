                                                                             
                                                                  
                                              
import random, sys, json
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from crcdeps import K

def run(seed, maxdepth=4, mode=0):
    rnd = random.Random(seed)
                                                        
    sig = {}
    for k in range(8): sig['x%d' % k] = (1, None)
    targets = {}
    for j in range(32):
        t = set('x%d' % k for k in K[j])
        if j < 24:
            sig['h%d' % j] = (0, None); t.add('h%d' % j)
        targets[j] = t
    gates = []
    n = 0
    while True:
                     
        cnt = {}
        for j, t in targets.items():
            if len(t) < 2: continue
            l = sorted(t)
            for a in range(len(l)):
                for b in range(a + 1, len(l)):
                    p = (l[a], l[b]); cnt[p] = cnt.get(p, 0) + 1
        if not cnt: break
        best = max(cnt.values())
        cands = [p for p, c in cnt.items() if c == best]
        if best == 1 or mode == 1:
                                                                    
            md = min(max(sig[a][0], sig[b][0]) for a, b in cands)
            cands = [p for p in cands if max(sig[p[0]][0], sig[p[1]][0]) == md]
        else:
                                                 
            md = min(max(sig[a][0], sig[b][0]) for a, b in cands)
            sh = [p for p in cands if max(sig[p[0]][0], sig[p[1]][0]) == md]
            if rnd.random() < 0.8: cands = sh
        a, b = rnd.choice(cands)
        nm = 'g%d' % n; n += 1
        sig[nm] = (max(sig[a][0], sig[b][0]) + 1, None)
        gates.append((nm, a, b))
        for j, t in targets.items():
            if a in t and b in t:
                t.discard(a); t.discard(b); t.add(nm)
    outs = {j: next(iter(t)) for j, t in targets.items()}
    depth = max(sig[o][0] for o in outs.values())
    return len(gates), depth, gates, outs, sig

if __name__ == '__main__':
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    best = {}
    for s in range(N):
        g, d, gates, outs, sig = run(s)
        if d not in best or g < best[d][0]:
            best[d] = (g, s)
    for d in sorted(best): print('depth', d, 'gates(after x)', best[d][0], 'seed', best[d][1])
