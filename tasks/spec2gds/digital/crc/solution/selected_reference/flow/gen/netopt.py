                                                                      
                                                                  
                                             
import math, random, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import netsta, paar2

UP = {'xnor2_1': 'xnor2_2', 'xnor2_2': 'xnor2_4', 'xor2_1': 'xor2_2', 'xor2_2': 'xor2_4',
      'nor2_1': 'nor2_2', 'nor2_2': 'nor2_4', 'nand2_1': 'nand2_2', 'nand2_2': 'nand2_4'}
DN = {v: k for k, v in UP.items()}
TAPS = 40.0

def from_paar(gates, outs):
    m = lambda s: 's%d' % (int(s[1:]) + 8) if s[0] == 'h' else s
    G = [('x%d' % k, 's%d' % k, 'd%d' % k, 'xnor2_1') for k in range(8)]
    G += [(nm, m(a), m(b), 'xnor2_1') for nm, a, b in gates]
    return G, {j: m(o) for j, o in outs.items()}

SOFT_T = 0.03
MU = 0.0                                    
ACAP = 0                                                      
def cost(G, outs, lam):
    e, a, _, ends = netsta.analyze(G, outs)
    sm = e + SOFT_T * math.log(sum(math.exp((v - e) / SOFT_T) for v in ends.values()))
    if ACAP:                                               
        c = lam * math.log(sm) + 0.01 * max(0.0, a - ACAP)
    else:
        c = math.log(a + TAPS) + lam * math.log(sm)
    if MU: c += MU * math.log(netsta.power(G, outs))
    return c, e, a + TAPS

def consumers(G, outs, n):
    c = [('g', i, p) for i, g in enumerate(G) for p in (1, 2) if g[p] == n]
    c += [('o', j, 0) for j, o in outs.items() if o == n]
    return c

def dup(G, outs, i, moved):
    """copy gate i; consumers in `moved` are rewired to the copy"""
    nm, a, b, c = G[i]
    k = 0
    while '%s_d%d' % (nm, k) in {g[0] for g in G}: k += 1
    new = '%s_d%d' % (nm, k)
    G2 = [list(g) for g in G]
    outs2 = dict(outs)
    for kind, idx, p in moved:
        if kind == 'g': G2[idx][p] = new
        else: outs2[idx] = new
    G2.insert(i + 1, [new, a, b, c])
    return [tuple(g) for g in G2], outs2

def nullspace(G, outs):
    """basis of xor/xnor type flips that keep every output's polarity"""
    vec = {}
    for i, (nm, a, b, c) in enumerate(G):
                                                                
        vec[nm] = vec.get(a, 0) if netsta.is_gate(c) else vec.get(a, 0) ^ vec.get(b, 0) ^ (1 << i)
    piv = {}
                                                                                
    keep = [outs[j] for j in sorted(outs)] + [a for nm, a, b, c in G if netsta.is_gate(c)]
    for n in keep:
        v = vec.get(n, 0)
        for pb in sorted(piv, reverse=True):
            if v >> pb & 1: v ^= piv[pb]
        if v:
            pb = v.bit_length() - 1
            for q in list(piv):
                if piv[q] >> pb & 1: piv[q] ^= v
            piv[pb] = v
                                                               
    basis = []
    for f in range(len(G)):
        if f in piv or netsta.is_gate(G[f][3]): continue
        x = 1 << f
        for pb, v in piv.items():
            if v >> f & 1: x |= 1 << pb
        basis.append(x)
    return basis

def flip(G, x):
    sw = lambda c: c.replace('xnor', 'xor') if c.startswith('xnor') else c.replace('xor', 'xnor')
    return [g[:3] + (sw(g[3]),) if x >> i & 1 else g for i, g in enumerate(G)]

def optimize(G, outs, lam=1.0, max_iter=80, dup_min_fo=3, polarity=True):
    best, e, a = cost(G, outs, lam)
    for it in range(max_iter):
        cands = []
        if polarity:
            for x in nullspace(G, outs):
                cands.append((flip(G, x), outs))
        for i, g in enumerate(G):
            for tbl in (UP, DN):
                if g[3] in tbl:
                    G2 = list(G); G2[i] = g[:3] + (tbl[g[3]],); cands.append((G2, outs))
            cs = consumers(G, outs, g[0])
            if len(cs) >= dup_min_fo:
                                                              
                _, _, arr, ends = netsta.analyze(G, outs)
                h = len(cs) // 2
                cands.append(dup(G, outs, i, cs[:h]))
                cands.append(dup(G, outs, i, cs[h:]))
        res = None
        for G2, o2 in cands:
            c2, e2, a2 = cost(G2, o2, lam)
            if c2 < best - 1e-6 and (res is None or c2 < res[0]): res = (c2, G2, o2, e2, a2)
        if res is None: break
        best, G, outs, e, a = res
    return G, outs, best, e, a

