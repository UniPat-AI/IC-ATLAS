#!/usr/bin/env python3
"""Generate the GCD datapath netlist on standard output.

Usage: gen_gcd.py [--smax N] [--sx N] [--pfx sk|bk]
"""
import argparse

ap = argparse.ArgumentParser()
ap.add_argument('--smax', type=int, default=4)
ap.add_argument('--pfx', default='bk')
ap.add_argument('--sx', type=int, default=2)
A = ap.parse_args()

N = 16
body, wires = [], []
cnt = {}

LEAF = {
    'inv':    ('a',              '~a'),
    'inv4':   ('a',              '~a'),                                          
    'nand2':  ('a b',            '~(a & b)'),
    'nand3':  ('a b c',          '~(a & b & c)'),
    'nand4':  ('a b c d',        '~(a & b & c & d)'),
    'nor2':   ('a b',            '~(a | b)'),
    'nor2b':  ('a bn',           '~(a | ~bn)'),
    'xor2':   ('a b',            'a ^ b'),
    'xnor2':  ('a b',            '~(a ^ b)'),
    'a21oi':  ('a1 a2 b1',       '~((a1 & a2) | b1)'),
    'o21ai':  ('a1 a2 b1',       '~((a1 | a2) & b1)'),
    'a22oi':  ('a1 a2 b1 b2',    '~((a1 & a2) | (b1 & b2))'),
    'a221oi': ('a1 a2 b1 b2 c1', '~((a1 & a2) | (b1 & b2) | c1)'),
    'o221ai': ('a1 a2 b1 b2 c1', '~((a1 | a2) & (b1 | b2) & c1)'),
    'a222oi': ('a1 a2 b1 b2 c1 c2', '~((a1 & a2) | (b1 & b2) | (c1 & c2))'),
    'mux2':   ('a0 a1 s',        's ? a1 : a0'),
}


def gate(kind, out, *ins):
    n = cnt[kind] = cnt.get(kind, 0) + 1
    pins = LEAF[kind][0].split()
    assert len(pins) == len(ins), (kind, ins)
    conn = ', '.join(f'.{p}({s})' for p, s in zip(pins, ins))
    body.append(f'  g_{kind} u_{kind}_{n} ({conn}, .y({out}));')
    return out


def wire(name):
    wires.append(name)
    return name


                                                                                
                                                                            
                                                                                
G, Pp, pol = {}, {}, {}
for i in range(N):
    wire(f'p{i}')
    wire(f'g{i}')
    gate('xnor2', f'p{i}', f'x[{i}]', f'y[{i}]')
    gate('nor2b', f'g{i}', f'y[{i}]', f'x[{i}]')
    G[i], Pp[i], pol[i] = f'g{i}', f'p{i}', True

inv_cache = {}


def inverted(sig):
    if sig not in inv_cache:
        out = wire(f'{sig}_i')
        gate('inv', out, sig)
        inv_cache[sig] = out
    return inv_cache[sig]


def node(i, j, l):
    gi, pi, a = G[i], Pp[i], pol[i]
    gj, pj, b = G[j], Pp[j], pol[j]
    if a != b:
        gj, pj = inverted(gj), inverted(pj)
    go, po = wire(f'G{i}_{l}'), wire(f'P{i}_{l}')
    if a:
        gate('a21oi', go, pi, gj, gi)
        gate('nand2', po, pi, pj)
    else:
        gate('o21ai', go, pi, gj, gi)
        gate('nor2', po, pi, pj)
    G[i], Pp[i], pol[i] = go, po, not a


if A.pfx == 'sk':
    for l in range(4):
        for i in range(N):
            if (i >> l) & 1:
                node(i, ((i >> l) << l) - 1, l)
else:
    for l in range(4):
        for i in range((1 << (l + 1)) - 1, N, 1 << (l + 1)):
            node(i, i - (1 << l), l)
    for l in (2, 1, 0):
        for i in range((3 << l) - 1, N, 2 << l):
            node(i, i - (1 << l), 4 + l)

                                                                                
                                           
