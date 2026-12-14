#!/usr/bin/env python3
"""Generate a 32-row, 64-bit CAM netlist.

Usage: gen_cam.py [output_path]
"""
import sys

N, W = 32, 64
P = "sky130_fd_sc_hd__"
o = []


def w(line):
    o.append(line)


def cell(typ, name, **pins):
    w(f"    {P}{typ} {name} (" +
      ", ".join(f".{k}({v})" for k, v in pins.items()) + ");")


def nand(name, ins, y, size=1):
    cell(f"nand{len(ins)}_{size}", name, **dict(zip("ABCD", ins)), Y=y)


def nor(name, ins, y, size=1):
    cell(f"nor{len(ins)}_{size}", name, **dict(zip("ABCD", ins)), Y=y)


w("""// cam -- 32 x 64 content-addressable memory, sky130hd.
//
//  * Writes and deletes complete at the accepting edge (m = 0); write_busy
//    is high only in cycles beginning at an edge that sampled rst.
//  * The 32 row hit lines are computed combinationally from compare_data
//    and the table, and captured at the application edge; every match
//    output is a function of those 32 flops only (L = 1, no input-to-output
//    combinational path).
//  * Row occupancy is folded into bit 0: an occupied row holds A = ~v[0],
//    B = v[0]; an empty row holds A = B = 0, so it mismatches every query.
module cam #(
    parameter DATA_WIDTH  = 64,
    parameter ADDR_WIDTH  = 5
)
(
    input  wire                     clk,
    input  wire                     rst,

    input  wire [ADDR_WIDTH-1:0]    write_addr,
    input  wire [DATA_WIDTH-1:0]    write_data,
    input  wire                     write_delete,
    input  wire                     write_enable,
    output wire                     write_busy,

    input  wire [DATA_WIDTH-1:0]    compare_data,
    output wire [2**ADDR_WIDTH-1:0] match_many,
    output wire [2**ADDR_WIDTH-1:0] match_single,
    output wire [ADDR_WIDTH-1:0]    match_addr,
    output wire                     match
);
    wire busy;
    assign write_busy = busy;
    sky130_fd_sc_hd__dfxtp_1 c_busy (.CLK(clk), .D(rst), .Q(busy));

    // Bit-0/occupancy load values.  Reset and delete load EMPTY (A = B = 0);
    // so does an operation presented while busy (the table is empty then).
    wire kill_n, a_in, b_in;
    sky130_fd_sc_hd__nor3_1  c_kill (.A(rst), .B(busy), .C(write_delete), .Y(kill_n));
    sky130_fd_sc_hd__nor2b_1 c_ain (.A(write_data[0]), .B_N(kill_n), .Y(a_in));
    sky130_fd_sc_hd__and2_1  c_bin (.A(write_data[0]), .B(kill_n), .X(b_in));

    wire [31:0] md_d, hd, md;    // row miss (D side), hit / miss (flop Q_N / Q)
    wire [7:0]  dh_n;            // ~(write_enable & write_addr[4:2] == k)
""")


def A(k):
    return f"write_addr[{k}]"


w("    wire [4:2] wa_n;")
for t in range(2, 5):
    cell("inv_2", f"c_ai{t}", A=A(t), Y=f"wa_n[{t}]")
for k in range(8):
    lits = [A(2 + t) if (k >> t) & 1 else f"wa_n[{2 + t}]" for t in range(3)]
    nand(f"c_dh{k}", lits + ["write_enable"], f"dh_n[{k}]")

