                                                                         
                                                                                  
  
                                                                                  
                                                                         
                                              
                                          
                                       
                                                                             
                                                                        
                                                                                
  
                                                                                
                                                                           
                                                                    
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
  wire [15:0] xn, yn;
  wire p0;
  wire g0;
  wire p1;
  wire g1;
  wire p2;
  wire g2;
  wire p3;
  wire g3;
  wire p4;
  wire g4;
  wire p5;
  wire g5;
  wire p6;
  wire g6;
  wire p7;
  wire g7;
  wire p8;
  wire g8;
  wire p9;
  wire g9;
  wire p10;
  wire g10;
  wire p11;
  wire g11;
  wire p12;
  wire g12;
  wire p13;
  wire g13;
  wire p14;
  wire g14;
  wire p15;
  wire g15;
  wire G1_0;
  wire P1_0;
  wire G3_0;
  wire P3_0;
  wire G5_0;
  wire P5_0;
  wire G7_0;
  wire P7_0;
  wire G9_0;
  wire P9_0;
  wire G11_0;
  wire P11_0;
  wire G13_0;
  wire P13_0;
  wire G15_0;
  wire P15_0;
  wire G3_1;
  wire P3_1;
  wire G7_1;
  wire P7_1;
  wire G11_1;
  wire P11_1;
  wire G15_1;
  wire P15_1;
  wire G7_2;
  wire P7_2;
  wire G15_2;
  wire P15_2;
  wire G15_3;
  wire P15_3;
  wire G7_2_i;
  wire P7_2_i;
  wire G11_6;
  wire P11_6;
  wire G3_1_i;
  wire P3_1_i;
  wire G5_5;
  wire P5_5;
  wire G9_5;
  wire P9_5;
  wire G13_5;
  wire P13_5;
  wire G1_0_i;
  wire P1_0_i;
  wire G2_4;
  wire P2_4;
  wire G4_4;
  wire P4_4;
  wire G6_4;
  wire P6_4;
  wire G8_4;
  wire P8_4;
  wire G10_4;
  wire P10_4;
  wire G11_6_i;
  wire P11_6_i;
  wire G12_4;
  wire P12_4;
  wire G14_4;
  wire P14_4;
  wire neg;
  wire nneg;
  wire d1;
  wire e1;
  wire f1;
  wire d2;
  wire e2;
  wire f2;
  wire d3;
  wire e3;
  wire f3;
  wire d4;
  wire e4;
  wire f4;
  wire d5;
  wire e5;
  wire f5;
  wire d6;
  wire e6;
  wire f6;
  wire d7;
  wire e7;
  wire f7;
  wire d8;
  wire e8;
  wire f8;
  wire d9;
  wire e9;
  wire f9;
  wire d10;
  wire e10;
  wire f10;
  wire d11;
  wire e11;
  wire f11;
  wire d12;
  wire e12;
  wire f12;
  wire d13;
  wire e13;
  wire f13;
  wire d14;
  wire e14;
  wire f14;
  wire d15;
  wire e15;
  wire f15;
  wire xn_0_t0;
  wire xn_0_t1;
  wire xn_0_t2;
  wire xn_1_t0;
  wire xn_1_t1;
  wire xn_1_t2;
  wire xn_2_t0;
  wire xn_2_t1;
  wire xn_2_t2;
  wire xn_3_t0;
  wire xn_3_t1;
  wire xn_3_t2;
  wire xn_4_t0;
  wire xn_4_t1;
  wire xn_4_t2;
  wire xn_5_t0;
  wire xn_5_t1;
  wire xn_5_t2;
  wire xn_6_t0;
  wire xn_6_t1;
  wire xn_6_t2;
  wire xn_7_t0;
  wire xn_7_t1;
  wire xn_7_t2;
  wire xn_8_t0;
  wire xn_8_t1;
  wire xn_8_t2;
  wire xn_9_t0;
  wire xn_9_t1;
  wire xn_9_t2;
  wire xn_10_t0;
  wire xn_10_t1;
  wire xn_10_t2;
  wire xn_11_t0;
  wire xn_11_t1;
  wire xn_11_t2;
  wire xn_12_t0;
  wire xn_12_t1;
  wire xn_12_t2;
  wire xn_13_t0;
  wire xn_13_t1;
  wire xn_14_t0;
  wire xn_14_t1;
  wire xn_15_t0;
  wire yn_0_t0;
  wire yn_0_t1;
  wire yn_1_t0;
  wire yn_1_t1;
  wire yn_2_t0;
  wire yn_2_t1;
  wire yn_3_t0;
  wire yn_3_t1;
  wire yn_4_t0;
  wire yn_4_t1;
  wire yn_5_t0;
  wire yn_5_t1;
  wire yn_6_t0;
  wire yn_6_t1;
  wire yn_7_t0;
  wire yn_7_t1;
  wire yn_8_t0;
  wire yn_8_t1;
  wire yn_9_t0;
  wire yn_9_t1;
  wire yn_10_t0;
  wire yn_10_t1;
  wire yn_11_t0;
  wire yn_11_t1;
  wire yn_12_t0;
  wire yn_12_t1;
  wire yn_13_t0;
  wire yn_13_t1;
  wire yn_14_t0;
  wire yn_14_t1;
  wire yn_15_t0;
  wire yn_15_t1;
  wire sel_x;
  wire sel_x_n;
  wire sel_y;
  wire sel_y_n;
  wire grow;
  wire grow_n;
  wire rv_n;
  wire busy_d;

                                                                             
  wire x0   = x[0];
  wire y0   = y[0];
  wire zero = ~|x;
  wire k0   = ~|k;

  wire idle  = ~busy;
  wire both  = busy &  x0 &  y0;
  wire swap  = busy &  x0 & ~y0;
  wire xeven = busy & ~x0;                                             

  wire xe1 = xeven & (~y0 | x[1]);
  wire xe2 = xeven & y0 & ~x[1];
  wire strip = busy & ~x0 & ~y0 & ~zero;
  wire s1 = both & (~p1);
  wire s2 = both & (p1 & ~p2);
  wire s3 = both & (p1 & p2 & ~p3);
  wire s4 = both & (p1 & p2 & p3);

                                                                
                                                              
                                               
                                        
  wire hold     = busy & ~x0 & (y0 ? ~(zero & ~k0) : zero & k0);
  wire both_k0  = both & k0;
  wire both_nk0 = both & ~k0;
  wire grow0    = busy & ~k0 & zero;
  wire fin0     = busy & k0 & zero;
  wire fin1     = busy & k0 & x0;
                                                                               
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

                                                                              
  g_xnor2 u_xnor2_1 (.a(x[0]), .b(y[0]), .y(p0));
  g_nor2b u_nor2b_1 (.a(y[0]), .bn(x[0]), .y(g0));
  g_xnor2 u_xnor2_2 (.a(x[1]), .b(y[1]), .y(p1));
  g_nor2b u_nor2b_2 (.a(y[1]), .bn(x[1]), .y(g1));
  g_xnor2 u_xnor2_3 (.a(x[2]), .b(y[2]), .y(p2));
  g_nor2b u_nor2b_3 (.a(y[2]), .bn(x[2]), .y(g2));
  g_xnor2 u_xnor2_4 (.a(x[3]), .b(y[3]), .y(p3));
  g_nor2b u_nor2b_4 (.a(y[3]), .bn(x[3]), .y(g3));
  g_xnor2 u_xnor2_5 (.a(x[4]), .b(y[4]), .y(p4));
  g_nor2b u_nor2b_5 (.a(y[4]), .bn(x[4]), .y(g4));
  g_xnor2 u_xnor2_6 (.a(x[5]), .b(y[5]), .y(p5));
  g_nor2b u_nor2b_6 (.a(y[5]), .bn(x[5]), .y(g5));
  g_xnor2 u_xnor2_7 (.a(x[6]), .b(y[6]), .y(p6));
  g_nor2b u_nor2b_7 (.a(y[6]), .bn(x[6]), .y(g6));
  g_xnor2 u_xnor2_8 (.a(x[7]), .b(y[7]), .y(p7));
  g_nor2b u_nor2b_8 (.a(y[7]), .bn(x[7]), .y(g7));
  g_xnor2 u_xnor2_9 (.a(x[8]), .b(y[8]), .y(p8));
  g_nor2b u_nor2b_9 (.a(y[8]), .bn(x[8]), .y(g8));
  g_xnor2 u_xnor2_10 (.a(x[9]), .b(y[9]), .y(p9));
  g_nor2b u_nor2b_10 (.a(y[9]), .bn(x[9]), .y(g9));
  g_xnor2 u_xnor2_11 (.a(x[10]), .b(y[10]), .y(p10));
  g_nor2b u_nor2b_11 (.a(y[10]), .bn(x[10]), .y(g10));
  g_xnor2 u_xnor2_12 (.a(x[11]), .b(y[11]), .y(p11));
  g_nor2b u_nor2b_12 (.a(y[11]), .bn(x[11]), .y(g11));
  g_xnor2 u_xnor2_13 (.a(x[12]), .b(y[12]), .y(p12));
  g_nor2b u_nor2b_13 (.a(y[12]), .bn(x[12]), .y(g12));
  g_xnor2 u_xnor2_14 (.a(x[13]), .b(y[13]), .y(p13));
  g_nor2b u_nor2b_14 (.a(y[13]), .bn(x[13]), .y(g13));
  g_xnor2 u_xnor2_15 (.a(x[14]), .b(y[14]), .y(p14));
  g_nor2b u_nor2b_15 (.a(y[14]), .bn(x[14]), .y(g14));
  g_xnor2 u_xnor2_16 (.a(x[15]), .b(y[15]), .y(p15));
  g_nor2b u_nor2b_16 (.a(y[15]), .bn(x[15]), .y(g15));
  g_a21oi u_a21oi_1 (.a1(p1), .a2(g0), .b1(g1), .y(G1_0));
  g_nand2 u_nand2_1 (.a(p1), .b(p0), .y(P1_0));
  g_a21oi u_a21oi_2 (.a1(p3), .a2(g2), .b1(g3), .y(G3_0));
  g_nand2 u_nand2_2 (.a(p3), .b(p2), .y(P3_0));
  g_a21oi u_a21oi_3 (.a1(p5), .a2(g4), .b1(g5), .y(G5_0));
  g_nand2 u_nand2_3 (.a(p5), .b(p4), .y(P5_0));
  g_a21oi u_a21oi_4 (.a1(p7), .a2(g6), .b1(g7), .y(G7_0));
  g_nand2 u_nand2_4 (.a(p7), .b(p6), .y(P7_0));
  g_a21oi u_a21oi_5 (.a1(p9), .a2(g8), .b1(g9), .y(G9_0));
  g_nand2 u_nand2_5 (.a(p9), .b(p8), .y(P9_0));
  g_a21oi u_a21oi_6 (.a1(p11), .a2(g10), .b1(g11), .y(G11_0));
  g_nand2 u_nand2_6 (.a(p11), .b(p10), .y(P11_0));
  g_a21oi u_a21oi_7 (.a1(p13), .a2(g12), .b1(g13), .y(G13_0));
  g_nand2 u_nand2_7 (.a(p13), .b(p12), .y(P13_0));
  g_a21oi u_a21oi_8 (.a1(p15), .a2(g14), .b1(g15), .y(G15_0));
  g_nand2 u_nand2_8 (.a(p15), .b(p14), .y(P15_0));
  g_o21ai u_o21ai_1 (.a1(P3_0), .a2(G1_0), .b1(G3_0), .y(G3_1));
  g_nor2 u_nor2_1 (.a(P3_0), .b(P1_0), .y(P3_1));
  g_o21ai u_o21ai_2 (.a1(P7_0), .a2(G5_0), .b1(G7_0), .y(G7_1));
  g_nor2 u_nor2_2 (.a(P7_0), .b(P5_0), .y(P7_1));
  g_o21ai u_o21ai_3 (.a1(P11_0), .a2(G9_0), .b1(G11_0), .y(G11_1));
  g_nor2 u_nor2_3 (.a(P11_0), .b(P9_0), .y(P11_1));
  g_o21ai u_o21ai_4 (.a1(P15_0), .a2(G13_0), .b1(G15_0), .y(G15_1));
  g_nor2 u_nor2_4 (.a(P15_0), .b(P13_0), .y(P15_1));
  g_a21oi u_a21oi_9 (.a1(P7_1), .a2(G3_1), .b1(G7_1), .y(G7_2));
  g_nand2 u_nand2_9 (.a(P7_1), .b(P3_1), .y(P7_2));
  g_a21oi u_a21oi_10 (.a1(P15_1), .a2(G11_1), .b1(G15_1), .y(G15_2));
  g_nand2 u_nand2_10 (.a(P15_1), .b(P11_1), .y(P15_2));
  g_o21ai u_o21ai_5 (.a1(P15_2), .a2(G7_2), .b1(G15_2), .y(G15_3));
  g_nor2 u_nor2_5 (.a(P15_2), .b(P7_2), .y(P15_3));
  g_inv u_inv_1 (.a(G7_2), .y(G7_2_i));
  g_inv u_inv_2 (.a(P7_2), .y(P7_2_i));
  g_a21oi u_a21oi_11 (.a1(P11_1), .a2(G7_2_i), .b1(G11_1), .y(G11_6));
  g_nand2 u_nand2_11 (.a(P11_1), .b(P7_2_i), .y(P11_6));
  g_inv u_inv_3 (.a(G3_1), .y(G3_1_i));
  g_inv u_inv_4 (.a(P3_1), .y(P3_1_i));
  g_o21ai u_o21ai_6 (.a1(P5_0), .a2(G3_1_i), .b1(G5_0), .y(G5_5));
  g_nor2 u_nor2_6 (.a(P5_0), .b(P3_1_i), .y(P5_5));
  g_o21ai u_o21ai_7 (.a1(P9_0), .a2(G7_2), .b1(G9_0), .y(G9_5));
  g_nor2 u_nor2_7 (.a(P9_0), .b(P7_2), .y(P9_5));
  g_o21ai u_o21ai_8 (.a1(P13_0), .a2(G11_6), .b1(G13_0), .y(G13_5));
  g_nor2 u_nor2_8 (.a(P13_0), .b(P11_6), .y(P13_5));
  g_inv u_inv_5 (.a(G1_0), .y(G1_0_i));
  g_inv u_inv_6 (.a(P1_0), .y(P1_0_i));
  g_a21oi u_a21oi_12 (.a1(p2), .a2(G1_0_i), .b1(g2), .y(G2_4));
  g_nand2 u_nand2_12 (.a(p2), .b(P1_0_i), .y(P2_4));
  g_a21oi u_a21oi_13 (.a1(p4), .a2(G3_1), .b1(g4), .y(G4_4));
  g_nand2 u_nand2_13 (.a(p4), .b(P3_1), .y(P4_4));
  g_a21oi u_a21oi_14 (.a1(p6), .a2(G5_5), .b1(g6), .y(G6_4));
  g_nand2 u_nand2_14 (.a(p6), .b(P5_5), .y(P6_4));
  g_a21oi u_a21oi_15 (.a1(p8), .a2(G7_2_i), .b1(g8), .y(G8_4));
  g_nand2 u_nand2_15 (.a(p8), .b(P7_2_i), .y(P8_4));
  g_a21oi u_a21oi_16 (.a1(p10), .a2(G9_5), .b1(g10), .y(G10_4));
  g_nand2 u_nand2_16 (.a(p10), .b(P9_5), .y(P10_4));
  g_inv u_inv_7 (.a(G11_6), .y(G11_6_i));
  g_inv u_inv_8 (.a(P11_6), .y(P11_6_i));
  g_a21oi u_a21oi_17 (.a1(p12), .a2(G11_6_i), .b1(g12), .y(G12_4));
  g_nand2 u_nand2_17 (.a(p12), .b(P11_6_i), .y(P12_4));
  g_a21oi u_a21oi_18 (.a1(p14), .a2(G13_5), .b1(g14), .y(G14_4));
  g_nand2 u_nand2_18 (.a(p14), .b(P13_5), .y(P14_4));
  g_nor2 u_nor2_9 (.a(G15_3), .b(P15_3), .y(neg));
  g_inv u_inv_9 (.a(neg), .y(nneg));
  g_xor2 u_xor2_1 (.a(p1), .b(g0), .y(e1));
  g_nor2 u_nor2_10 (.a(neg), .b(p0), .y(f1));
  g_xnor2 u_xnor2_17 (.a(e1), .b(f1), .y(d1));
  g_xnor2 u_xnor2_18 (.a(p2), .b(G1_0), .y(e2));
  g_nand2 u_nand2_19 (.a(nneg), .b(P1_0), .y(f2));
  g_xor2 u_xor2_2 (.a(e2), .b(f2), .y(d2));
  g_xnor2 u_xnor2_19 (.a(p3), .b(G2_4), .y(e3));
  g_nand2 u_nand2_20 (.a(nneg), .b(P2_4), .y(f3));
  g_xor2 u_xor2_3 (.a(e3), .b(f3), .y(d3));
  g_xor2 u_xor2_4 (.a(p4), .b(G3_1), .y(e4));
  g_nor2 u_nor2_11 (.a(neg), .b(P3_1), .y(f4));
  g_xnor2 u_xnor2_20 (.a(e4), .b(f4), .y(d4));
  g_xnor2 u_xnor2_21 (.a(p5), .b(G4_4), .y(e5));
  g_nand2 u_nand2_21 (.a(nneg), .b(P4_4), .y(f5));
  g_xor2 u_xor2_5 (.a(e5), .b(f5), .y(d5));
  g_xor2 u_xor2_6 (.a(p6), .b(G5_5), .y(e6));
  g_nor2 u_nor2_12 (.a(neg), .b(P5_5), .y(f6));
  g_xnor2 u_xnor2_22 (.a(e6), .b(f6), .y(d6));
  g_xnor2 u_xnor2_23 (.a(p7), .b(G6_4), .y(e7));
  g_nand2 u_nand2_22 (.a(nneg), .b(P6_4), .y(f7));
  g_xor2 u_xor2_7 (.a(e7), .b(f7), .y(d7));
  g_xnor2 u_xnor2_24 (.a(p8), .b(G7_2), .y(e8));
  g_nand2 u_nand2_23 (.a(nneg), .b(P7_2), .y(f8));
  g_xor2 u_xor2_8 (.a(e8), .b(f8), .y(d8));
  g_xnor2 u_xnor2_25 (.a(p9), .b(G8_4), .y(e9));
  g_nand2 u_nand2_24 (.a(nneg), .b(P8_4), .y(f9));
  g_xor2 u_xor2_9 (.a(e9), .b(f9), .y(d9));
  g_xor2 u_xor2_10 (.a(p10), .b(G9_5), .y(e10));
  g_nor2 u_nor2_13 (.a(neg), .b(P9_5), .y(f10));
  g_xnor2 u_xnor2_26 (.a(e10), .b(f10), .y(d10));
  g_xnor2 u_xnor2_27 (.a(p11), .b(G10_4), .y(e11));
  g_nand2 u_nand2_25 (.a(nneg), .b(P10_4), .y(f11));
  g_xor2 u_xor2_11 (.a(e11), .b(f11), .y(d11));
  g_xnor2 u_xnor2_28 (.a(p12), .b(G11_6), .y(e12));
  g_nand2 u_nand2_26 (.a(nneg), .b(P11_6), .y(f12));
  g_xor2 u_xor2_12 (.a(e12), .b(f12), .y(d12));
  g_xnor2 u_xnor2_29 (.a(p13), .b(G12_4), .y(e13));
  g_nand2 u_nand2_27 (.a(nneg), .b(P12_4), .y(f13));
  g_xor2 u_xor2_13 (.a(e13), .b(f13), .y(d13));
  g_xor2 u_xor2_14 (.a(p14), .b(G13_5), .y(e14));
  g_nor2 u_nor2_14 (.a(neg), .b(P13_5), .y(f14));
  g_xnor2 u_xnor2_30 (.a(e14), .b(f14), .y(d14));
  g_xnor2 u_xnor2_31 (.a(p15), .b(G14_4), .y(e15));
  g_nand2 u_nand2_28 (.a(nneg), .b(P14_4), .y(f15));
  g_xor2 u_xor2_15 (.a(e15), .b(f15), .y(d15));
  g_a222oi u_a222oi_1 (.a1(idle), .a2(req_msg[16]), .b1(xe1), .b2(x[1]), .c1(xe2), .c2(x[2]), .y(xn_0_t0));
  g_a222oi u_a222oi_2 (.a1(swap), .a2(swap), .b1(s1), .b2(d1), .c1(s2), .c2(d2), .y(xn_0_t1));
  g_a22oi u_a22oi_1 (.a1(s3), .a2(d3), .b1(s4), .b2(d4), .y(xn_0_t2));
  g_nand3 u_nand3_1 (.a(xn_0_t0), .b(xn_0_t1), .c(xn_0_t2), .y(xn[0]));
  g_a222oi u_a222oi_3 (.a1(idle), .a2(req_msg[17]), .b1(xe1), .b2(x[2]), .c1(xe2), .c2(x[3]), .y(xn_1_t0));
  g_a222oi u_a222oi_4 (.a1(swap), .a2(d1), .b1(s1), .b2(d2), .c1(s2), .c2(d3), .y(xn_1_t1));
  g_a22oi u_a22oi_2 (.a1(s3), .a2(d4), .b1(s4), .b2(d5), .y(xn_1_t2));
  g_nand3 u_nand3_2 (.a(xn_1_t0), .b(xn_1_t1), .c(xn_1_t2), .y(xn[1]));
  g_a222oi u_a222oi_5 (.a1(idle), .a2(req_msg[18]), .b1(xe1), .b2(x[3]), .c1(xe2), .c2(x[4]), .y(xn_2_t0));
  g_a222oi u_a222oi_6 (.a1(swap), .a2(d2), .b1(s1), .b2(d3), .c1(s2), .c2(d4), .y(xn_2_t1));
  g_a22oi u_a22oi_3 (.a1(s3), .a2(d5), .b1(s4), .b2(d6), .y(xn_2_t2));
  g_nand3 u_nand3_3 (.a(xn_2_t0), .b(xn_2_t1), .c(xn_2_t2), .y(xn[2]));
  g_a222oi u_a222oi_7 (.a1(idle), .a2(req_msg[19]), .b1(xe1), .b2(x[4]), .c1(xe2), .c2(x[5]), .y(xn_3_t0));
  g_a222oi u_a222oi_8 (.a1(swap), .a2(d3), .b1(s1), .b2(d4), .c1(s2), .c2(d5), .y(xn_3_t1));
  g_a22oi u_a22oi_4 (.a1(s3), .a2(d6), .b1(s4), .b2(d7), .y(xn_3_t2));
  g_nand3 u_nand3_4 (.a(xn_3_t0), .b(xn_3_t1), .c(xn_3_t2), .y(xn[3]));
  g_a222oi u_a222oi_9 (.a1(idle), .a2(req_msg[20]), .b1(xe1), .b2(x[5]), .c1(xe2), .c2(x[6]), .y(xn_4_t0));
  g_a222oi u_a222oi_10 (.a1(swap), .a2(d4), .b1(s1), .b2(d5), .c1(s2), .c2(d6), .y(xn_4_t1));
  g_a22oi u_a22oi_5 (.a1(s3), .a2(d7), .b1(s4), .b2(d8), .y(xn_4_t2));
  g_nand3 u_nand3_5 (.a(xn_4_t0), .b(xn_4_t1), .c(xn_4_t2), .y(xn[4]));
  g_a222oi u_a222oi_11 (.a1(idle), .a2(req_msg[21]), .b1(xe1), .b2(x[6]), .c1(xe2), .c2(x[7]), .y(xn_5_t0));
  g_a222oi u_a222oi_12 (.a1(swap), .a2(d5), .b1(s1), .b2(d6), .c1(s2), .c2(d7), .y(xn_5_t1));
  g_a22oi u_a22oi_6 (.a1(s3), .a2(d8), .b1(s4), .b2(d9), .y(xn_5_t2));
  g_nand3 u_nand3_6 (.a(xn_5_t0), .b(xn_5_t1), .c(xn_5_t2), .y(xn[5]));
  g_a222oi u_a222oi_13 (.a1(idle), .a2(req_msg[22]), .b1(xe1), .b2(x[7]), .c1(xe2), .c2(x[8]), .y(xn_6_t0));
  g_a222oi u_a222oi_14 (.a1(swap), .a2(d6), .b1(s1), .b2(d7), .c1(s2), .c2(d8), .y(xn_6_t1));
  g_a22oi u_a22oi_7 (.a1(s3), .a2(d9), .b1(s4), .b2(d10), .y(xn_6_t2));
  g_nand3 u_nand3_7 (.a(xn_6_t0), .b(xn_6_t1), .c(xn_6_t2), .y(xn[6]));
  g_a222oi u_a222oi_15 (.a1(idle), .a2(req_msg[23]), .b1(xe1), .b2(x[8]), .c1(xe2), .c2(x[9]), .y(xn_7_t0));
  g_a222oi u_a222oi_16 (.a1(swap), .a2(d7), .b1(s1), .b2(d8), .c1(s2), .c2(d9), .y(xn_7_t1));
  g_a22oi u_a22oi_8 (.a1(s3), .a2(d10), .b1(s4), .b2(d11), .y(xn_7_t2));
  g_nand3 u_nand3_8 (.a(xn_7_t0), .b(xn_7_t1), .c(xn_7_t2), .y(xn[7]));
  g_a222oi u_a222oi_17 (.a1(idle), .a2(req_msg[24]), .b1(xe1), .b2(x[9]), .c1(xe2), .c2(x[10]), .y(xn_8_t0));
  g_a222oi u_a222oi_18 (.a1(swap), .a2(d8), .b1(s1), .b2(d9), .c1(s2), .c2(d10), .y(xn_8_t1));
  g_a22oi u_a22oi_9 (.a1(s3), .a2(d11), .b1(s4), .b2(d12), .y(xn_8_t2));
  g_nand3 u_nand3_9 (.a(xn_8_t0), .b(xn_8_t1), .c(xn_8_t2), .y(xn[8]));
  g_a222oi u_a222oi_19 (.a1(idle), .a2(req_msg[25]), .b1(xe1), .b2(x[10]), .c1(xe2), .c2(x[11]), .y(xn_9_t0));
  g_a222oi u_a222oi_20 (.a1(swap), .a2(d9), .b1(s1), .b2(d10), .c1(s2), .c2(d11), .y(xn_9_t1));
  g_a22oi u_a22oi_10 (.a1(s3), .a2(d12), .b1(s4), .b2(d13), .y(xn_9_t2));
  g_nand3 u_nand3_10 (.a(xn_9_t0), .b(xn_9_t1), .c(xn_9_t2), .y(xn[9]));
  g_a222oi u_a222oi_21 (.a1(idle), .a2(req_msg[26]), .b1(xe1), .b2(x[11]), .c1(xe2), .c2(x[12]), .y(xn_10_t0));
  g_a222oi u_a222oi_22 (.a1(swap), .a2(d10), .b1(s1), .b2(d11), .c1(s2), .c2(d12), .y(xn_10_t1));
  g_a22oi u_a22oi_11 (.a1(s3), .a2(d13), .b1(s4), .b2(d14), .y(xn_10_t2));
  g_nand3 u_nand3_11 (.a(xn_10_t0), .b(xn_10_t1), .c(xn_10_t2), .y(xn[10]));
  g_a222oi u_a222oi_23 (.a1(idle), .a2(req_msg[27]), .b1(xe1), .b2(x[12]), .c1(xe2), .c2(x[13]), .y(xn_11_t0));
  g_a222oi u_a222oi_24 (.a1(swap), .a2(d11), .b1(s1), .b2(d12), .c1(s2), .c2(d13), .y(xn_11_t1));
  g_a22oi u_a22oi_12 (.a1(s3), .a2(d14), .b1(s4), .b2(d15), .y(xn_11_t2));
  g_nand3 u_nand3_12 (.a(xn_11_t0), .b(xn_11_t1), .c(xn_11_t2), .y(xn[11]));
  g_a222oi u_a222oi_25 (.a1(idle), .a2(req_msg[28]), .b1(xe1), .b2(x[13]), .c1(xe2), .c2(x[14]), .y(xn_12_t0));
  g_a22oi u_a22oi_13 (.a1(swap), .a2(d12), .b1(s1), .b2(d13), .y(xn_12_t1));
  g_a22oi u_a22oi_14 (.a1(s2), .a2(d14), .b1(s3), .b2(d15), .y(xn_12_t2));
  g_nand3 u_nand3_13 (.a(xn_12_t0), .b(xn_12_t1), .c(xn_12_t2), .y(xn[12]));
  g_a222oi u_a222oi_26 (.a1(idle), .a2(req_msg[29]), .b1(xe1), .b2(x[14]), .c1(xe2), .c2(x[15]), .y(xn_13_t0));
  g_a222oi u_a222oi_27 (.a1(swap), .a2(d13), .b1(s1), .b2(d14), .c1(s2), .c2(d15), .y(xn_13_t1));
  g_nand2 u_nand2_29 (.a(xn_13_t0), .b(xn_13_t1), .y(xn[13]));
  g_a22oi u_a22oi_15 (.a1(idle), .a2(req_msg[30]), .b1(xe1), .b2(x[15]), .y(xn_14_t0));
  g_a22oi u_a22oi_16 (.a1(swap), .a2(d14), .b1(s1), .b2(d15), .y(xn_14_t1));
  g_nand2 u_nand2_30 (.a(xn_14_t0), .b(xn_14_t1), .y(xn[14]));
  g_a22oi u_a22oi_17 (.a1(idle), .a2(req_msg[31]), .b1(swap), .b2(d15), .y(xn_15_t0));
  g_inv u_inv_10 (.a(xn_15_t0), .y(xn[15]));
  g_a22oi u_a22oi_18 (.a1(sel_y), .a2(y[0]), .b1(sel_x), .b2(x[0]), .y(yn_0_t0));
  g_a22oi u_a22oi_19 (.a1(idle), .a2(req_msg[0]), .b1(strip), .b2(y[1]), .y(yn_0_t1));
  g_nand2 u_nand2_31 (.a(yn_0_t0), .b(yn_0_t1), .y(yn[0]));
  g_a222oi u_a222oi_28 (.a1(sel_y), .a2(y[1]), .b1(sel_x), .b2(x[1]), .c1(idle), .c2(req_msg[1]), .y(yn_1_t0));
  g_a22oi u_a22oi_20 (.a1(strip), .a2(y[2]), .b1(grow), .b2(y[0]), .y(yn_1_t1));
  g_nand2 u_nand2_32 (.a(yn_1_t0), .b(yn_1_t1), .y(yn[1]));
  g_a222oi u_a222oi_29 (.a1(sel_y), .a2(y[2]), .b1(sel_x), .b2(x[2]), .c1(idle), .c2(req_msg[2]), .y(yn_2_t0));
  g_a22oi u_a22oi_21 (.a1(strip), .a2(y[3]), .b1(grow), .b2(y[1]), .y(yn_2_t1));
  g_nand2 u_nand2_33 (.a(yn_2_t0), .b(yn_2_t1), .y(yn[2]));
  g_a222oi u_a222oi_30 (.a1(sel_y), .a2(y[3]), .b1(sel_x), .b2(x[3]), .c1(idle), .c2(req_msg[3]), .y(yn_3_t0));
  g_a22oi u_a22oi_22 (.a1(strip), .a2(y[4]), .b1(grow), .b2(y[2]), .y(yn_3_t1));
  g_nand2 u_nand2_34 (.a(yn_3_t0), .b(yn_3_t1), .y(yn[3]));
  g_a222oi u_a222oi_31 (.a1(sel_y), .a2(y[4]), .b1(sel_x), .b2(x[4]), .c1(idle), .c2(req_msg[4]), .y(yn_4_t0));
  g_a22oi u_a22oi_23 (.a1(strip), .a2(y[5]), .b1(grow), .b2(y[3]), .y(yn_4_t1));
  g_nand2 u_nand2_35 (.a(yn_4_t0), .b(yn_4_t1), .y(yn[4]));
  g_a222oi u_a222oi_32 (.a1(sel_y), .a2(y[5]), .b1(sel_x), .b2(x[5]), .c1(idle), .c2(req_msg[5]), .y(yn_5_t0));
  g_a22oi u_a22oi_24 (.a1(strip), .a2(y[6]), .b1(grow), .b2(y[4]), .y(yn_5_t1));
  g_nand2 u_nand2_36 (.a(yn_5_t0), .b(yn_5_t1), .y(yn[5]));
  g_a222oi u_a222oi_33 (.a1(sel_y), .a2(y[6]), .b1(sel_x), .b2(x[6]), .c1(idle), .c2(req_msg[6]), .y(yn_6_t0));
  g_a22oi u_a22oi_25 (.a1(strip), .a2(y[7]), .b1(grow), .b2(y[5]), .y(yn_6_t1));
  g_nand2 u_nand2_37 (.a(yn_6_t0), .b(yn_6_t1), .y(yn[6]));
  g_a222oi u_a222oi_34 (.a1(sel_y), .a2(y[7]), .b1(sel_x), .b2(x[7]), .c1(idle), .c2(req_msg[7]), .y(yn_7_t0));
  g_a22oi u_a22oi_26 (.a1(strip), .a2(y[8]), .b1(grow), .b2(y[6]), .y(yn_7_t1));
  g_nand2 u_nand2_38 (.a(yn_7_t0), .b(yn_7_t1), .y(yn[7]));
  g_a222oi u_a222oi_35 (.a1(sel_y), .a2(y[8]), .b1(sel_x), .b2(x[8]), .c1(idle), .c2(req_msg[8]), .y(yn_8_t0));
  g_a22oi u_a22oi_27 (.a1(strip), .a2(y[9]), .b1(grow), .b2(y[7]), .y(yn_8_t1));
  g_nand2 u_nand2_39 (.a(yn_8_t0), .b(yn_8_t1), .y(yn[8]));
  g_a222oi u_a222oi_36 (.a1(sel_y), .a2(y[9]), .b1(sel_x), .b2(x[9]), .c1(idle), .c2(req_msg[9]), .y(yn_9_t0));
  g_a22oi u_a22oi_28 (.a1(strip), .a2(y[10]), .b1(grow), .b2(y[8]), .y(yn_9_t1));
  g_nand2 u_nand2_40 (.a(yn_9_t0), .b(yn_9_t1), .y(yn[9]));
  g_a222oi u_a222oi_37 (.a1(sel_y), .a2(y[10]), .b1(sel_x), .b2(x[10]), .c1(idle), .c2(req_msg[10]), .y(yn_10_t0));
  g_a22oi u_a22oi_29 (.a1(strip), .a2(y[11]), .b1(grow), .b2(y[9]), .y(yn_10_t1));
  g_nand2 u_nand2_41 (.a(yn_10_t0), .b(yn_10_t1), .y(yn[10]));
  g_a222oi u_a222oi_38 (.a1(sel_y), .a2(y[11]), .b1(sel_x), .b2(x[11]), .c1(idle), .c2(req_msg[11]), .y(yn_11_t0));
  g_a22oi u_a22oi_30 (.a1(strip), .a2(y[12]), .b1(grow), .b2(y[10]), .y(yn_11_t1));
  g_nand2 u_nand2_42 (.a(yn_11_t0), .b(yn_11_t1), .y(yn[11]));
  g_a222oi u_a222oi_39 (.a1(sel_y), .a2(y[12]), .b1(sel_x), .b2(x[12]), .c1(idle), .c2(req_msg[12]), .y(yn_12_t0));
  g_a22oi u_a22oi_31 (.a1(strip), .a2(y[13]), .b1(grow), .b2(y[11]), .y(yn_12_t1));
  g_nand2 u_nand2_43 (.a(yn_12_t0), .b(yn_12_t1), .y(yn[12]));
  g_a222oi u_a222oi_40 (.a1(sel_y), .a2(y[13]), .b1(sel_x), .b2(x[13]), .c1(idle), .c2(req_msg[13]), .y(yn_13_t0));
  g_a22oi u_a22oi_32 (.a1(strip), .a2(y[14]), .b1(grow), .b2(y[12]), .y(yn_13_t1));
  g_nand2 u_nand2_44 (.a(yn_13_t0), .b(yn_13_t1), .y(yn[13]));
  g_a222oi u_a222oi_41 (.a1(sel_y), .a2(y[14]), .b1(sel_x), .b2(x[14]), .c1(idle), .c2(req_msg[14]), .y(yn_14_t0));
  g_a22oi u_a22oi_33 (.a1(strip), .a2(y[15]), .b1(grow), .b2(y[13]), .y(yn_14_t1));
  g_nand2 u_nand2_45 (.a(yn_14_t0), .b(yn_14_t1), .y(yn[14]));
  g_a22oi u_a22oi_34 (.a1(sel_y), .a2(y[15]), .b1(sel_x), .b2(x[15]), .y(yn_15_t0));
  g_a22oi u_a22oi_35 (.a1(idle), .a2(req_msg[15]), .b1(grow), .b2(y[14]), .y(yn_15_t1));
  g_nand2 u_nand2_46 (.a(yn_15_t0), .b(yn_15_t1), .y(yn[15]));
  g_a21oi u_a21oi_19 (.a1(both), .a2(neg), .b1(swap), .y(sel_x_n));
  g_inv4 u_inv4_1 (.a(sel_x_n), .y(sel_x));
  g_a221oi u_a221oi_1 (.a1(G15_3), .a2(both), .b1(P15_3), .b2(both_k0), .c1(hold), .y(sel_y_n));
  g_inv4 u_inv4_2 (.a(sel_y_n), .y(sel_y));
  g_a21oi u_a21oi_20 (.a1(P15_3), .a2(both_nk0), .b1(grow0), .y(grow_n));
  g_inv4 u_inv4_3 (.a(grow_n), .y(grow));
  g_a21oi u_a21oi_21 (.a1(P15_3), .a2(fin1), .b1(fin0), .y(rv_n));
  g_inv u_inv_11 (.a(rv_n), .y(resp_val));
  g_a21oi u_a21oi_22 (.a1(resp_val), .a2(ret), .b1(nbusy_d), .y(busy_d));
  g_mux2 u_mux2_1 (.a0(kk[0]), .a1(km1[0]), .s(grow), .y(kn[0]));
  g_mux2 u_mux2_2 (.a0(kk[1]), .a1(km1[1]), .s(grow), .y(kn[1]));
  g_mux2 u_mux2_3 (.a0(kk[2]), .a1(km1[2]), .s(grow), .y(kn[2]));
  g_mux2 u_mux2_4 (.a0(kk[3]), .a1(km1[3]), .s(grow), .y(kn[3]));

