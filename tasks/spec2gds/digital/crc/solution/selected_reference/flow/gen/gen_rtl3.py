                                                                             
                                                  
 
                                                                   
                                                        
                                                        
                                                                             
                                                                               
                                                                             
                                                                        
                                                                         
                               
 
                                                                               
                                                              
                                                                                                               
import sys, os
os.environ['RST_MODE'] = 'gate'
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import paar2, netopt, netsta, gen_rtl2

MASK = 0xFFFFFFFF
def nxt(crc, d):
    return (~gen_rtl2.step(~crc & MASK, d)) & MASK

def reset_state():
    """v with nxt(v, 0) == 0 (nxt(., 0) is affine and bijective)"""
    c0 = nxt(0, 0)
    cols = [nxt(1 << i, 0) ^ c0 for i in range(32)]                
                                                            
    rows = [(cols[i], 1 << i) for i in range(32)]
    basis = {}
    for v, w in rows:
        while v:
            p = v.bit_length() - 1
            if p not in basis: basis[p] = (v, w); break
            v ^= basis[p][0]; w ^= basis[p][1]
    t, sel = c0, 0
    while t:
        p = t.bit_length() - 1
        t ^= basis[p][0]; sel ^= basis[p][1]
    assert nxt(sel, 0) == 0
    return sel

                                                                        
                                                            
RQ_SPLIT = netsta.RQ_SPLIT
def gate(nm, sig, e, h=False):
    if netsta.RST_Q:
        sfx = 'h' if h and RQ_SPLIT else ''
        return (nm, sig, 'rq' + sfx, 'nor2_1') if e else (nm, sig, 'rqn' + sfx, 'nand2_1')
    return (nm, sig, 'rst', 'nor2_1') if e else (nm, sig, 'rstn', 'nand2_1')

def pick_drivers(G, outs, lam, rounds=2):
    """choose the driver cell of every rq/rqn role by the netopt cost"""
    for _ in range(rounds):
        for r in netsta.q_roles(G):
            best = None
            for c in netsta.DRV_OPTS[r]:
                netsta.DRV[r] = c
                v = netopt.cost(G, outs, lam)[0]
                if best is None or v < best[0]: best = (v, c)
            netsta.DRV[r] = best[1]

                                                                             
                                                                               
                                                                              
                              
XGATE = os.environ.get('XGATE', 'nat')
FLIP = set()                                          
def build(mode, gates, outs):
    v = reset_state()
    G = []
    for k in range(8):
        if mode == 'x':
            e = v >> k & 1
            if (XGATE == 'nor' and not e) or (XGATE == 'nand' and e):
                FLIP.add('xr%d' % k); e ^= 1
            G.append(('xr%d' % k, 's%d' % k, 'd%d' % k, 'xor2_1'))
            G.append(gate('x%d' % k, 'xr%d' % k, e))
        else:
            G.append(gate('sg%d' % k, 's%d' % k, v >> k & 1))
            G.append(gate('dg%d' % k, 'd%d' % k, 0))
            G.append(('x%d' % k, 'sg%d' % k, 'dg%d' % k, 'xor2_1'))
    for j in range(24):
        G.append(gate('h%d' % j, 's%d' % (j + 8), v >> (j + 8) & 1, True))
    G += [(nm, a, b, 'xor2_1') for nm, a, b in gates]
    return G, dict(outs)

def polarity_rows(G, outs):
    """per output: (mask over xor/xnor gate indices, constant inversion)"""
    vec, cst = {}, {}
    for i, (nm, a, b, c) in enumerate(G):
        if netsta.is_gate(c):
            vec[nm], cst[nm] = vec.get(a, 0), cst.get(a, 0) ^ 1
        else:
            vec[nm] = vec.get(a, 0) ^ vec.get(b, 0) ^ (1 << i)
            cst[nm] = cst.get(a, 0) ^ cst.get(b, 0)
    return vec, cst