for i in range(N):
    w(f"    // ---------------- row {i}")
    w(f"    wire [63:0] q{i}, e{i};")
    w(f"    wire [15:0] m4_{i};")
    w(f"    wire [3:0]  q16_{i};")
    w(f"    wire [1:0]  ck{i};")
    w(f"    wire a{i}, b{i}, dl_n{i}, en{i};")
                                                              
    cell("o21bai_2", f"r{i}_e", A1=f"dl_n{i}", A2=f"dh_n[{i >> 2}]", B1_N="rst", Y=f"en{i}")
    for c in range(2):
        cell("dlclkp_2", f"r{i}_ck{c}", CLK="clk", GATE=f"en{i}", GCLK=f"ck{i}[{c}]")
    lo = i & 3
    if lo == 3:
        cell("nand2_1", f"r{i}_dl", A=A(1), B=A(0), Y=f"dl_n{i}")
    elif lo == 0:
        cell("or2_1", f"r{i}_dl", A=A(1), B=A(0), X=f"dl_n{i}")
    elif lo == 1:
        cell("nand2b_1", f"r{i}_dl", A_N=A(1), B=A(0), Y=f"dl_n{i}")
    else:
        cell("nand2b_1", f"r{i}_dl", A_N=A(0), B=A(1), Y=f"dl_n{i}")
    cell("dfxtp_1", f"r{i}_a", CLK=f"ck{i}[0]", D="a_in", Q=f"a{i}")
    cell("dfxtp_1", f"r{i}_b", CLK=f"ck{i}[0]", D="b_in", Q=f"b{i}")
    cell("mux2i_1", f"r{i}_x0", A0=f"a{i}", A1=f"b{i}", S="compare_data[0]", Y=f"e{i}[0]")
    for j in range(1, W):
        cell("dfxtp_1", f"r{i}_s{j}", CLK=f"ck{i}[{j >> 5}]", D=f"write_data[{j}]", Q=f"q{i}[{j}]")
        cell("xor2_1", f"r{i}_x{j}", A=f"q{i}[{j}]", B=f"compare_data[{j}]", X=f"e{i}[{j}]")
    for g in range(16):
        nor(f"r{i}_n{g}", [f"e{i}[{4*g+t}]" for t in range(4)], f"m4_{i}[{g}]")
    for g in range(4):
                                                                           
                                                                       
        far = (3 - g if i < 16 else g) > 0
        q = [f"m4_{i}[{4*g+t}]" for t in range(4)]
        cell("and4_2" if far else "and4_1", f"r{i}_o{g}", A=q[0], B=q[1], C=q[2], D=q[3],
             X=f"q16_{i}[{g}]")
    nand(f"r{i}_m", [f"q16_{i}[{t}]" for t in range(4)], f"md_d[{i}]")
    cell("dfxbp_1", f"r{i}_h", CLK="clk", D=f"md_d[{i}]", Q=f"md[{i}]", Q_N=f"hd[{i}]")

                                                                          
                                                                          
                                                              
                                                               
                                           
                                                                         
                   
                                                                
body = o
o = []
wires = []


def M(r):
    return f"md[{r}]"


def H(r):
    return f"hd[{r}]"


for G in range(8):
    m = [M(4 * G + j) for j in range(4)]
    h = [H(4 * G + j) for j in range(4)]
    wires += [f"a_g{G}", f"n_g{G}", f"v0_g{G}", f"v1_g{G}",
              f"ls1_g{G}", f"ls2_g{G}", f"ls3_g{G}"]
    nand(f"p{G}_a", m, f"a_g{G}", 2)
    cell("and4_4", f"p{G}_n", A=m[0], B=m[1], C=m[2], D=m[3], X=f"n_g{G}")
                                                                          
    wires.append(f"nb_g{G}")
    cell("and4_2", f"p{G}_nb", A=m[0], B=m[1], C=m[2], D=m[3], X=f"nb_g{G}")
    nor(f"p{G}_l1", [m[1], h[0]], f"ls1_g{G}")
    nor(f"p{G}_l2", [m[2], h[0], h[1]], f"ls2_g{G}")
    nor(f"p{G}_l3", [m[3], h[0], h[1], h[2]], f"ls3_g{G}")
    cell("o221ai_1", f"p{G}_v0", A1=h[1], A2=m[2], B1=h[1], B2=h[3], C1=m[0], Y=f"v0_g{G}")
    cell("o211ai_1", f"p{G}_v1", A1=h[2], A2=h[3], B1=m[0], C1=m[1], Y=f"v1_g{G}")

AG = [f"a_g{G}" for G in range(8)]
NG = [f"n_g{G}" for G in range(8)]
NB = [f"nb_g{G}" for G in range(8)]
                                                   
                                                   
                                                  
