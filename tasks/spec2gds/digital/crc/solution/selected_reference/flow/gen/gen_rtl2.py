                                                             
                                                                              
                                                                              
                                                                                                   
                                                                           
                                                                          
                                                                             
                                                                        
                                          
import sys, json, os
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import paar2, netopt, netsta

P = 0xEDB88320
ICG = os.environ.get('ICG', 'sdlclkp_4')                          
def step(c, d):
    c ^= d
    for _ in range(8):
        c = (c >> 1) ^ P if c & 1 else c >> 1
    return c

def assign_polarity(G, outs, check_only=False):
    """choose xor/xnor per gate so that outs[j] carries nf_j = ~next_j.
    Value of node n = parity(n) ^ pi_n, pi_n = pi_a ^ pi_b ^ t_n (t=1: xnor)."""
    c0 = (~step(0xFFFFFFFF, 0)) & 0xFFFFFFFF
    idx = {g[0]: i for i, g in enumerate(G)}
                                                                     
    vec = {}
    for i, (nm, a, b, c) in enumerate(G):
        vec[nm] = vec.get(a, 0) ^ vec.get(b, 0) ^ (1 << i)
    rows = [(vec[outs[j]], 1 - ((c0 >> j) & 1)) for j in range(32)]
    if check_only:
        for j in range(32):
            v = vec[outs[j]]; p = 0
            for i, g in enumerate(G):
                if v >> i & 1: p ^= g[3].startswith('xnor')
            assert p == 1 - ((c0 >> j) & 1), j
        return G
                                                              
    piv = []
    for v, r in rows:
        for pv, pr, pb in piv:
            if v >> pb & 1: v ^= pv; r ^= pr
        if v == 0:
            if r: raise ValueError('polarity system inconsistent')
            continue
        pb = v.bit_length() - 1
        piv.append((v, r, pb))
    n = len(G)
    t = [1] * n
    pivbits = {pb for _, _, pb in piv}
    for v, r, pb in sorted(piv, key=lambda x: x[2]):
                                                                           
        s = r
        for i in range(pb):
            if v >> i & 1: s ^= t[i]
        t[pb] = s
            
    for j in range(32):
        v = vec[outs[j]]; p = 0
        for i in range(n):
            if v >> i & 1: p ^= t[i]
        assert p == 1 - ((c0 >> j) & 1)
    out = []
    for i, (nm, a, b, c) in enumerate(G):
        sz = c.split('_')[1]
        out.append((nm, a, b, ('xnor2_' if t[i] else 'xor2_') + sz))
    return out

def emit(G, outs, tag):
    sname = lambda s: ('crc_q[%s]' % s[1:]) if s[0] == 's' else (('data_in[%s]' % s[1:]) if s[0] == 'd' else s)
    L = []
    L.append('// lfsr_crc -- streaming CRC-32/ISO-HDLC (reflected poly 0xEDB88320,')
    L.append('// init 0xFFFFFFFF, xorout 0xFFFFFFFF), one octet per clock.')
    L.append('//')
    L.append('// The state register holds crc_out directly (the inverted LFSR state), so')
    L.append('// the synchronous reset value is 0 and crc_out is always a finished CRC.')
    L.append('// The register loads only on (data_in_valid | rst); that load enable is a')
    L.append('// latch-based clock gate instead of 32 hold muxes.  Next state:')
    L.append('//   nxt[j] = ^{ crc_q[k]^data_in[k] : k in K_j } ^ crc_q[j+8] ^ const_j')
    L.append('// Each nf[j] carries the inverted next state; the reset is a NOR per bit.')
    L.append('module lfsr_crc (')
    L.append('    input  wire        clk,')
    L.append('    input  wire        rst,')
    L.append('    input  wire [7:0]  data_in,')
    L.append('    input  wire        data_in_valid,')
    L.append('    output wire [31:0] crc_out')
    L.append(');')
    L.append('    reg  [31:0] crc_q;')
    L.append('    wire [31:0] nf;')
    L.append('    wire gclk;')
    L.append('    lfsr_crc_icg u_icg (.clk(clk), .en(data_in_valid), .force_en(rst), .gclk(gclk));')
    L.append('')
    names = [g[0] for g in G]
    for i in range(0, len(names), 12):
        L.append('    wire ' + ', '.join(names[i:i + 12]) + ';')
    for nm, a, b, c in G:
        inv = 1 if c.startswith('xnor') else 0
        L.append('    lfsr_crc_x2 #(.INV(%d), .X(%s)) u_%s (.a(%s), .b(%s), .y(%s));' %
                 (inv, c.split('_')[1], nm, sname(a), sname(b), nm))
    for j in range(32):
        L.append('    assign nf[%d] = %s;' % (j, outs[j]))
    L.append('')
    L.append('    always @(posedge gclk)')
    L.append('        crc_q <= ~({32{rst}} | nf);')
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
    L.append('// Glitch-free clock gate: enable latched while clk is low.')
    L.append('// Synthesis maps it onto the sky130 scan ICG (GATE | SCE enables the clock).')
    L.append('module lfsr_crc_icg (')
    L.append('    input  wire clk,')
    L.append('    input  wire en,')
    L.append('    input  wire force_en,')
    L.append('    output wire gclk')
    L.append(');')
    L.append('`ifdef SYNTHESIS')
    L.append('    sky130_fd_sc_hd__%s icg (.CLK(clk), .GATE(en), .SCE(force_en), .GCLK(gclk));' % ICG)
    L.append('`else')
    L.append('    reg en_l;')
    L.append('    always @(clk or en or force_en)')
    L.append('        if (!clk) en_l = en | force_en;')
    L.append('    assign gclk = clk & en_l;')
    L.append('`endif')
    L.append('endmodule')
    return '\n'.join(L)

if __name__ == '__main__':
    seed, eps, lam = int(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
    ng, depth, gates, o = paar2.run(seed, eps)
    assert depth <= 4
    G, outs = netopt.from_paar(gates, o)
    G = assign_polarity(G, outs)
    sa_seed = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    sa_iters = int(sys.argv[5]) if len(sys.argv) > 5 else 20000
    netopt.MU = float(sys.argv[6]) if len(sys.argv) > 6 else 0.0
    netopt.ACAP = float(sys.argv[7]) if len(sys.argv) > 7 else 0
    if lam > 0:
        G, outs, c, e, a = netopt.anneal(G, outs, lam, iters=sa_iters, seed=sa_seed)
        G = netopt.polish(G, outs, lam)
    assign_polarity(G, outs, check_only=True)
    e, a, _, _ = netsta.analyze(G, outs)
    sys.stderr.write('model effCP %.3f cell area %.1f power %.4e gates %d\n' % (e, a, netsta.power(G, outs), len(G)))
    tag = ''
    print(emit(G, outs, tag))