endmodule

                                                                  
module g_a21oi(input wire a1, input wire a2, input wire b1, output wire y); assign y = ~((a1 & a2) | b1); endmodule
module g_a221oi(input wire a1, input wire a2, input wire b1, input wire b2, input wire c1, output wire y); assign y = ~((a1 & a2) | (b1 & b2) | c1); endmodule
module g_a222oi(input wire a1, input wire a2, input wire b1, input wire b2, input wire c1, input wire c2, output wire y); assign y = ~((a1 & a2) | (b1 & b2) | (c1 & c2)); endmodule
module g_a22oi(input wire a1, input wire a2, input wire b1, input wire b2, output wire y); assign y = ~((a1 & a2) | (b1 & b2)); endmodule
module g_inv(input wire a, output wire y); assign y = ~a; endmodule
module g_inv4(input wire a, output wire y); assign y = ~a; endmodule
module g_mux2(input wire a0, input wire a1, input wire s, output wire y); assign y = s ? a1 : a0; endmodule
module g_nand2(input wire a, input wire b, output wire y); assign y = ~(a & b); endmodule
module g_nand3(input wire a, input wire b, input wire c, output wire y); assign y = ~(a & b & c); endmodule
module g_nor2(input wire a, input wire b, output wire y); assign y = ~(a | b); endmodule
module g_nor2b(input wire a, input wire bn, output wire y); assign y = ~(a | ~bn); endmodule
module g_o21ai(input wire a1, input wire a2, input wire b1, output wire y); assign y = ~((a1 | a2) & b1); endmodule
module g_xnor2(input wire a, input wire b, output wire y); assign y = ~(a ^ b); endmodule
module g_xor2(input wire a, input wire b, output wire y); assign y = a ^ b; endmodule
