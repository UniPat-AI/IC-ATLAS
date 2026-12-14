                                                                            
                                                                              
import re, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import netsta

def sig(s):
    m = re.match(r'(crc_q|data_in)\[(\d+)\]', s)
    if m: return ('s' if m.group(1) == 'crc_q' else 'd') + m.group(2)
    return s

def parse(path):
    G, outs = [], {}
    for line in open(path):
        m = re.search(r'lfsr_crc_r2 #\(\.NAND\((\d)\), \.X\((\d)\)\) u_\w+ \(\.a\(([^)]+\]?)\), \.r\((\w+)\), \.y\((\w+)\)\)', line)
        if m:
            G.append((m.group(5), sig(m.group(3)), m.group(4), ('nand2_' if m.group(1) == '1' else 'nor2_') + m.group(2)))
            continue
        m = re.search(r'lfsr_crc_x2 #\(\.INV\((\d)\), \.X\((\d)\)\) u_\w+ \(\.a\(([^)]+\]?)\), \.b\(([^)]+\]?)\), \.y\((\w+)\)\)', line)
        if m:
            G.append((m.group(5), sig(m.group(3)), sig(m.group(4)), ('xnor2_' if m.group(1) == '1' else 'xor2_') + m.group(2)))
            continue
        m = re.search(r'assign nxt\[(\d+)\] = (\w+);', line)
        if m: outs[int(m.group(1))] = m.group(2)
        m = re.search(r'sky130_fd_sc_hd__(\w+) u_(rq\w*) ', line)
        if m: netsta.DRV[m.group(2)] = m.group(1)
    return G, outs

if __name__ == '__main__':
    for p in sys.argv[1:]:
        G, outs = parse(p)
        e, a, _, _ = netsta.analyze(G, outs)
        print(p, len(G), round(e, 3), round(a, 1), '%.4e' % netsta.power(G, outs))