g15 = G[15] if pol[15] else inverted(G[15])
p15 = Pp[15] if pol[15] else inverted(Pp[15])
wire('neg'); wire('nneg')
gate('nor2', 'neg', g15, p15)
gate('inv', 'nneg', 'neg')

                                                                            
                                                                            
                                                                           
                            
for i in range(1, N):
    wire(f'd{i}')
    gi, pi = G[i - 1], Pp[i - 1]
    e, f = wire(f'e{i}'), wire(f'f{i}')
    if pol[i - 1]:
        gate('xor2', e, f'p{i}', gi)
        gate('nor2', f, 'neg', pi)                      
        gate('xnor2', f'd{i}', e, f)
    else:
        gate('xnor2', e, f'p{i}', gi)
        gate('nand2', f, 'nneg', pi)                 
        gate('xor2', f'd{i}', e, f)


                                                                                
def and_or(out, legs):
    """out = OR of (sel & data) for legs; AOI groups into a NAND."""
    legs = list(legs)
    terms = []
    idx = 0
    k = len(legs)
    while k > 0:
        take = 3 if k >= 3 and k != 4 else 2 if k >= 2 else 1
        grp, legs = legs[:take], legs[take:]
        k -= take
        t = wire(f'{out}_t{idx}'.replace('[', '_').replace(']', ''))
        idx += 1
        flat = [s for leg in grp for s in leg]
        gate({1: 'nand2', 2: 'a22oi', 3: 'a222oi'}[take], t, *flat)
        terms.append(t)
    if len(terms) == 1:
        gate('inv', out, terms[0])
    else:
        gate({2: 'nand2', 3: 'nand3', 4: 'nand4'}[len(terms)], out, *terms)


def d(i):
    return f'd{i}'


for i in range(N):
    legs = [('idle', f'req_msg[{16 + i}]')]
    for s in range(1, A.sx + 1):
        if i + s < N:
            legs.append((f'xe{s}', f'x[{i + s}]'))
    if i == 0:
        legs.append(('swap', 'swap'))
    else:
        legs.append(('swap', d(i)))
    for s in range(1, A.smax + 1):
        if i + s < N:
            legs.append((f's{s}', d(i + s)))
    and_or(f'xn[{i}]', legs)

for i in range(N):
    legs = [('sel_y', f'y[{i}]'), ('sel_x', f'x[{i}]'), ('idle', f'req_msg[{i}]')]
    if i < N - 1:
        legs.append(('strip', f'y[{i + 1}]'))
    if i > 0:
        legs.append(('grow', f'y[{i - 1}]'))
    and_or(f'yn[{i}]', legs)

                                                                                 
                                                                            
                                         
for w in ('sel_x', 'sel_x_n', 'sel_y', 'sel_y_n', 'grow', 'grow_n', 'rv_n', 'busy_d'):
    wire(w)
gate('a21oi', 'sel_x_n', 'both', 'neg', 'swap')
gate('inv4', 'sel_x', 'sel_x_n')
gate('a221oi', 'sel_y_n', g15, 'both', p15, 'both_k0', 'hold')
gate('inv4', 'sel_y', 'sel_y_n')
gate('a21oi', 'grow_n', p15, 'both_nk0', 'grow0')
gate('inv4', 'grow', 'grow_n')
gate('a21oi', 'rv_n', p15, 'fin1', 'fin0')
gate('inv', 'resp_val', 'rv_n')
gate('a21oi', 'busy_d', 'resp_val', 'ret', 'nbusy_d')
for b in range(4):
    gate('mux2', f'kn[{b}]', f'kk[{b}]', f'km1[{b}]', 'grow')

                                                                           
sel_s = []
for j in range(1, A.smax + 1):
    t = [f'p{b}' for b in range(1, j)] + ([f'~p{j}'] if j < A.smax else [])
    sel_s.append(' & '.join(t) or "1'b1")

