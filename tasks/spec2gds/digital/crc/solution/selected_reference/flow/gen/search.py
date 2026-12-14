import sys, random
sys.path.insert(0, '.')
import paar2, evalnet
N = int(sys.argv[1]); off = int(sys.argv[2])
res = []
for s in range(off, off + N):
    for eps in (0.0, 0.3, 0.6):
        g, d, gates, outs = paar2.run(s, eps)
        if d > 4: continue
        t, fo = evalnet.model(gates, outs)
        res.append((g, round(t, 3), max(v for k, v in fo.items() if not k.startswith('h')), s, eps))
        
res.sort()
best = {}
for r in res:
    if r[0] not in best or r[1] < best[r[0]][1]: best[r[0]] = r
for g in sorted(best): print(best[g])