if __name__ == '__main__':
    seed = int(sys.argv[1]); eps = float(sys.argv[2]); lam = float(sys.argv[3])
    ng, depth, gates, o = paar2.run(seed, eps)
    G, outs = from_paar(gates, o)
    c0, e0, a0 = cost(G, outs, lam)
    G, outs, c, e, a = optimize(G, outs, lam)
    print('seed %d eps %.2f ng %d depth %d  base e=%.3f a=%.1f -> e=%.3f a=%.1f gates=%d cost=%.4f' %
          (seed, eps, ng, depth, e0, a0, e, a, len(G), c))

def undup(G, outs, i):
    """merge duplicate gate i (name *_dN) back into its original"""
    nm = G[i][0]
    orig = nm.rsplit('_d', 1)[0]
    pol = {}
    for g in G:
        if netsta.is_gate(g[3]): pol[g[0]] = pol.get(g[1], 0) ^ 1
        else: pol[g[0]] = pol.get(g[1], 0) ^ pol.get(g[2], 0) ^ g[3].startswith('xnor')
    if orig not in pol or pol[orig] != pol[nm]:
        return None, None
    G2 = [g for k, g in enumerate(G) if k != i]
    G2 = [(g[0], orig if g[1] == nm else g[1], orig if g[2] == nm else g[2], g[3]) for g in G2]
    return G2, {j: (orig if o == nm else o) for j, o in outs.items()}

def anneal(G, outs, lam=1.0, iters=20000, T0=0.01, T1=0.0002, seed=0, allow_dup=True):
    rnd = random.Random(seed)
    cur, e, a = cost(G, outs, lam)
    best = (cur, G, outs, e, a)
    basis = nullspace(G, outs)
    for it in range(iters):
        T = T0 * (T1 / T0) ** (it / iters)
        r = rnd.random()
        if r < 0.45:
            i = rnd.randrange(len(G)); g = G[i]
            tbl = UP if (rnd.random() < 0.5 and g[3] in UP) or g[3] not in DN else DN
            G2 = list(G); G2[i] = g[:3] + (tbl[g[3]],); o2 = outs
        elif netsta.RST_Q and r < 0.52:                                          
            ri = [i for i, g in enumerate(G) if netsta.is_gate(g[3])]
            i = rnd.choice(ri); g = G[i]
            G2 = list(G); G2[i] = netsta.toggle(g); o2 = outs
        elif r < 0.85:
            G2 = flip(G, rnd.choice(basis)); o2 = outs
        elif allow_dup and r < 0.93:
            i = rnd.randrange(len(G)); cs = consumers(G, outs, G[i][0])
            if len(cs) < 2: continue
            rnd.shuffle(cs); k = rnd.randrange(1, len(cs))
            G2, o2 = dup(G, outs, i, cs[:k])
        elif allow_dup:
            ds = [i for i, g in enumerate(G) if '_d' in g[0]]
            if not ds: continue
            G2, o2 = undup(G, outs, rnd.choice(ds))
            if G2 is None: continue
        else:
            continue
        c2, e2, a2 = cost(G2, o2, lam)
        if c2 < cur or rnd.random() < math.exp((cur - c2) / T):
            if len(G2) != len(G): basis = nullspace(G2, o2)
            G, outs, cur = G2, o2, c2
            if c2 < best[0]: best = (c2, G, outs, e2, a2)
    return best[1], best[2], best[0], best[3], best[4]

def polish(G, outs, lam):
    """steepest descent over single resize / null-space flip moves"""
    cur = cost(G, outs, lam)[0]
    while True:
        best = None
        cands = [flip(G, x) for x in nullspace(G, outs)]
        for i, g in enumerate(G):
            for tbl in (UP, DN):
                if g[3] in tbl:
                    G2 = list(G); G2[i] = g[:3] + (tbl[g[3]],); cands.append(G2)
            if netsta.RST_Q and netsta.is_gate(g[3]):
                G2 = list(G); G2[i] = netsta.toggle(g); cands.append(G2)
        for G2 in cands:
            c2 = cost(G2, outs, lam)[0]
            if c2 < cur - 1e-7 and (best is None or c2 < best[0]): best = (c2, G2)
        if best is None: return G
        cur, G = best
