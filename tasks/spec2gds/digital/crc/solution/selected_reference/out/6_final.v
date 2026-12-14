module lfsr_crc (clk,
    data_in_valid,
    rst,
    crc_out,
    data_in,
    VDD,
    VSS);
 input clk;
 input data_in_valid;
 input rst;
 output [31:0] crc_out;
 input [7:0] data_in;
 inout VDD;
 inout VSS;

 wire g0;
 wire g1;
 wire g10;
 wire g11;
 wire g12;
 wire g13;
 wire g14;
 wire g15;
 wire g16;
 wire g17;
 wire g18;
 wire g19;
 wire g2;
 wire g20;
 wire g21;
 wire g22;
 wire g23;
 wire g24;
 wire g25;
 wire g26;
 wire g27;
 wire g28;
 wire g29;
 wire g3;
 wire g30;
 wire g31;
 wire g32;
 wire g33;
 wire g34;
 wire g35;
 wire g36;
 wire g37;
 wire g38;
 wire g39;
 wire g4;
 wire g40;
 wire g41;
 wire g42;
 wire g43;
 wire g44;
 wire g45;
 wire g46;
 wire g47;
 wire g48;
 wire g49;
 wire g5;
 wire g50;
 wire g51;
 wire g52;
 wire g53;
 wire g54;
 wire g55;
 wire g56;
 wire g57;
 wire g58;
 wire g6;
 wire g7;
 wire g8;
 wire g9;
 wire gclk;
 wire h0;
 wire h1;
 wire h10;
 wire h11;
 wire h12;
 wire h13;
 wire h14;
 wire h15;
 wire h16;
 wire h17;
 wire h18;
 wire h19;
 wire h2;
 wire h20;
 wire h21;
 wire h22;
 wire h23;
 wire h3;
 wire h4;
 wire h5;
 wire h6;
 wire h7;
 wire h8;
 wire h9;
 wire rqh;
 wire rqn;
 wire rqnh;
 wire \u_g0.a ;
 wire \u_g0.b ;
 wire \u_g1.a ;
 wire \u_g1.b ;
 wire \u_g10.a ;
 wire \u_g10.b ;
 wire \u_g20.b ;
 wire \u_g21.b ;
 wire \u_h0.a ;
 wire \u_h1.a ;
 wire \u_h10.a ;
 wire \u_h11.a ;
 wire \u_h12.a ;
 wire \u_h13.a ;
 wire \u_h14.a ;
 wire \u_h15.a ;
 wire \u_h16.a ;
 wire \u_h17.a ;
 wire \u_h18.a ;
 wire \u_h19.a ;
 wire \u_h2.a ;
 wire \u_h20.a ;
 wire \u_h21.a ;
 wire \u_h22.a ;
 wire \u_h23.a ;
 wire \u_h3.a ;
 wire \u_h4.a ;
 wire \u_h5.a ;
 wire \u_h6.a ;
 wire \u_h7.a ;
 wire \u_h8.a ;
 wire \u_h9.a ;
 wire \u_x0.a ;
 wire \u_x1.a ;
 wire \u_x2.a ;
 wire \u_x3.a ;
 wire \u_x4.a ;
 wire \u_x5.a ;
 wire \u_x6.a ;
 wire \u_x7.a ;
 wire \u_xr0.a ;
 wire \u_xr1.a ;
 wire \u_xr2.a ;
 wire \u_xr3.a ;
 wire \u_xr4.a ;
 wire \u_xr5.a ;
 wire \u_xr6.a ;
 wire \u_xr7.a ;

 sky130_fd_sc_hd__fill_1 FILLER_0_61 ();
 sky130_fd_sc_hd__fill_2 FILLER_10_34 ();
 sky130_fd_sc_hd__fill_1 FILLER_10_84 ();
 sky130_fd_sc_hd__fill_1 FILLER_11_59 ();
 sky130_fd_sc_hd__fill_2 FILLER_11_68 ();
 sky130_fd_sc_hd__fill_2 FILLER_13_21 ();
 sky130_fd_sc_hd__fill_1 FILLER_13_61 ();
 sky130_fd_sc_hd__fill_1 FILLER_1_29 ();
 sky130_fd_sc_hd__fill_2 FILLER_1_58 ();
 sky130_fd_sc_hd__fill_2 FILLER_1_75 ();
 sky130_fd_sc_hd__fill_1 FILLER_1_77 ();
 sky130_fd_sc_hd__fill_1 FILLER_2_52 ();
 sky130_fd_sc_hd__fill_1 FILLER_3_23 ();
 sky130_fd_sc_hd__fill_1 FILLER_3_43 ();
 sky130_fd_sc_hd__fill_4 FILLER_3_78 ();
 sky130_fd_sc_hd__fill_2 FILLER_3_82 ();
 sky130_fd_sc_hd__fill_1 FILLER_3_84 ();
 sky130_fd_sc_hd__fill_1 FILLER_4_31 ();
 sky130_fd_sc_hd__fill_1 FILLER_4_64 ();
 sky130_fd_sc_hd__fill_1 FILLER_4_68 ();
 sky130_fd_sc_hd__fill_2 FILLER_5_55 ();
 sky130_fd_sc_hd__fill_2 FILLER_5_76 ();
 sky130_fd_sc_hd__fill_1 FILLER_6_54 ();
 sky130_fd_sc_hd__fill_1 FILLER_7_70 ();
 sky130_fd_sc_hd__fill_1 FILLER_8_22 ();
 sky130_fd_sc_hd__fill_1 FILLER_8_66 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_0_0 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_0_1 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_10_11 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_11_12 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_12_13 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_13_14 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_13_15 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_1_2 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_2_3 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_3_4 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_4_5 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_5_6 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_6_7 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_7_8 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_8_9 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_9_10 ();
 sky130_fd_sc_hd__dfxtp_1 _00_ (.D(g20),
    .Q(\u_xr0.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _01_ (.D(g22),
    .Q(\u_xr1.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _02_ (.D(g24),
    .Q(\u_xr2.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _03_ (.D(g26),
    .Q(\u_xr3.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _04_ (.D(g28),
    .Q(\u_xr4.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _05_ (.D(g29),
    .Q(\u_xr5.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _06_ (.D(g30),
    .Q(\u_xr6.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _07_ (.D(g32),
    .Q(\u_xr7.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _08_ (.D(g33),
    .Q(\u_h0.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _09_ (.D(g34),
    .Q(\u_h1.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _10_ (.D(g35),
    .Q(\u_h2.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _11_ (.D(g36),
    .Q(\u_h3.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _12_ (.D(g37),
    .Q(\u_h4.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _13_ (.D(g38),
    .Q(\u_h5.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _14_ (.D(g40),
    .Q(\u_h6.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _15_ (.D(g42),
    .Q(\u_h7.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _16_ (.D(g43),
    .Q(\u_h8.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _17_ (.D(g45),
    .Q(\u_h9.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _18_ (.D(g47),
    .Q(\u_h10.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _19_ (.D(g49),
    .Q(\u_h11.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _20_ (.D(g50),
    .Q(\u_h12.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _21_ (.D(g51),
    .Q(\u_h13.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _22_ (.D(g52),
    .Q(\u_h14.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _23_ (.D(g53),
    .Q(\u_h15.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _24_ (.D(g54),
    .Q(\u_h16.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _25_ (.D(g55),
    .Q(\u_h17.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _26_ (.D(g56),
    .Q(\u_h18.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _27_ (.D(g57),
    .Q(\u_h19.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _28_ (.D(g18),
    .Q(\u_h20.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _29_ (.D(g58),
    .Q(\u_h21.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _30_ (.D(g12),
    .Q(\u_h22.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__dfxtp_1 _31_ (.D(g0),
    .Q(\u_h23.a ),
    .CLK(gclk));
 sky130_fd_sc_hd__xor2_2 \u_g0.genblk1.g.c  (.A(\u_g0.a ),
    .B(\u_g0.b ),
    .X(g0));
 sky130_fd_sc_hd__xor2_2 \u_g1.genblk1.g.c  (.A(\u_g1.a ),
    .B(\u_g1.b ),
    .X(g1));
 sky130_fd_sc_hd__xor2_1 \u_g10.g.c  (.A(\u_g10.a ),
    .B(\u_g10.b ),
    .X(g10));
 sky130_fd_sc_hd__xor2_1 \u_g11.g.c  (.A(\u_g1.b ),
    .B(g0),
    .X(g11));
 sky130_fd_sc_hd__xor2_1 \u_g12.g.c  (.A(g1),
    .B(g0),
    .X(g12));
 sky130_fd_sc_hd__xnor2_1 \u_g13.genblk1.genblk1.genblk1.g.c  (.A(g3),
    .B(g6),
    .Y(g13));
 sky130_fd_sc_hd__xnor2_1 \u_g14.genblk1.genblk1.genblk1.g.c  (.A(g8),
    .B(g0),
    .Y(g14));
 sky130_fd_sc_hd__xnor2_1 \u_g15.genblk1.genblk1.genblk1.g.c  (.A(g5),
    .B(g7),
    .Y(g15));
 sky130_fd_sc_hd__xnor2_1 \u_g16.genblk1.genblk1.genblk1.g.c  (.A(g2),
    .B(\u_g10.b ),
    .Y(g16));
 sky130_fd_sc_hd__xnor2_1 \u_g17.genblk1.genblk1.genblk1.g.c  (.A(g9),
    .B(g3),
    .Y(g17));
 sky130_fd_sc_hd__xor2_1 \u_g18.g.c  (.A(g10),
    .B(g1),
    .X(g18));
 sky130_fd_sc_hd__xor2_1 \u_g19.g.c  (.A(g9),
    .B(g6),
    .X(g19));
 sky130_fd_sc_hd__xor2_1 \u_g2.g.c  (.A(\u_g1.a ),
    .B(\u_g0.a ),
    .X(g2));
 sky130_fd_sc_hd__xor2_1 \u_g20.g.c  (.A(h0),
    .B(\u_g20.b ),
    .X(g20));
 sky130_fd_sc_hd__xnor2_1 \u_g21.genblk1.genblk1.genblk1.g.c  (.A(h1),
    .B(\u_g21.b ),
    .Y(g21));
 sky130_fd_sc_hd__xor2_1 \u_g22.g.c  (.A(\u_g1.a ),
    .B(g21),
    .X(g22));
 sky130_fd_sc_hd__xor2_1 \u_g23.g.c  (.A(h2),
    .B(\u_g10.a ),
    .X(g23));
 sky130_fd_sc_hd__xor2_1 \u_g24.g.c  (.A(g2),
    .B(g23),
    .X(g24));
 sky130_fd_sc_hd__xor2_1 \u_g25.g.c  (.A(h3),
    .B(\u_g10.b ),
    .X(g25));
 sky130_fd_sc_hd__xor2_1 \u_g26.g.c  (.A(g4),
    .B(g25),
    .X(g26));
 sky130_fd_sc_hd__xor2_1 \u_g27.g.c  (.A(h4),
    .B(g1),
    .X(g27));
 sky130_fd_sc_hd__xor2_1 \u_g28.g.c  (.A(g5),
    .B(g27),
    .X(g28));
 sky130_fd_sc_hd__xnor2_1 \u_g29.genblk1.genblk1.genblk1.g.c  (.A(h5),
    .B(g14),
    .Y(g29));
 sky130_fd_sc_hd__xor2_1 \u_g3.g.c  (.A(\u_g21.b ),
    .B(\u_g1.b ),
    .X(g3));
 sky130_fd_sc_hd__xor2_1 \u_g30.g.c  (.A(h6),
    .B(g10),
    .X(g30));
 sky130_fd_sc_hd__xor2_1 \u_g31.g.c  (.A(h7),
    .B(\u_g10.b ),
    .X(g31));
 sky130_fd_sc_hd__xor2_1 \u_g32.g.c  (.A(g1),
    .B(g31),
    .X(g32));
 sky130_fd_sc_hd__xor2_1 \u_g33.g.c  (.A(h8),
    .B(g11),
    .X(g33));
 sky130_fd_sc_hd__xnor2_1 \u_g34.genblk1.genblk1.genblk1.g.c  (.A(h9),
    .B(\u_g0.b ),
    .Y(g34));
 sky130_fd_sc_hd__xor2_1 \u_g35.g.c  (.A(h10),
    .B(\u_g20.b ),
    .X(g35));
 sky130_fd_sc_hd__xnor2_1 \u_g36.genblk1.genblk1.genblk1.g.c  (.A(h11),
    .B(\u_g21.b ),
    .Y(g36));
 sky130_fd_sc_hd__xnor2_1 \u_g37.genblk1.genblk1.genblk1.g.c  (.A(h12),
    .B(g7),
    .Y(g37));
 sky130_fd_sc_hd__xor2_1 \u_g38.g.c  (.A(h13),
    .B(g16),
    .X(g38));
 sky130_fd_sc_hd__xnor2_1 \u_g39.genblk1.genblk1.genblk1.g.c  (.A(h14),
    .B(\u_g1.b ),
    .Y(g39));
 sky130_fd_sc_hd__xor2_1 \u_g4.g.c  (.A(\u_g0.a ),
    .B(\u_g20.b ),
    .X(g4));
 sky130_fd_sc_hd__xor2_1 \u_g40.g.c  (.A(g4),
    .B(g39),
    .X(g40));
 sky130_fd_sc_hd__xor2_1 \u_g41.g.c  (.A(h15),
    .B(\u_g0.b ),
    .X(g41));
 sky130_fd_sc_hd__xor2_1 \u_g42.g.c  (.A(g5),
    .B(g41),
    .X(g42));
 sky130_fd_sc_hd__xnor2_1 \u_g43.genblk1.genblk1.genblk1.g.c  (.A(h16),
    .B(g15),
    .Y(g43));
 sky130_fd_sc_hd__xor2_1 \u_g44.g.c  (.A(h17),
    .B(g8),
    .X(g44));
 sky130_fd_sc_hd__xor2_1 \u_g45.g.c  (.A(g16),
    .B(g44),
    .X(g45));
 sky130_fd_sc_hd__xor2_1 \u_g46.g.c  (.A(h18),
    .B(g4),
    .X(g46));
 sky130_fd_sc_hd__xor2_1 \u_g47.g.c  (.A(g18),
    .B(g46),
    .X(g47));
 sky130_fd_sc_hd__xor2_1 \u_g48.g.c  (.A(h19),
    .B(g0),
    .X(g48));
 sky130_fd_sc_hd__xor2_1 \u_g49.g.c  (.A(g17),
    .B(g48),
    .X(g49));
 sky130_fd_sc_hd__xor2_1 \u_g5.g.c  (.A(\u_g20.b ),
    .B(\u_g21.b ),
    .X(g5));
 sky130_fd_sc_hd__xor2_1 \u_g50.g.c  (.A(h20),
    .B(g13),
    .X(g50));
 sky130_fd_sc_hd__xor2_1 \u_g51.g.c  (.A(h21),
    .B(g19),
    .X(g51));
 sky130_fd_sc_hd__xnor2_1 \u_g52.genblk1.genblk1.genblk1.g.c  (.A(h22),
    .B(g17),
    .Y(g52));
 sky130_fd_sc_hd__xor2_1 \u_g53.g.c  (.A(h23),
    .B(g13),
    .X(g53));
 sky130_fd_sc_hd__xor2_1 \u_g54.g.c  (.A(\u_g1.a ),
    .B(g19),
    .X(g54));
 sky130_fd_sc_hd__xor2_1 \u_g55.g.c  (.A(g2),
    .B(g17),
    .X(g55));
 sky130_fd_sc_hd__xor2_1 \u_g56.g.c  (.A(g11),
    .B(g15),
    .X(g56));
 sky130_fd_sc_hd__xor2_1 \u_g57.g.c  (.A(\u_g10.b ),
    .B(g14),
    .X(g57));
 sky130_fd_sc_hd__xnor2_1 \u_g58.genblk1.genblk1.genblk1.g.c  (.A(\u_g10.b ),
    .B(g12),
    .Y(g58));
 sky130_fd_sc_hd__xor2_1 \u_g6.g.c  (.A(\u_g10.a ),
    .B(\u_g0.b ),
    .X(g6));
 sky130_fd_sc_hd__xor2_1 \u_g7.g.c  (.A(\u_g1.a ),
    .B(\u_g10.a ),
    .X(g7));
 sky130_fd_sc_hd__xor2_1 \u_g8.g.c  (.A(\u_g21.b ),
    .B(\u_g10.a ),
    .X(g8));
 sky130_fd_sc_hd__xnor2_1 \u_g9.genblk1.genblk1.genblk1.g.c  (.A(\u_g20.b ),
    .B(\u_g10.b ),
    .Y(g9));
 sky130_fd_sc_hd__nand2_1 \u_h0.genblk1.genblk1.genblk1.g.c  (.A(\u_h0.a ),
    .B(rqnh),
    .Y(h0));
 sky130_fd_sc_hd__nand2_1 \u_h1.genblk1.genblk1.genblk1.g.c  (.A(\u_h1.a ),
    .B(rqnh),
    .Y(h1));
 sky130_fd_sc_hd__nand2_1 \u_h10.genblk1.genblk1.genblk1.g.c  (.A(\u_h10.a ),
    .B(rqnh),
    .Y(h10));
 sky130_fd_sc_hd__nor2_1 \u_h11.g.c  (.A(rqh),
    .B(\u_h11.a ),
    .Y(h11));
 sky130_fd_sc_hd__nand2_1 \u_h12.genblk1.genblk1.genblk1.g.c  (.A(\u_h12.a ),
    .B(rqnh),
    .Y(h12));
 sky130_fd_sc_hd__nor2_1 \u_h13.g.c  (.A(rqh),
    .B(\u_h13.a ),
    .Y(h13));
 sky130_fd_sc_hd__nor2_1 \u_h14.g.c  (.A(rqh),
    .B(\u_h14.a ),
    .Y(h14));
 sky130_fd_sc_hd__nand2_1 \u_h15.genblk1.genblk1.genblk1.g.c  (.A(\u_h15.a ),
    .B(rqnh),
    .Y(h15));
 sky130_fd_sc_hd__nor2_1 \u_h16.g.c  (.A(rqh),
    .B(\u_h16.a ),
    .Y(h16));
 sky130_fd_sc_hd__nor2_1 \u_h17.g.c  (.A(rqh),
    .B(\u_h17.a ),
    .Y(h17));
 sky130_fd_sc_hd__nor2_1 \u_h18.g.c  (.A(rqh),
    .B(\u_h18.a ),
    .Y(h18));
 sky130_fd_sc_hd__nor2_1 \u_h19.g.c  (.A(rqh),
    .B(\u_h19.a ),
    .Y(h19));
 sky130_fd_sc_hd__nand2_1 \u_h2.genblk1.genblk1.genblk1.g.c  (.A(\u_h2.a ),
    .B(rqnh),
    .Y(h2));
 sky130_fd_sc_hd__nand2_1 \u_h20.genblk1.genblk1.genblk1.g.c  (.A(\u_h20.a ),
    .B(rqnh),
    .Y(h20));
 sky130_fd_sc_hd__nand2_1 \u_h21.genblk1.genblk1.genblk1.g.c  (.A(\u_h21.a ),
    .B(rqnh),
    .Y(h21));
 sky130_fd_sc_hd__nand2_1 \u_h22.genblk1.genblk1.genblk1.g.c  (.A(\u_h22.a ),
    .B(rqnh),
    .Y(h22));
 sky130_fd_sc_hd__nand2_1 \u_h23.genblk1.genblk1.genblk1.g.c  (.A(\u_h23.a ),
    .B(rqnh),
    .Y(h23));
 sky130_fd_sc_hd__nand2_1 \u_h3.genblk1.genblk1.genblk1.g.c  (.A(\u_h3.a ),
    .B(rqnh),
    .Y(h3));
 sky130_fd_sc_hd__nor2_1 \u_h4.g.c  (.A(rqh),
    .B(\u_h4.a ),
    .Y(h4));
 sky130_fd_sc_hd__nor2_1 \u_h5.g.c  (.A(rqh),
    .B(\u_h5.a ),
    .Y(h5));
 sky130_fd_sc_hd__nor2_1 \u_h6.g.c  (.A(rqh),
    .B(\u_h6.a ),
    .Y(h6));
 sky130_fd_sc_hd__nand2_1 \u_h7.genblk1.genblk1.genblk1.g.c  (.A(\u_h7.a ),
    .B(rqnh),
    .Y(h7));
 sky130_fd_sc_hd__nand2_1 \u_h8.genblk1.genblk1.genblk1.g.c  (.A(\u_h8.a ),
    .B(rqnh),
    .Y(h8));
 sky130_fd_sc_hd__nor2_1 \u_h9.g.c  (.A(rqh),
    .B(\u_h9.a ),
    .Y(h9));
 sky130_fd_sc_hd__sdlclkp_4 \u_icg.icg  (.GATE(data_in_valid),
    .GCLK(gclk),
    .SCE(rst),
    .CLK(clk));
 sky130_fd_sc_hd__or2b_2 u_rqh (.A(rst),
    .B_N(data_in_valid),
    .X(rqh));
 sky130_fd_sc_hd__nor2b_4 u_rqn (.A(rst),
    .B_N(data_in_valid),
    .Y(rqn));
 sky130_fd_sc_hd__and2b_4 u_rqnh (.A_N(rst),
    .B(data_in_valid),
    .X(rqnh));
 sky130_fd_sc_hd__nand2_2 \u_x0.genblk1.genblk1.genblk1.genblk1.g.c  (.A(\u_x0.a ),
    .B(rqn),
    .Y(\u_g1.a ));
 sky130_fd_sc_hd__nand2_1 \u_x1.genblk1.genblk1.genblk1.g.c  (.A(\u_x1.a ),
    .B(rqn),
    .Y(\u_g0.a ));
 sky130_fd_sc_hd__nand2_1 \u_x2.genblk1.genblk1.genblk1.g.c  (.A(\u_x2.a ),
    .B(rqn),
    .Y(\u_g20.b ));
 sky130_fd_sc_hd__nand2_1 \u_x3.genblk1.genblk1.genblk1.g.c  (.A(\u_x3.a ),
    .B(rqn),
    .Y(\u_g21.b ));
 sky130_fd_sc_hd__nand2_1 \u_x4.genblk1.genblk1.genblk1.g.c  (.A(\u_x4.a ),
    .B(rqn),
    .Y(\u_g10.a ));
 sky130_fd_sc_hd__nand2_2 \u_x5.genblk1.genblk1.genblk1.genblk1.g.c  (.A(\u_x5.a ),
    .B(rqn),
    .Y(\u_g10.b ));
 sky130_fd_sc_hd__nand2_1 \u_x6.genblk1.genblk1.genblk1.g.c  (.A(\u_x6.a ),
    .B(rqn),
    .Y(\u_g1.b ));
 sky130_fd_sc_hd__nand2_1 \u_x7.genblk1.genblk1.genblk1.g.c  (.A(\u_x7.a ),
    .B(rqn),
    .Y(\u_g0.b ));
 sky130_fd_sc_hd__xor2_1 \u_xr0.g.c  (.A(\u_xr0.a ),
    .B(data_in[0]),
    .X(\u_x0.a ));
 sky130_fd_sc_hd__xnor2_1 \u_xr1.genblk1.genblk1.genblk1.g.c  (.A(\u_xr1.a ),
    .B(data_in[1]),
    .Y(\u_x1.a ));
 sky130_fd_sc_hd__xnor2_1 \u_xr2.genblk1.genblk1.genblk1.g.c  (.A(\u_xr2.a ),
    .B(data_in[2]),
    .Y(\u_x2.a ));
 sky130_fd_sc_hd__xor2_1 \u_xr3.g.c  (.A(\u_xr3.a ),
    .B(data_in[3]),
    .X(\u_x3.a ));
 sky130_fd_sc_hd__xor2_1 \u_xr4.g.c  (.A(\u_xr4.a ),
    .B(data_in[4]),
    .X(\u_x4.a ));
 sky130_fd_sc_hd__xnor2_1 \u_xr5.genblk1.genblk1.genblk1.g.c  (.A(\u_xr5.a ),
    .B(data_in[5]),
    .Y(\u_x5.a ));
 sky130_fd_sc_hd__xor2_1 \u_xr6.g.c  (.A(\u_xr6.a ),
    .B(data_in[6]),
    .X(\u_x6.a ));
 sky130_fd_sc_hd__xor2_1 \u_xr7.g.c  (.A(\u_xr7.a ),
    .B(data_in[7]),
    .X(\u_x7.a ));
 assign crc_out[8] = \u_h0.a ;
 assign crc_out[9] = \u_h1.a ;
 assign crc_out[18] = \u_h10.a ;
 assign crc_out[19] = \u_h11.a ;
 assign crc_out[20] = \u_h12.a ;
 assign crc_out[21] = \u_h13.a ;
 assign crc_out[22] = \u_h14.a ;
 assign crc_out[23] = \u_h15.a ;
 assign crc_out[24] = \u_h16.a ;
 assign crc_out[25] = \u_h17.a ;
 assign crc_out[26] = \u_h18.a ;
 assign crc_out[27] = \u_h19.a ;
 assign crc_out[10] = \u_h2.a ;
 assign crc_out[28] = \u_h20.a ;
 assign crc_out[29] = \u_h21.a ;
 assign crc_out[30] = \u_h22.a ;
 assign crc_out[31] = \u_h23.a ;
 assign crc_out[11] = \u_h3.a ;
 assign crc_out[12] = \u_h4.a ;
 assign crc_out[13] = \u_h5.a ;
 assign crc_out[14] = \u_h6.a ;
 assign crc_out[15] = \u_h7.a ;
 assign crc_out[16] = \u_h8.a ;
 assign crc_out[17] = \u_h9.a ;
 assign crc_out[0] = \u_xr0.a ;
 assign crc_out[1] = \u_xr1.a ;
 assign crc_out[2] = \u_xr2.a ;
 assign crc_out[3] = \u_xr3.a ;
 assign crc_out[4] = \u_xr4.a ;
 assign crc_out[5] = \u_xr5.a ;
 assign crc_out[6] = \u_xr6.a ;
 assign crc_out[7] = \u_xr7.a ;
endmodule
