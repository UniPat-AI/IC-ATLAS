import sys
sys.path.insert(0, '/app/flow/gen')
import netsta
def show(G, outs, n=3):
    e, a, arr, ends = netsta.analyze(G, outs)
    dr = {g[0]: g for g in G}
    fo = {}
    for g in G:
        for p in (1, 2): fo[g[p]] = fo.get(g[p], 0) + 1
    for o in outs.values(): fo[o] = fo.get(o, 0) + 1
    for j in sorted(ends, key=lambda j: -ends[j])[:n]:
        path = []; x = outs[j]
        while x in dr:
            g = dr[x]; path.append('%s(%s fo%d %.3f)' % (x, g[3].replace('xnor2', 'xn').replace('xor2', 'x'), fo[x], max(arr[x])))
            x = g[1] if max(arr[g[1]]) > max(arr[g[2]]) else g[2]
        path.append('%s(fo%d %.3f)' % (x, fo.get(x, 0), max(arr[x])))
        print('end %d %.3f: %s' % (j, ends[j], ' <- '.join(path)))
    import collections
    print('fanout hist', sorted(collections.Counter(fo[g[0]] for g in G).items()), 'cells', sorted(collections.Counter(g[3] for g in G).items()))
