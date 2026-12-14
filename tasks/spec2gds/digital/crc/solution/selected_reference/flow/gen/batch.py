import sys, multiprocessing as mp
sys.path.insert(0, '/app/flow/gen')
import paar2, netopt
def job(args):
    seed, eps, lam = args
    ng, depth, gates, o = paar2.run(seed, eps)
    if depth > 4 or ng > int(sys.argv[4]): return None
    G, outs = netopt.from_paar(gates, o)
    c0, e0, a0 = netopt.cost(G, outs, lam)
    G, outs, c, e, a = netopt.optimize(G, outs, lam)
    return (round(c, 4), round(e, 3), round(a, 1), len(G), seed, eps, round(e0, 3), ng)
if __name__ == '__main__':
    n0, n1, lam = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
    jobs = [(s, eps, lam) for s in range(n0, n1) for eps in (0.0, 0.3, 0.6)]
    with mp.Pool(40) as p:
        res = [r for r in p.imap_unordered(job, jobs) if r]
    res.sort()
    for r in res[:25]: print(r)
    print('n', len(res))
