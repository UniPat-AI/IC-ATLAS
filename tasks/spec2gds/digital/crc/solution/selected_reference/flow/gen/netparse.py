                                                                        
import re
def parse(path):
    s = open(path).read()
    insts = re.findall(r'sky130_fd_sc_hd__(\w+)\s+(\S+)\s*\((.*?)\);', s, re.S)
    drv = {}; gates = []; flops = {}; nors = []; bufs = {}
    for c, nm, conns in insts:
        pins = dict(re.findall(r'\.(\w+)\(([^)]*)\)', conns))
        pins = {k: v.strip() for k, v in pins.items()}
        if c.startswith('dfxtp'):
            flops[pins['Q']] = (int(re.search(r'\[(\d+)\]', pins['Q']).group(1)) if '[' in pins['Q'] else None, pins['D'], c)
        elif c.startswith(('xor2', 'xnor2')):
            gates.append([pins.get('X', pins.get('Y')), pins['A'], pins['B'], c])
        elif c.startswith('nor2'):
            nors.append((pins['Y'], pins['A'], pins.get('B', pins.get('B_N'))))
        elif c.startswith(('buf', 'clkbuf')):
            bufs[pins['X']] = pins['A']
    return insts, flops, gates, nors, bufs

def to_model(path):
    insts, flops, gates, nors, bufs = parse(path)
    ren = {}
    for q, (k, d, c) in flops.items(): ren[q] = 's%d' % k
    for k in range(8): ren['data_in[%d]' % k] = 'd%d' % k
    r = lambda n: ren.get(n, n)
    G = [(r(y), r(a), r(b), c) for y, a, b, c in gates]
    norin = {y: (a, b) for y, a, b in nors}
    outs = {}
    for q, (k, d, c) in flops.items():
        a, b = norin[d]
        outs[k] = r(b if a in bufs or a == 'rst' else a)
    return G, outs

def topo(G):
    done = set('s%d' % k for k in range(32)) | set('d%d' % k for k in range(8))
    order = []; rem = list(G)
    while rem:
        nxt = [g for g in rem if g[1] in done and g[2] in done]
        if not nxt: raise ValueError('unresolved: %s' % rem[:3])
        for g in nxt: order.append(g); done.add(g[0]); rem.remove(g)
    return order
