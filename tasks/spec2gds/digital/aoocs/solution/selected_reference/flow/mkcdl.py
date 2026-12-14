                                                                           
                                                                            
                                                                 
import re, sys
des, pdk, out = sys.argv[1:4]
join = lambda t: re.sub(r'\n\+', ' ', t)
subs, cur = {}, None
for l in join(open(pdk).read()).split('\n'):
    m = re.match(r'\.subckt\s+(\S+)', l, re.I)
    if m: cur = m.group(1); subs[cur] = []
    if cur: subs[cur].append(l)
    if re.match(r'\.ends', l, re.I): cur = None
lines = [l for l in join(open(des).read()).split('\n')
         if not l.rstrip().endswith('sky130_fd_sc_hd__tapvpwrvgnd_1')]
used = sorted({l.split()[-1] for l in lines if l[:1] in ('x', 'X')} & subs.keys())
with open(out, 'w') as f:
    for c in used: f.write('\n'.join(subs[c]) + '\n\n')
    f.write('\n'.join(lines) + '\n')
print('mkcdl: %d cell subckts' % len(used))

                                                                            
                                                                        
                                                               
if len(sys.argv) > 4:
    pins = {c: subs[c][0].split()[2:] for c in subs}
    res = []
    for l in lines:
        t = l.split()
        if t and t[0][:1] in 'xX' and t[-1] in pins and 'VNB' in pins[t[-1]]:
            k = pins[t[-1]].index('VNB')
            if len(t) - 2 == len(pins[t[-1]]):
                t[1 + k] = 'VNB'; l = ' '.join(t)
        res.append(l)
    with open(sys.argv[4], 'w') as f:
        for c in used: f.write('\n'.join(subs[c]) + '\n\n')
        f.write('\n'.join(res) + '\n')