def assign_polarity(G, outs, check_only=False):
    """xor/xnor per gate so that outs[j] = next_j (D of flop j)"""
    c0 = nxt(0, 0)
    vec, cst = polarity_rows(G, outs)
    tgt = {j: ((c0 >> j) & 1) ^ cst[outs[j]] for j in outs}
                                                                              
                                          
    for nm, a, b, c in G:
        if netsta.is_gate(c) and a in vec: tgt[a] = cst[a] ^ (a in FLIP)
    node = lambda j: outs[j] if j in outs else j
    if not check_only:
        piv = []
        for j in sorted(outs) + [k for k in tgt if k not in outs]:
            v, r = vec[node(j)], tgt[j]
            for pv, pr, pb in piv:
                if v >> pb & 1: v ^= pv; r ^= pr
            if v == 0:
                if r: raise ValueError('polarity system inconsistent')
                continue
            piv.append((v, r, v.bit_length() - 1))
        t = [1] * len(G)
        for v, r, pb in sorted(piv, key=lambda x: x[2]):
            s = r
            for i in range(pb):
                if v >> i & 1: s ^= t[i]
            t[pb] = s
        G = [g if netsta.is_gate(g[3]) else
             (g[0], g[1], g[2], ('xnor2_' if t[i] else 'xor2_') + g[3].split('_')[1])
             for i, g in enumerate(G)]
    for j in tgt:
        v = vec[node(j)]; p = 0
        for i, g in enumerate(G):
            if v >> i & 1: p ^= g[3].startswith('xnor')
        assert p == tgt[j], j
    return G

def simulate(G, outs, s, d, rst):
    val = {'rst': rst, 'rstn': 1 - rst, 'rq': rst, 'rqn': 1 - rst, 'rqh': rst, 'rqnh': 1 - rst}              
    for k in range(32): val['s%d' % k] = s >> k & 1
    for k in range(8): val['d%d' % k] = d >> k & 1
    for nm, a, b, c in G:
        if c.startswith('nor'): val[nm] = 1 - (val[a] | val[b])
        elif c.startswith('nand'): val[nm] = 1 - (val[a] & val[b])
        elif c.startswith('xnor'): val[nm] = 1 - (val[a] ^ val[b])
        else: val[nm] = val[a] ^ val[b]
    return sum(val[outs[j]] << j for j in range(32))

def selfcheck(G, outs):
    import random
    r = random.Random(1)
    for _ in range(300):
        s, d = r.getrandbits(32), r.getrandbits(8)
        assert simulate(G, outs, s, d, 0) == nxt(s, d)
        assert simulate(G, outs, s, d, 1) == 0

