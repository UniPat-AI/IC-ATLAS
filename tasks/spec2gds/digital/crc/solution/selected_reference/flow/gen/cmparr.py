                                                                             
import sys, re
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import rtlnet, netsta
G, outs = rtlnet.read(sys.argv[1])
fv = open(sys.argv[3]).read()
qnet = {m.group(2): int(m.group(1)) for m in re.finditer(r'assign crc_out\[(\d+)\] = \\?(\S+) ;', fv)}
real = {}
for l in open(sys.argv[2]):
    a = l.split()
    inst, pin = a[1].rsplit('/', 1)
    node = None
    m = re.match(r'u_(\w+?)\.', inst)
    if m and pin in 'XY': node = m.group(1)
    if pin == 'Q' and a[2] in qnet: node = 's%d' % qnet[a[2]]
    if node: real[node] = (float(a[3]), float(a[4]), float(a[5]) * 1e3, float(a[6]) * 1e3, float(a[7]) * 1e3)
e, area, arr, ends = netsta.analyze(G, outs)
cons = {}
for nm, a, b, c in G:
    cons.setdefault(a, []).append(nm); cons.setdefault(b, []).append(nm)
for o in outs.values(): cons.setdefault(o, []).append('nor')
cell = {g[0]: g[3] for g in G}
tot = 0
for n in sorted(real, key=lambda n: max(real[n][:2])):
    r = real[n]; m = arr[n]; fo = len(cons.get(n, []))
    print('%-8s %-8s fo=%d real r/f %.3f %.3f  model %.3f %.3f  d=%+.3f  wire %.1f fF (model %.1f) pin %.1f' % (
        n, cell.get(n, 'dff'), fo, r[0], r[1], m[0], m[1], max(m) - max(r[:2]), r[4], netsta.wire(fo) * 1e3, r[3]))
