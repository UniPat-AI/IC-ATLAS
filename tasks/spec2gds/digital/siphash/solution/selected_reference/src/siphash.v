                                                
                                                                                 
`default_nettype none

                                                                     
                                                              
module siphash_cg #(parameter SMALL = 0) (
  input  wire clk,
  input  wire en,
  output wire gclk
);
  generate if (SMALL) begin : g
    wire g0;
    sky130_fd_sc_hd__dlclkp_1 u_icg (.CLK(clk), .GATE(en), .GCLK(g0));
    sky130_fd_sc_hd__clkbuf_1 u_cgbuf (.A(g0), .X(gclk));
  end else begin : g
    sky130_fd_sc_hd__dlclkp_4 u_icg (.CLK(clk), .GATE(en), .GCLK(gclk));
  end endgenerate
endmodule

                                                                        
                                                                  
                                                                           
                                                                   
                                                                         
                                                                  
                                                                          
                            
module siphash_rdpath (
  input  wire        cs,
  input  wire        we,
  input  wire [7:0]  addr,
  input  wire        ok_lo,                                               
  input  wire        ok_hi,                            
  input  wire        busy,
  input  wire        valid,
  input  wire [7:0]  param,
  input  wire [31:0] word0,
  input  wire [31:0] word1,
  input  wire [31:0] word2,
  input  wire [31:0] word3,
  output wire [31:0] q
);
  localparam [31:0] NAME0 = 32'h73697068, NAME1 = 32'h61736820, VERSION = 32'h322e3030;
  genvar k, j;

                                                    
  wire [1:0] cm_n;
  wire n1, n2;
  sky130_fd_sc_hd__nor3_1  u_n1 (.A(we), .B(addr[7]), .C(addr[6]), .Y(n1));
  sky130_fd_sc_hd__nor2_1  u_n2 (.A(addr[4]), .B(addr[2]), .Y(n2));
  generate
    for (k = 0; k < 2; k = k + 1) begin : m
      sky130_fd_sc_hd__nand3_2 u_cm (.A(cs), .B(n1), .C(n2), .Y(cm_n[k]));
    end
  endgenerate

                                                                         
                                                                             
                                                                         
                                                                   
  wire [7:0] sw;
  generate
    for (k = 0; k < 2; k = k + 1) begin : h
      wire l3, l0, pl, ph2, ph3;
      wire [3:0] s_n;
      sky130_fd_sc_hd__nor2b_1 u_x3  (.A(addr[3]), .B_N(ok_lo), .Y(l3));                 
      sky130_fd_sc_hd__nor2b_1 u_x0  (.A(addr[0]), .B_N(ok_lo), .Y(l0));                 
      sky130_fd_sc_hd__nor2b_1 u_pl  (.A(addr[1]), .B_N(ok_lo), .Y(pl));                 
      sky130_fd_sc_hd__nor2b_1 u_ph2 (.A(addr[0]), .B_N(ok_hi), .Y(ph2));                
      sky130_fd_sc_hd__nor2b_1 u_ph3 (.A(addr[3]), .B_N(ok_hi), .Y(ph3));                
      sky130_fd_sc_hd__nand4_2 u_s0 (.A(addr[5]), .B(l3),      .C(l0),      .D(pl),  .Y(s_n[0]));
      sky130_fd_sc_hd__nand4_2 u_s1 (.A(addr[5]), .B(l3),      .C(addr[0]), .D(pl),  .Y(s_n[1]));
      sky130_fd_sc_hd__nand4_2 u_s2 (.A(addr[5]), .B(ph3),     .C(addr[1]), .D(ph2), .Y(s_n[2]));
      sky130_fd_sc_hd__nand4_2 u_s3 (.A(addr[5]), .B(addr[0]), .C(addr[1]), .D(ph3), .Y(s_n[3]));
      sky130_fd_sc_hd__inv_6   u_i0 (.A(s_n[0]), .Y(sw[4*k+0]));
      sky130_fd_sc_hd__inv_6   u_i1 (.A(s_n[1]), .Y(sw[4*k+1]));
      sky130_fd_sc_hd__inv_6   u_i2 (.A(s_n[2]), .Y(sw[4*k+2]));
      sky130_fd_sc_hd__inv_6   u_i3 (.A(s_n[3]), .Y(sw[4*k+3]));
    end
  endgenerate

                                                                 
                                                                    
  wire rsp, sp_n, ss_n, ss, sp;
  sky130_fd_sc_hd__nor3_1   u_rsp (.A(addr[5]), .B(addr[4]), .C(addr[2]), .Y(rsp));
  sky130_fd_sc_hd__nand3_1  u_d11 (.A(addr[3]), .B(addr[1]), .C(addr[0]), .Y(sp_n));
  sky130_fd_sc_hd__nand3b_1 u_d01 (.A_N(addr[1]), .B(addr[3]), .C(addr[0]), .Y(ss_n));
  sky130_fd_sc_hd__nor2b_1  u_ss  (.A(ss_n), .B_N(rsp), .Y(ss));
  sky130_fd_sc_hd__nor2b_2  u_sp  (.A(sp_n), .B_N(rsp), .Y(sp));

                                                                          
                                                                             
                                                                            
                                                                          
  wire [7:1] tcl, tch;                                                 
  sky130_fd_sc_hd__or4_1   u_l1 (.A(addr[5]), .B(addr[3]), .C(addr[1]), .D(addr[0]), .X(tcl[1]));        
  sky130_fd_sc_hd__or4b_1  u_l2 (.A(addr[5]), .B(addr[3]), .C(addr[1]), .D_N(addr[0]), .X(tcl[2]));      
  sky130_fd_sc_hd__or4_1   u_l3 (.A(addr[5]), .B(addr[3]), .C(addr[1]), .D(addr[4]), .X(tcl[3]));          
  sky130_fd_sc_hd__or4b_1  u_l4 (.A(addr[5]), .B(addr[3]), .C(addr[0]), .D_N(addr[1]), .X(tcl[4]));      
  sky130_fd_sc_hd__or4_1   u_l5 (.A(addr[5]), .B(addr[3]), .C(addr[0]), .D(addr[4]), .X(tcl[5]));          
  sky130_fd_sc_hd__a211o_1 u_l7 (.A1(addr[1]), .A2(addr[0]), .B1(addr[5]), .C1(addr[3]), .X(tcl[7]));         
  sky130_fd_sc_hd__or4b_1  u_h2 (.A(addr[5]), .B(addr[3]), .C(addr[1]), .D_N(addr[0]), .X(tch[2]));
  sky130_fd_sc_hd__or4_1   u_h3 (.A(addr[5]), .B(addr[3]), .C(addr[1]), .D(addr[4]), .X(tch[3]));
  sky130_fd_sc_hd__or4b_1  u_h4 (.A(addr[5]), .B(addr[3]), .C(addr[0]), .D_N(addr[1]), .X(tch[4]));
  sky130_fd_sc_hd__or4_1   u_h5 (.A(addr[5]), .B(addr[3]), .C(addr[0]), .D(addr[4]), .X(tch[5]));
  sky130_fd_sc_hd__a211o_1 u_h7 (.A1(addr[1]), .A2(addr[0]), .B1(addr[5]), .C1(addr[3]), .X(tch[7]));
  wire gc6, x10;                                                                             
  sky130_fd_sc_hd__nor2_1  u_g6  (.A(addr[5]), .B(addr[3]), .Y(gc6));
  sky130_fd_sc_hd__xor2_1  u_x10 (.A(addr[1]), .B(addr[0]), .X(x10));
  sky130_fd_sc_hd__nand2_1 u_h6  (.A(gc6), .B(x10), .Y(tch[6]));
  assign tcl[6] = 1'b1;                                      
  assign tch[1] = 1'b1;

  wire busy_n;
  sky130_fd_sc_hd__inv_1 u_bsn (.A(busy), .Y(busy_n));

  generate
    for (j = 0; j < 32; j = j + 1) begin : b
      localparam [2:0] CS = {VERSION[j], NAME1[j], NAME0[j]};
      localparam H = (j < 16) ? 0 : 4;
      wire t1, t2, t4, c_n;
      assign c_n = cm_n[H/4];
      sky130_fd_sc_hd__a22oi_1 u_t1 (.A1(sw[H]), .A2(word0[j]), .B1(sw[H+1]), .B2(word1[j]), .Y(t1));
      sky130_fd_sc_hd__a22oi_1 u_t2 (.A1(sw[H+2]), .A2(word2[j]), .B1(sw[H+3]), .B2(word3[j]), .Y(t2));
      if (j == 0) begin : s
        sky130_fd_sc_hd__a22oi_1 u_t4 (.A1(ss), .A2(busy_n), .B1(sp), .B2(param[j]), .Y(t4));
      end else if (j == 1) begin : s
        sky130_fd_sc_hd__a22oi_1 u_t4 (.A1(ss), .A2(valid), .B1(sp), .B2(param[j]), .Y(t4));
      end else if (j < 8) begin : s
        sky130_fd_sc_hd__nand2_1 u_t4 (.A(sp), .B(param[j]), .Y(t4));
      end
      if (j < 8 && CS != 0) begin : o
        sky130_fd_sc_hd__a41oi_2 u_q (.A1(t1), .A2(t2), .A3((j < 16 ? tcl[CS] : tch[CS])), .A4(t4), .B1(c_n), .Y(q[j]));
      end else if (j < 8) begin : o
        sky130_fd_sc_hd__a31oi_2 u_q (.A1(t1), .A2(t2), .A3(t4), .B1(c_n), .Y(q[j]));
      end else if (CS != 0) begin : o
        sky130_fd_sc_hd__a31oi_2 u_q (.A1(t1), .A2(t2), .A3((j < 16 ? tcl[CS] : tch[CS])), .B1(c_n), .Y(q[j]));
      end else begin : o
        sky130_fd_sc_hd__a21oi_1 u_q (.A1(t1), .A2(t2), .B1(c_n), .Y(q[j]));
      end
    end
  endgenerate
endmodule

module siphash (
  input  wire        clk,
  input  wire        reset_n,
  input  wire        cs,
  input  wire        we,
  input  wire [7:0]  addr,
  input  wire [31:0] write_data,
  output wire [31:0] read_data
);
  localparam [63:0] IV0 = 64'h736f6d6570736575;
  localparam [63:0] IV1 = 64'h646f72616e646f6d;
  localparam [63:0] IV2 = 64'h6c7967656e657261;
  localparam [63:0] IV3 = 64'h7465646279746573;

  localparam [2:0] S_IDLE  = 3'd0,
                   S_CST   = 3'd1,
                   S_ROUND = 3'd2,
                   S_CEND  = 3'd3,
                   S_FST   = 3'd4,
                   S_FMID  = 3'd5,
                   S_FEND  = 3'd6;

                                                                            
                                                           

                                                                           
  reg  [2:0] state;
  reg  [1:0] after;                                                    
  reg  [4:0] cnt;
  reg        valid, cfg_long, ok_lo, ok_hi;
  wire       busy;
  reg  [7:0] param;                                                 

  wire [3:0] rc = param[3:0];
  wire [3:0] rd_cnt = param[7:4];

                                                                    
  wire cmd_q, cmd_init, cmd_comp, cmd_fin;

  wire st_round = (state == S_ROUND);
  wire st_cst   = (state == S_CST);
  wire st_cend  = (state == S_CEND);
  wire st_fst   = (state == S_FST);
  wire st_fmid  = (state == S_FMID);
  wire st_fend  = (state == S_FEND);
  wire phase_a  = cnt[0];
  wire last     = (cnt == 5'd0);

                                                                                
                                                                     
                                                                        
                                                                      
                                                                        
                                               
                                             
                                                                                
  wire x0, c, cA, cB, en_wr, en_key, en_mi;
  wire e_k0, e_k1, e_k2, e_k3, e_m0, e_m1, e_pr, w_ctl, w_cfg, w_ct;
  sky130_fd_sc_hd__nor4b_1  u_dx  (.A(addr[7]), .B(addr[6]), .C(addr[2]), .D_N(cs), .Y(x0));
  sky130_fd_sc_hd__and2_1   u_dc  (.A(x0), .B(we), .X(c));
  sky130_fd_sc_hd__nor2b_1  u_dwr (.A(addr[5]), .B_N(c), .Y(en_wr));
  sky130_fd_sc_hd__and3b_1  u_dA  (.A_N(addr[5]), .B(addr[4]), .C(c), .X(cA));
  sky130_fd_sc_hd__and4bb_1 u_dB  (.A_N(addr[5]), .B_N(addr[4]), .C(addr[3]), .D(c), .X(cB));
  sky130_fd_sc_hd__and2b_2  u_dky (.A_N(addr[3]), .B(cA), .X(en_key));
  sky130_fd_sc_hd__and3b_2  u_dmi (.A_N(addr[1]), .B(addr[3]), .C(cA), .X(en_mi));
                                                                
  sky130_fd_sc_hd__nor3b_1  u_dk0 (.A(addr[1]), .B(addr[0]), .C_N(en_key), .Y(e_k0));
  sky130_fd_sc_hd__and3b_1  u_dk1 (.A_N(addr[1]), .B(addr[0]), .C(en_key), .X(e_k1));
  sky130_fd_sc_hd__and3b_1  u_dk2 (.A_N(addr[0]), .B(addr[1]), .C(en_key), .X(e_k2));
  sky130_fd_sc_hd__and3_1   u_dk3 (.A(addr[1]), .B(addr[0]), .C(en_key), .X(e_k3));
  sky130_fd_sc_hd__nor2b_1  u_dm0 (.A(addr[0]), .B_N(en_mi), .Y(e_m0));
  sky130_fd_sc_hd__and2_1   u_dm1 (.A(addr[0]), .B(en_mi), .X(e_m1));
  sky130_fd_sc_hd__and3_1   u_dpr (.A(addr[1]), .B(addr[0]), .C(cB), .X(e_pr));
  sky130_fd_sc_hd__nor2b_1  u_dcc (.A(addr[0]), .B_N(cB), .Y(w_ct));                    
  sky130_fd_sc_hd__nor2b_1  u_dct (.A(addr[1]), .B_N(w_ct), .Y(w_ctl));
  sky130_fd_sc_hd__and2_1   u_dcf (.A(addr[1]), .B(w_ct), .X(w_cfg));
  sky130_fd_sc_hd__and3b_1  u_cq  (.A_N(busy), .B(w_ctl), .C(reset_n), .X(cmd_q));
  sky130_fd_sc_hd__and2_1   u_ci  (.A(cmd_q), .B(write_data[0]), .X(cmd_init));
  sky130_fd_sc_hd__and3b_1  u_cc  (.A_N(write_data[0]), .B(write_data[1]), .C(cmd_q), .X(cmd_comp));
  sky130_fd_sc_hd__and4bb_1 u_cf  (.A_N(write_data[0]), .B_N(write_data[1]), .C(write_data[2]), .D(cmd_q), .X(cmd_fin));
  wire gwr;
  siphash_cg cg_wr (.clk(clk), .en(en_wr), .gclk(gwr));
                                                                         
                                                                            
                                                                           
                                                                    
  wire [31:0] wdk_n, wdm_n;
  genvar gi;
  generate
    for (gi = 0; gi < 32; gi = gi + 1) begin : wg
      sky130_fd_sc_hd__nand2_1 u_ak (.A(write_data[gi]), .B(en_key), .Y(wdk_n[gi]));
      sky130_fd_sc_hd__nand2_1 u_am (.A(write_data[gi]), .B(en_mi), .Y(wdm_n[gi]));
    end
  endgenerate
  wire gk0, gk1, gk2, gk3, gm0, gm1, gpr;
  siphash_cg cg_k0 (.clk(gwr), .en(e_k0), .gclk(gk0));
  siphash_cg cg_k1 (.clk(gwr), .en(e_k1), .gclk(gk1));
  siphash_cg cg_k2 (.clk(gwr), .en(e_k2), .gclk(gk2));
  siphash_cg cg_k3 (.clk(gwr), .en(e_k3), .gclk(gk3));
  siphash_cg cg_m0 (.clk(gwr), .en(e_m0), .gclk(gm0));
  siphash_cg cg_m1 (.clk(gwr), .en(e_m1), .gclk(gm1));
  siphash_cg cg_pr (.clk(gwr), .en(e_pr), .gclk(gpr));

                                                                            
                                                                            
                                                                             
                                                                              
  reg  [5:0] wv;                                      
                                                                  
  wire rst_a = reset_n, rst_c = reset_n;
  reg [31:0] key0_n, key1_n, key2_n, key3_n, mi0_n, mi1_n;
  always @(posedge gk0) key0_n <= wdk_n;
  always @(posedge gk1) key1_n <= wdk_n;
  always @(posedge gk2) key2_n <= wdk_n;
  always @(posedge gk3) key3_n <= wdk_n;
  always @(posedge gm0) mi0_n  <= wdm_n;
  always @(posedge gm1) mi1_n  <= wdm_n;
  wire [31:0] key0 = ~key0_n, key1 = ~key1_n, key2 = ~key2_n, key3 = ~key3_n;
  wire [31:0] mi0 = ~mi0_n, mi1 = ~mi1_n;
                                                                   
                                                                    
                                                                        
                                  
  wire [5:0] wv_d;
  wire [5:0] wv_e = {e_m1, e_m0, e_k3, e_k2, e_k1, e_k0};
  generate
    for (gi = 0; gi < 6; gi = gi + 1) begin : wvd
      sky130_fd_sc_hd__o21a_1 u_d (.A1(wv[gi]), .A2(wv_e[gi]), .B1(reset_n), .X(wv_d[gi]));
    end
  endgenerate
  always @(posedge gwr or negedge rst_a)
    if (!rst_a) wv <= 6'd0;
    else        wv <= wv_d;
  always @(posedge gpr or negedge rst_a) if (!rst_a) param <= 8'h42; else param <= write_data[7:0];

  wire [63:0] k0 = {key1 & {32{wv[1]}}, key0 & {32{wv[0]}}};
  wire [63:0] k1 = {key3 & {32{wv[3]}}, key2 & {32{wv[2]}}};
  wire [63:0] m  = {mi1, mi0};

                                                                              
                                                                      
                                                                         
                                                                     
                    
  reg [63:0] p0, p1, p2, p3;

  wire [63:0] a1 = p0 + p1;
  wire [63:0] a2 = p2 + p3;

  wire [63:0] r1 = phase_a ? {p1[50:0], p1[63:51]} : {p1[46:0], p1[63:47]};                 
  wire [63:0] r3 = phase_a ? {p3[47:0], p3[63:48]} : {p3[42:0], p3[63:43]};                 

  wire [63:0] n0_rnd = a2;
  wire [63:0] n1_rnd = r1 ^ a1;
  wire [63:0] n2_rnd = {a1[31:0], a1[63:32]};
  wire [63:0] n3_rnd = r3 ^ a2;

  wire [63:0] i0 = k0 ^ IV0;
  wire [63:0] i1 = k1 ^ IV1 ^ {56'd0, cfg_long ? 8'hee : 8'h00};
  wire [63:0] i2 = k0 ^ IV2;
  wire [63:0] i3 = k1 ^ IV3;

  wire en_p0a  = cmd_init | st_round | (st_cend & wv[4]);
  wire en_p0b  = cmd_init | st_round | (st_cend & wv[5]);
  wire en_p1hi = cmd_init | st_round;
  wire en_p1lo = cmd_init | st_round | (st_fmid & cfg_long);
  wire en_p2hi = cmd_init | st_round;
  wire en_p2lo = cmd_init | st_round | st_fst;
  wire en_p3a  = cmd_init | st_round | (st_cst & wv[4]);
  wire en_p3b  = cmd_init | st_round | (st_cst & wv[5]);

                                                                             
                                                                      
  wire en_ct = busy | w_ct;
  wire gct;
  siphash_cg cg_ct (.clk(clk), .en(en_ct), .gclk(gct));

  wire gp0a, gp0b, gp1h, gp1m, gp1l, gp2h, gp2m, gp2l, gp3a, gp3b;
  siphash_cg cg_p0a (.clk(gct), .en(en_p0a),  .gclk(gp0a));
  siphash_cg cg_p0b (.clk(gct), .en(en_p0b),  .gclk(gp0b));
  siphash_cg cg_p1h (.clk(gct), .en(en_p1hi), .gclk(gp1h));
  siphash_cg cg_p1m (.clk(gct), .en(en_p1hi), .gclk(gp1m));
  siphash_cg #(1) cg_p1l (.clk(gct), .en(en_p1lo), .gclk(gp1l));
  siphash_cg cg_p2h (.clk(gct), .en(en_p2hi), .gclk(gp2h));
  siphash_cg cg_p2m (.clk(gct), .en(en_p2hi), .gclk(gp2m));
  siphash_cg #(1) cg_p2l (.clk(gct), .en(en_p2lo), .gclk(gp2l));
  siphash_cg cg_p3a (.clk(gct), .en(en_p3a),  .gclk(gp3a));
  siphash_cg cg_p3b (.clk(gct), .en(en_p3b),  .gclk(gp3b));

  always @(posedge gp0a)
    p0[31:0]  <= st_round ? n0_rnd[31:0]  : st_cend ? p0[31:0]  ^ m[31:0]  : i0[31:0];
  always @(posedge gp0b)
    p0[63:32] <= st_round ? n0_rnd[63:32] : st_cend ? p0[63:32] ^ m[63:32] : i0[63:32];
  always @(posedge gp1h)
    p1[63:36] <= st_round ? n1_rnd[63:36] : i1[63:36];
  always @(posedge gp1m)
    p1[35:8]  <= st_round ? n1_rnd[35:8] : i1[35:8];
  always @(posedge gp1l)
    p1[7:0]   <= st_round ? n1_rnd[7:0] : st_fmid ? p1[7:0] ^ 8'hdd : i1[7:0];
  always @(posedge gp2h)
    p2[63:36] <= st_round ? n2_rnd[63:36] : i2[63:36];
  always @(posedge gp2m)
    p2[35:8]  <= st_round ? n2_rnd[35:8] : i2[35:8];
  always @(posedge gp2l)
    p2[7:0]   <= st_round ? n2_rnd[7:0] : st_fst ? p2[7:0] ^ (cfg_long ? 8'hee : 8'hff) : i2[7:0];
  always @(posedge gp3a)
    p3[31:0]  <= st_round ? n3_rnd[31:0]  : st_cst ? p3[31:0]  ^ m[31:0]  : i3[31:0];
  always @(posedge gp3b)
    p3[63:32] <= st_round ? n3_rnd[63:32] : st_cst ? p3[63:32] ^ m[63:32] : i3[63:32];

                                                                            
  wire [63:0] fold = p0 ^ p1 ^ p2 ^ p3;
  wire gw0, gw1, gw2, gw3;
                                                                              
  siphash_cg cg_w0 (.clk(gct), .en(st_fmid), .gclk(gw0));
  siphash_cg cg_w1 (.clk(gct), .en(st_fmid), .gclk(gw1));
  siphash_cg cg_w2 (.clk(gct), .en(st_fend), .gclk(gw2));
  siphash_cg cg_w3 (.clk(gct), .en(st_fend), .gclk(gw3));
  reg [31:0] word0, word1, word2, word3;
  always @(posedge gw0) word0 <= fold[31:0];
  always @(posedge gw1) word1 <= fold[63:32];
  always @(posedge gw2) word2 <= fold[31:0];
  always @(posedge gw3) word3 <= fold[63:32];

                                                                             
                                                                         
                                                                         
                                                                             
                                    
  wire gctl;
  siphash_cg cg_ctl (.clk(gct), .en(en_ct), .gclk(gctl));
  always @(posedge gctl or negedge rst_c) begin
    if (!rst_c) begin
      state    <= S_IDLE;
      after    <= 2'd0;
      cnt      <= 5'd0;
      cfg_long <= 1'b0;
      valid    <= 1'b0;
    end else begin
      if (w_cfg) cfg_long <= write_data[0];
      if (cmd_init) valid <= 1'b0;
      else if ((st_fmid & ~cfg_long) | st_fend) valid <= 1'b1;
      case (state)
        S_IDLE: begin
          if (cmd_comp)     state <= S_CST;
          else if (cmd_fin) state <= S_FST;
        end
        S_CST: begin
          cnt   <= {rc - 4'd1, 1'b1};
          after <= 2'd0;
          state <= S_ROUND;
        end
        S_FST: begin
          cnt   <= {rd_cnt - 4'd1, 1'b1};
          after <= 2'd1;
          state <= S_ROUND;
        end
        S_ROUND: begin
          cnt <= cnt - 5'd1;
          if (last)
            state <= (after == 2'd0) ? S_CEND : (after == 2'd1) ? S_FMID : S_FEND;
        end
        S_FMID: begin
          if (cfg_long) begin
            cnt   <= {rd_cnt - 4'd1, 1'b1};
            after <= 2'd2;
            state <= S_ROUND;
          end else
            state <= S_IDLE;
        end
        default: state <= S_IDLE;                
      endcase
    end
  end

  wire done = st_cend | (st_fmid & ~cfg_long) | st_fend;
                                                                        
                                                                         
                                                                          
                                                 
  always @(posedge gct or negedge rst_c) begin
    if (!rst_c) begin
      ok_lo <= 1'b0;
      ok_hi <= 1'b0;
    end else begin
      ok_lo <= reset_n & (ok_lo | st_fmid);
      ok_hi <= reset_n & (ok_hi | st_fend);
    end
  end
                                                                       
  assign busy = |state;

                                                                              
  siphash_rdpath u_rd (.cs(cs), .we(we), .addr(addr), .ok_lo(ok_lo), .ok_hi(ok_hi),
                       .busy(busy), .valid(valid), .param(param), .word0(word0),
                       .word1(word1), .word2(word2), .word3(word3), .q(read_data));

endmodule
`default_nettype wire
