                                                                             
                                                                           
                                                                              
                                                                      
import sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from crcdeps import K
import paar2

P = 0xEDB88320
def step(c, d):
    c ^= d
    for _ in range(8):
        c = (c >> 1) ^ P if c & 1 else c >> 1
    return c

seed = int(sys.argv[1])
ng, depth, gates, outs = paar2.run(seed, float(sys.argv[2]) if len(sys.argv) > 2 else 0.3)
assert depth <= 4
                                                                     
c0 = (~step(0xFFFFFFFF, 0)) & 0xFFFFFFFF
use = {}
for nm, a, b in gates:
    use[a] = use.get(a, 0) + 1; use[b] = use.get(b, 0) + 1
for j, o in outs.items():
    use[o] = use.get(o, 0) + 1
inv = {}                              
for j, o in outs.items():
    want_nf = 1 - ((c0 >> j) & 1)                           
    if want_nf:
        assert use[o] == 1, (j, o)
        inv[o] = True

def sname(s):
    if s[0] == 'x': return 'x%s' % s[1:]
    if s[0] == 'h': return 'crc_q[%d]' % (int(s[1:]) + 8)
    return s

L = []
L.append('// lfsr_crc -- streaming CRC-32/ISO-HDLC (reflected poly 0xEDB88320,')
L.append('// init 0xFFFFFFFF, xorout 0xFFFFFFFF), one octet per clock.')
L.append('//')
L.append('// The state register holds crc_out directly (the inverted LFSR state), so')
L.append('// the synchronous reset value is 0 and crc_out is always a finished CRC.')
L.append('// The register loads only on (data_in_valid | rst); that load enable is a')
L.append('// latch-based clock gate instead of 32 hold muxes.  Next state:')
L.append('//   nxt[j] = ^{ crc_q[k]^data_in[k] : k in K_j } ^ crc_q[j+8] ^ const_j')
L.append('// written out as a shared XOR network of depth 4 (%d two-input XORs).' % (ng + 8))
L.append('module lfsr_crc (')
L.append('    input  wire        clk,')
L.append('    input  wire        rst,')
L.append('    input  wire [7:0]  data_in,')
L.append('    input  wire        data_in_valid,')
L.append('    output wire [31:0] crc_out')
L.append(');')
L.append('    reg  [31:0] crc_q;')
L.append('    wire [31:0] nf;      // inverted next state')
L.append('    wire gclk;')
L.append('    lfsr_crc_icg u_icg (.clk(clk), .en(data_in_valid), .force_en(rst), .gclk(gclk));')
L.append('')
L.append('    wire ' + ', '.join('x%d' % k for k in range(8)) + ';')
L.append('    wire ' + ', '.join(nm for nm, _, _ in gates) + ';')
for k in range(8):
    L.append('    assign x%d = crc_q[%d] ^ data_in[%d];' % (k, k, k))
for nm, a, b in gates:
    if inv.get(nm):
        L.append('    assign %s = ~(%s ^ %s);' % (nm, sname(a), sname(b)))
    else:
        L.append('    assign %s = %s ^ %s;' % (nm, sname(a), sname(b)))
for j in range(32):
    L.append('    assign nf[%d] = %s;' % (j, outs[j]))
L.append('')
L.append('    always @(posedge gclk)')
L.append('        crc_q <= ~({32{rst}} | nf);')
L.append('')
L.append('    assign crc_out = crc_q;')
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
L.append('    sky130_fd_sc_hd__sdlclkp_4 icg (.CLK(clk), .GATE(en), .SCE(force_en), .GCLK(gclk));')
L.append('`else')
L.append('    reg en_l;')
L.append('    always @(clk or en or force_en)')
L.append('        if (!clk) en_l = en | force_en;')
L.append('    assign gclk = clk & en_l;')
L.append('`endif')
L.append('endmodule')
print('\n'.join(L))