def emit(G, outs, tag, mode):
    sname = lambda s: ('crc_q[%s]' % s[1:]) if s[0] == 's' and s[1:].isdigit() else \
        (('data_in[%s]' % s[1:]) if s[0] == 'd' and s[1:].isdigit() else s)
    L = []
    L.append('// lfsr_crc -- streaming CRC-32/ISO-HDLC (reflected poly 0xEDB88320,')
    L.append('// init 0xFFFFFFFF, xorout 0xFFFFFFFF), one octet per clock.')
    L.append('//')
    L.append('// The state register holds crc_out directly (the inverted LFSR state), so')
    L.append('// the synchronous reset value is 0 and crc_out is always a finished CRC.')
    L.append('// The register loads only on (data_in_valid | rst); that load enable is a')
    L.append('// latch-based clock gate instead of 32 hold muxes.  Next state:')
    L.append('//   nxt[j] = ^{ crc_q[k]^data_in[k] : k in K_j } ^ crc_q[j+8] ^ const_j')
    L.append('// The synchronous reset is folded into the network: each leaf')
    if mode == 'x':
        L.append('// (crc_q[k]^data_in[k] for k<8, crc_q[k] for k>=8) passes an inverting')
    else:
        L.append('// (crc_q[k], data_in[k]) passes an inverting')
    L.append('// reset gate (NOR with rst / NAND with ~rst) whose forced value during reset')
    L.append('// is the state v with nxt(v, 0) = 0, so the network itself yields 0.')
    if netsta.RST_Q:
        L.append('// Most gates force on rq = rst | ~data_in_valid (NOR) / rqn = ~rq (NAND)')
        L.append('// rather than on rst: with data_in_valid = 0 the clock is gated off and nxt')
        L.append('// is unused, so forcing it then too only cuts switching activity.')
    L.append('module lfsr_crc (')
    L.append('    input  wire        clk,')
    L.append('    input  wire        rst,')
    L.append('    input  wire [7:0]  data_in,')
    L.append('    input  wire        data_in_valid,')
    L.append('    output wire [31:0] crc_out')
    L.append(');')
    L.append('    reg  [31:0] crc_q;')
    L.append('    wire [31:0] nxt;')
    L.append('    wire gclk;')
    if netsta.RST_Q:
        rl = [r for r in netsta.roles(G) if r != 'rst']
        L.append('    wire ' + ', '.join(rl) + ';')
        L.append('`ifdef SYNTHESIS')
        if 'rstn' in rl:
            L.append('    (* keep *) sky130_fd_sc_hd__%s u_rstn (.A(rst), .Y(rstn));' % netsta.RSTN_INV)
        for r in netsta.q_roles(G):
            c = netsta.DRV[r]; pr, pv = netsta.DRV_PINS[c.split('_')[0]]
            L.append('    (* keep *) sky130_fd_sc_hd__%s u_%s (.%s(rst), .%s(data_in_valid), .%s(%s));' %
                     (c, r, pr, pv, 'X' if c.startswith(('and', 'or')) else 'Y', r))
        L.append('`else')
        for r in rl:
            L.append('    assign %s = %s;' % (r, '~rst' if r == 'rstn' else
                     '~rst & data_in_valid' if r.startswith('rqn') else 'rst | ~data_in_valid'))
        L.append('`endif')
    elif netsta.RSTN_INV == 'none':
        L.append('    wire rstn = ~rst;')
    else:
        L += ['    wire rstn;', '`ifdef SYNTHESIS',
              '    (* keep *) sky130_fd_sc_hd__%s u_rstn (.A(rst), .Y(rstn));' % netsta.RSTN_INV,
              '`else', '    assign rstn = ~rst;', '`endif']
    L.append('    lfsr_crc_icg u_icg (.clk(clk), .en(data_in_valid), .force_en(rst), .gclk(gclk));')
    L.append('')
    names = [g[0] for g in G]
    for i in range(0, len(names), 12):
        L.append('    wire ' + ', '.join(names[i:i + 12]) + ';')
    for nm, a, b, c in G:
        x = c.split('_')[1]
        if netsta.is_gate(c):
            L.append('    lfsr_crc_r2 #(.NAND(%d), .X(%s)) u_%s (.a(%s), .r(%s), .y(%s));' %
                     (c.startswith('nand'), x, nm, sname(a), b, nm))
        else:
            L.append('    lfsr_crc_x2 #(.INV(%d), .X(%s)) u_%s (.a(%s), .b(%s), .y(%s));' %
                     (c.startswith('xnor'), x, nm, sname(a), sname(b), nm))
    for j in range(32):
        L.append('    assign nxt[%d] = %s;' % (j, outs[j]))
    L.append('')
    L.append('    always @(posedge gclk)')
    L.append('        crc_q <= nxt;')
    L.append('')
    L.append('    assign crc_out = crc_q;')
    L.append('endmodule')
    L.append('')
    L.append('// Two-input XOR (INV=0) / XNOR (INV=1) of drive strength X.')
    L.append('module lfsr_crc_x2 #(parameter INV = 0, parameter X = 1) (')
    L.append('    input  wire a,')
    L.append('    input  wire b,')
    L.append('    output wire y')
    L.append(');')
    L.append('`ifdef SYNTHESIS')
    L.append('    generate')
    first = True
    for inv, base, pin in ((0, 'xor2', 'X'), (1, 'xnor2', 'Y')):
        for x in (1, 2, 4):
            kw = 'if' if first else 'else if'; first = False
            L.append('        %s (INV == %d && X == %d) begin : g' % (kw, inv, x))
            L.append('            (* keep *) sky130_fd_sc_hd__%s_%d c (.A(a), .B(b), .%s(y));' % (base, x, pin))
            L.append('        end')
    L.append('    endgenerate')
    L.append('`else')
    L.append('    assign y = INV ? ~(a ^ b) : (a ^ b);')
    L.append('`endif')
    L.append('endmodule')
    L.append('')
    L.append('// Reset gate of drive strength X: NOR2(a, r) (NAND=0, r = rst) or')
    L.append('// NAND2(a, r) (NAND=1, r = ~rst%s).  a uses the faster input pin.' % (
        ' (rq/rqn: see above)' if netsta.RST_Q else ''))
    L.append('module lfsr_crc_r2 #(parameter NAND = 0, parameter X = 1) (')
    L.append('    input  wire a,')
    L.append('    input  wire r,')
    L.append('    output wire y')
    L.append(');')
    L.append('`ifdef SYNTHESIS')
    L.append('    generate')
    first = True
    for nand, base, pa, pr in ((0, 'nor2', 'B', 'A'), (1, 'nand2', 'A', 'B')):
        for x in (1, 2, 4):
            kw = 'if' if first else 'else if'; first = False
            L.append('        %s (NAND == %d && X == %d) begin : g' % (kw, nand, x))
            L.append('            (* keep *) sky130_fd_sc_hd__%s_%d c (.%s(a), .%s(r), .Y(y));' % (base, x, pa, pr))
            L.append('        end')
    L.append('    endgenerate')
    L.append('`else')
    L.append('    assign y = NAND ? ~(a & r) : ~(a | r);')
    L.append('`endif')
    L.append('endmodule')
    L.append('')
    L.append('// Glitch-free clock gate: enable latched while clk is low.')
    L.append('// Synthesis maps it onto the sky130 scan ICG (GATE | SCE enables the clock).')
    L.append('module lfsr_crc_icg (')
    L.append('    input  wire clk,')
    L.append('    input  wire en,')
    L.append('    input  wire force_en,')
    L.append('    output wire gclk')
    L.append(');')
    L.append('`ifdef SYNTHESIS')
    L.append('    sky130_fd_sc_hd__%s icg (.CLK(clk), .GATE(en), .SCE(force_en), .GCLK(gclk));' % gen_rtl2.ICG)
    L.append('`else')
    L.append('    reg en_l;')
    L.append('    always @(clk or en or force_en)')
    L.append('        if (!clk) en_l = en | force_en;')
    L.append('    assign gclk = clk & en_l;')
    L.append('`endif')
    L.append('endmodule')
    return '\n'.join(L)

