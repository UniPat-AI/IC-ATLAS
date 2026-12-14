                                                                       
import re
def _sig(s):
    m = re.match(r'crc_q\[(\d+)\]', s)
    if m: return 's' + m.group(1)
    m = re.match(r'data_in\[(\d+)\]', s)
    if m: return 'd' + m.group(1)
    return s
def read(path):
    G, outs = [], {}
    for l in open(path):
        m = re.search(r'lfsr_crc_x2 #\(\.INV\((\d)\), \.X\((\d)\)\) u_(\w+) \(\.a\(([^)]*)\), \.b\(([^)]*)\), \.y', l)
        if m:
            G.append((m.group(3), _sig(m.group(4)), _sig(m.group(5)),
                      ('xnor2_' if m.group(1) == '1' else 'xor2_') + m.group(2)))
        m = re.search(r'assign nf\[(\d+)\] = (\w+);', l)
        if m: outs[int(m.group(1))] = m.group(2)
    return G, outs