print(f'''// gcd — unsigned 16-bit greatest common divisor with val/rdy handshakes.
//
// Stein's algorithm. The common power of two moves into counter k first and comes
// back through left shifts at the end, so y is odd during the reduction:
//   x, y both even : x >>= 1, y >>= 1, k += 1
//   x even, y odd  : x >>= min(ctz(x), {A.sx})
//   x odd,  y even : x, y = |x - y|, x
//   x, y both odd  : x, y = |x - y| >> s, min(x, y)     s = 1..{A.smax}, from x ^ y
// Finished when x == 0, or x == y for odd x; then y <<= 1 until k == 0.
// Once finished x stays 0 and y holds, so resp_msg is stable without an enable.
//
// The datapath below is gate level on purpose (one prefix subtractor shared for
// |x - y| and the comparison, AND-OR next-state legs, and the selects that
// depend on the comparison); the early control terms are plain RTL.
module gcd
(
  input  wire clk,
  input  wire [  31:0] req_msg,
  output wire req_rdy,
  input  wire req_val,
  input  wire reset,
  output wire [  15:0] resp_msg,
  input  wire resp_rdy,
  output wire resp_val
);

  reg         busy;
  reg  [15:0] x, y;
  reg  [ 3:0] k;
  wire [15:0] xn, yn;''')
for w in wires:
    print(f'  wire {w};')
print(f'''
  // ---------------------------------------------------------------- control
  wire x0   = x[0];
  wire y0   = y[0];
  wire zero = ~|x;
  wire k0   = ~|k;

  wire idle  = ~busy;
  wire both  = busy &  x0 &  y0;
  wire swap  = busy &  x0 & ~y0;
  wire xeven = busy & ~x0;  // includes both even (x >>= 1 alongside y)
''')
if A.sx == 1:
    print('  wire xe1 = xeven;')
else:
    print('  wire xe1 = xeven & (~y0 | x[1]);')
    for j in range(2, A.sx + 1):
        z = ' & '.join(f'~x[{b}]' for b in range(1, j))
        last = f' & x[{j}]' if j < A.sx else ''
        print(f'  wire xe{j} = xeven & y0 & {z}{last};')
print(f'''  wire strip = busy & ~x0 & ~y0 & ~zero;''')
for s, e in enumerate(sel_s, 1):
    print(f'  wire s{s} = both & ({e});')
print(f'''
  // early terms of the late selects (see the gates at the end):
  //   sel_y    = hold | both & (x > y) | both & k0 & (x == y)
  //   grow     = grow0 | both & ~k0 & (x == y)
  //   resp_val = fin0 | fin1 & (x == y)
  wire hold     = busy & ~x0 & (y0 ? ~(zero & ~k0) : zero & k0);
  wire both_k0  = both & k0;
  wire both_nk0 = both & ~k0;
  wire grow0    = busy & ~k0 & zero;
  wire fin0     = busy & k0 & zero;
  wire fin1     = busy & k0 & x0;
  // busy_d = ~(nbusy_d | resp_val & ret): hold busy until the response retires
  wire ret      = ~reset & busy & resp_rdy;
  wire nbusy_d  = reset | ~(busy | req_val);
  wire [3:0] kk  = idle ? 4'd0 : strip ? k + 4'd1 : k;
  wire [3:0] km1 = k - 4'd1;
  wire [3:0] kn;

  assign req_rdy  = ~busy;
  assign resp_msg = y;

  always @(posedge clk) begin
    busy <= busy_d;
    x <= xn;
    y <= yn;
    k <= kn;
  end

  // ---------------------------------------------------------------- datapath''')
print('\n'.join(body))
print('\nendmodule\n')
print('// Leaf gates; flow/gates_map.v maps each one to its library cell.')
used = sorted(cnt)
for kind in used:
    pins, expr = LEAF[kind]
    ports = ', '.join(f'input wire {p}' for p in pins.split())
    print(f'module g_{kind}({ports}, output wire y); assign y = {expr}; endmodule')
