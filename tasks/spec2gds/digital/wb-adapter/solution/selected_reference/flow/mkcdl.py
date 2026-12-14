                                                                                              
                                                                        
                                                                         
import re, sys
top = open(sys.argv[1]).read().replace('\n+', ' ')
masters = open('/app/pdk/cdl/sky130hd.cdl').read()
subs = {m.group(1): m.group(0) for m in re.finditer(r'\.SUBCKT (\S+).*?\n\.ENDS[^\n]*\n', masters, re.S)}
pins = {k: v.replace('\n+', ' ').split('\n')[0].split()[2:] for k, v in subs.items()}
lines = []
for l in top.splitlines():
    if re.search(r'sky130_fd_sc_hd__(tapvpwrvgnd|fill|decap)\w*\s*$', l):
        continue
    t = l.split()
    if t and t[0].startswith('X') and t[-1] in pins:
        nets = t[1:-1]
        for i, p in enumerate(pins[t[-1]]):
            if p == 'VNB':
                nets[i] = 'VNB'
        l = ' '.join([t[0]] + nets + [t[-1]])
    lines.append(l)
used = set(re.findall(r'(sky130_fd_sc_hd__\w+)\s*$', "\n".join(lines), re.M))
out = "".join(subs[u] for u in sorted(used)) + "\n".join(lines) + "\n"
open(sys.argv[2], 'w').write(out)
print("masters used:", len(used))