if __name__ == '__main__':
    mode = sys.argv[1]
                                                                                  
    slp = sys.argv[2].startswith('s')
    seed, eps, lam = int(sys.argv[2].lstrip('s')), float(sys.argv[3]), float(sys.argv[4])
    sa_seed, sa_iters = int(sys.argv[5]), int(sys.argv[6])
    netopt.MU, netopt.ACAP = float(sys.argv[7]), float(sys.argv[8])
    if slp:
        import slp8
        ng, depth, gates, o = slp8.run(seed, 200000)
    else:
        ng, depth, gates, o = paar2.run(seed, eps)
    assert depth <= 4
    G, outs = build(mode, gates, o)
    G = assign_polarity(G, outs)
    selfcheck(G, outs)
    if netsta.RST_Q: pick_drivers(G, outs, lam)
    if lam > 0:
        G, outs, c, e, a = netopt.anneal(G, outs, lam, iters=sa_iters, seed=sa_seed)
        G = netopt.polish(G, outs, lam)
        if netsta.RST_Q:
            pick_drivers(G, outs, lam)
            G = netopt.polish(G, outs, lam)
    assign_polarity(G, outs, check_only=True)
    selfcheck(G, outs)
    e, a, _, _ = netsta.analyze(G, outs)
    sys.stderr.write('model effCP %.3f cell area %.1f power %.4e gates %d\n' % (e, a, netsta.power(G, outs), len(G)))
    tag = ''
    if netsta.RST_Q:
        sys.stderr.write('drivers %s roles %s\n' % ({r: netsta.DRV[r] for r in netsta.q_roles(G)},
                         {r: sum(g[2] == r for g in G) for r in netsta.roles(G)}))
    print(emit(G, outs, tag, mode))