Z = []
for k in range(4):
    wires.append(f"z{2*k}{2*k+1}")
    nor(f"q_z{k}", AG[2 * k:2 * k + 2], f"z{2*k}{2*k+1}", 2)
    Z.append(f"z{2*k}{2*k+1}")
                                                                          
                      
ZB = [f"zb{2*k}{2*k+1}" for k in range(2)] + Z[2:]
for k in range(2):
    wires.append(ZB[k])
    nor(f"q_zb{k}", AG[2 * k:2 * k + 2], ZB[k], 2)
x = {1: AG[0]}
for G in (2, 3):
    wires.append(f"x_g{G}")
    nand(f"q{G}_x", NG[:G], f"x_g{G}", 2)
    x[G] = f"x_g{G}"
                                                                    
wires += ["x_g4", "x_g4b"]
nand("q4_x", Z[0:2], "x_g4", 2)
nand("q4_xb", Z[0:2], "x_g4b", 2)
x[4] = "x_g4"

single = {}
for G in range(8):
    ls = [H(4 * G), f"ls1_g{G}", f"ls2_g{G}", f"ls3_g{G}"]
    for j in range(4):
        r = 4 * G + j
        if G == 0:
            single[r] = ls[j]
            continue
        single[r] = f"s[{r}]"
        if G == 1:
            cell("and2_1", f"s{r}", A=NG[0], B=ls[j], X=single[r])
        elif G <= 4:
            cell("nor2b_1", f"s{r}", A=x[G], B_N=ls[j], Y=single[r])
        else:
                                                                           
                          
            wires.append(f"lx{r}")
            if G == 5:
                cell("nor2b_1", f"s{r}_l", A=AG[4], B_N=ls[j], Y=f"lx{r}")
            else:
                cell(f"and{G - 3}_1", f"s{r}_l", **dict(zip("ABCD", NG[4:G] + [ls[j]])),
                     X=f"lx{r}")
            cell("nor2b_1", f"s{r}", A=x[4] if r < 24 else "x_g4b", B_N=f"lx{r}",
                 Y=single[r])

wires += ["t2a", "t2b", "t2c", "t2d"]
cell("and2_2", "q_lo4p", A=ZB[0], B=ZB[1], X="match_addr[4]")                           
nand("q_match", ZB, "match")
                                                                        
cell("o31a_1", "q_ad3", A1=AG[2], A2=AG[3], A3=ZB[2], B1=ZB[0], X="match_addr[3]")
nand("q_t2a", [NB[0], AG[1]], "t2a")
nand("q_t2b", [NB[0], NB[2], AG[3]], "t2b")
nand("q_t2c", [NB[0], NB[2], NB[4], AG[5]], "t2c")
nand("q_t2d", [NB[0], NB[2], NB[4], NB[6]], "t2d")
nand("q_ad2", ["t2a", "t2b", "t2c", "t2d"], "match_addr[2]")
for b in (0, 1):
    v = [f"v{b}_g{G}" for G in range(8)]
    for half, base in (("lo", 0), ("hi", 4)):
        t = [f"u{b}{half}{k}" for k in range(1, 4)]
        wires += t + [f"u{b}{half}"]
                                                                 
        for k in range(1, 4):
            cell(f"nand{k + 1}b_1", f"q_u{b}{half}{k}",
                 **dict(zip(["A_N", "B", "C", "D"], [v[base + k]] + NB[base:base + k])),
                 Y=t[k - 1])
        nand(f"q_u{b}{half}", [v[base]] + t, f"u{b}{half}")
    cell("a31o_2", f"q_ad{b}", A1=ZB[0], A2=ZB[1], A3=f"u{b}hi", B1=f"u{b}lo",
         X=f"match_addr[{b}]")

outs = o
o = body
w("")
w("    wire [31:0] s;")
for i in range(0, len(wires), 8):
    w("    wire " + ", ".join(wires[i:i + 8]) + ";")
o.extend(outs)
w("")
w("    assign match_many    = hd;")
w("    assign match_single  = {" + ", ".join(single[r] for r in range(31, -1, -1)) + "};")
w("endmodule")
w("")

open(sys.argv[1] if len(sys.argv) > 1 else "/app/src/cam.v", "w").write("\n".join(o))
