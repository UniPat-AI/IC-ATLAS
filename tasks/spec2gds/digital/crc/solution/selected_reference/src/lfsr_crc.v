                                                                    
                                                            
  
                                                                                                                                                                                                
                                                                          
                                                                         
                                                                          
                                                                
                                                                        
                                                                        
                                                                          
                                                                      
                                                                       
                                                                             
                                                                     
                                                                         
                                                                            
                                                                  
module lfsr_crc (
    input  wire        clk,
    input  wire        rst,
    input  wire [7:0]  data_in,
    input  wire        data_in_valid,
    output wire [31:0] crc_out
);
    reg  [31:0] crc_q;
    wire [31:0] nxt;
    wire gclk;
    wire rqh, rqn, rqnh;
`ifdef SYNTHESIS
    (* keep *) sky130_fd_sc_hd__or2b_2 u_rqh (.A(rst), .B_N(data_in_valid), .X(rqh));
    (* keep *) sky130_fd_sc_hd__nor2b_4 u_rqn (.A(rst), .B_N(data_in_valid), .Y(rqn));
    (* keep *) sky130_fd_sc_hd__and2b_4 u_rqnh (.A_N(rst), .B(data_in_valid), .X(rqnh));
`else
    assign rqh = rst | ~data_in_valid;
    assign rqn = ~rst & data_in_valid;
    assign rqnh = ~rst & data_in_valid;
`endif
    lfsr_crc_icg u_icg (.clk(clk), .en(data_in_valid), .force_en(rst), .gclk(gclk));

    wire xr0, x0, xr1, x1, xr2, x2, xr3, x3, xr4, x4, xr5, x5;
    wire xr6, x6, xr7, x7, h0, h1, h2, h3, h4, h5, h6, h7;
    wire h8, h9, h10, h11, h12, h13, h14, h15, h16, h17, h18, h19;
    wire h20, h21, h22, h23, g0, g1, g2, g3, g4, g5, g6, g7;
    wire g8, g9, g10, g11, g12, g13, g14, g15, g16, g17, g18, g19;
    wire g20, g21, g22, g23, g24, g25, g26, g27, g28, g29, g30, g31;
    wire g32, g33, g34, g35, g36, g37, g38, g39, g40, g41, g42, g43;
    wire g44, g45, g46, g47, g48, g49, g50, g51, g52, g53, g54, g55;
    wire g56, g57, g58;
    lfsr_crc_x2 #(.INV(0), .X(1)) u_xr0 (.a(crc_q[0]), .b(data_in[0]), .y(xr0));
    lfsr_crc_r2 #(.NAND(1), .X(2)) u_x0 (.a(xr0), .r(rqn), .y(x0));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_xr1 (.a(crc_q[1]), .b(data_in[1]), .y(xr1));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_x1 (.a(xr1), .r(rqn), .y(x1));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_xr2 (.a(crc_q[2]), .b(data_in[2]), .y(xr2));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_x2 (.a(xr2), .r(rqn), .y(x2));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_xr3 (.a(crc_q[3]), .b(data_in[3]), .y(xr3));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_x3 (.a(xr3), .r(rqn), .y(x3));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_xr4 (.a(crc_q[4]), .b(data_in[4]), .y(xr4));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_x4 (.a(xr4), .r(rqn), .y(x4));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_xr5 (.a(crc_q[5]), .b(data_in[5]), .y(xr5));
    lfsr_crc_r2 #(.NAND(1), .X(2)) u_x5 (.a(xr5), .r(rqn), .y(x5));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_xr6 (.a(crc_q[6]), .b(data_in[6]), .y(xr6));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_x6 (.a(xr6), .r(rqn), .y(x6));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_xr7 (.a(crc_q[7]), .b(data_in[7]), .y(xr7));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_x7 (.a(xr7), .r(rqn), .y(x7));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h0 (.a(crc_q[8]), .r(rqnh), .y(h0));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h1 (.a(crc_q[9]), .r(rqnh), .y(h1));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h2 (.a(crc_q[10]), .r(rqnh), .y(h2));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h3 (.a(crc_q[11]), .r(rqnh), .y(h3));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h4 (.a(crc_q[12]), .r(rqh), .y(h4));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h5 (.a(crc_q[13]), .r(rqh), .y(h5));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h6 (.a(crc_q[14]), .r(rqh), .y(h6));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h7 (.a(crc_q[15]), .r(rqnh), .y(h7));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h8 (.a(crc_q[16]), .r(rqnh), .y(h8));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h9 (.a(crc_q[17]), .r(rqh), .y(h9));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h10 (.a(crc_q[18]), .r(rqnh), .y(h10));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h11 (.a(crc_q[19]), .r(rqh), .y(h11));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h12 (.a(crc_q[20]), .r(rqnh), .y(h12));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h13 (.a(crc_q[21]), .r(rqh), .y(h13));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h14 (.a(crc_q[22]), .r(rqh), .y(h14));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h15 (.a(crc_q[23]), .r(rqnh), .y(h15));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h16 (.a(crc_q[24]), .r(rqh), .y(h16));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h17 (.a(crc_q[25]), .r(rqh), .y(h17));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h18 (.a(crc_q[26]), .r(rqh), .y(h18));
    lfsr_crc_r2 #(.NAND(0), .X(1)) u_h19 (.a(crc_q[27]), .r(rqh), .y(h19));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h20 (.a(crc_q[28]), .r(rqnh), .y(h20));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h21 (.a(crc_q[29]), .r(rqnh), .y(h21));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h22 (.a(crc_q[30]), .r(rqnh), .y(h22));
    lfsr_crc_r2 #(.NAND(1), .X(1)) u_h23 (.a(crc_q[31]), .r(rqnh), .y(h23));
    lfsr_crc_x2 #(.INV(0), .X(2)) u_g0 (.a(x1), .b(x7), .y(g0));
    lfsr_crc_x2 #(.INV(0), .X(2)) u_g1 (.a(x0), .b(x6), .y(g1));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g2 (.a(x0), .b(x1), .y(g2));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g3 (.a(x3), .b(x6), .y(g3));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g4 (.a(x1), .b(x2), .y(g4));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g5 (.a(x2), .b(x3), .y(g5));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g6 (.a(x4), .b(x7), .y(g6));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g7 (.a(x0), .b(x4), .y(g7));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g8 (.a(x3), .b(x4), .y(g8));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g9 (.a(x2), .b(x5), .y(g9));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g10 (.a(x4), .b(x5), .y(g10));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g11 (.a(x6), .b(g0), .y(g11));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g12 (.a(g1), .b(g0), .y(g12));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g13 (.a(g3), .b(g6), .y(g13));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g14 (.a(g8), .b(g0), .y(g14));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g15 (.a(g5), .b(g7), .y(g15));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g16 (.a(g2), .b(x5), .y(g16));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g17 (.a(g9), .b(g3), .y(g17));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g18 (.a(g10), .b(g1), .y(g18));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g19 (.a(g9), .b(g6), .y(g19));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g20 (.a(h0), .b(x2), .y(g20));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g21 (.a(h1), .b(x3), .y(g21));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g22 (.a(x0), .b(g21), .y(g22));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g23 (.a(h2), .b(x4), .y(g23));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g24 (.a(g2), .b(g23), .y(g24));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g25 (.a(h3), .b(x5), .y(g25));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g26 (.a(g4), .b(g25), .y(g26));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g27 (.a(h4), .b(g1), .y(g27));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g28 (.a(g5), .b(g27), .y(g28));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g29 (.a(h5), .b(g14), .y(g29));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g30 (.a(h6), .b(g10), .y(g30));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g31 (.a(h7), .b(x5), .y(g31));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g32 (.a(g1), .b(g31), .y(g32));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g33 (.a(h8), .b(g11), .y(g33));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g34 (.a(h9), .b(x7), .y(g34));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g35 (.a(h10), .b(x2), .y(g35));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g36 (.a(h11), .b(x3), .y(g36));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g37 (.a(h12), .b(g7), .y(g37));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g38 (.a(h13), .b(g16), .y(g38));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g39 (.a(h14), .b(x6), .y(g39));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g40 (.a(g4), .b(g39), .y(g40));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g41 (.a(h15), .b(x7), .y(g41));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g42 (.a(g5), .b(g41), .y(g42));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g43 (.a(h16), .b(g15), .y(g43));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g44 (.a(h17), .b(g8), .y(g44));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g45 (.a(g16), .b(g44), .y(g45));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g46 (.a(h18), .b(g4), .y(g46));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g47 (.a(g18), .b(g46), .y(g47));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g48 (.a(h19), .b(g0), .y(g48));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g49 (.a(g17), .b(g48), .y(g49));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g50 (.a(h20), .b(g13), .y(g50));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g51 (.a(h21), .b(g19), .y(g51));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g52 (.a(h22), .b(g17), .y(g52));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g53 (.a(h23), .b(g13), .y(g53));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g54 (.a(x0), .b(g19), .y(g54));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g55 (.a(g2), .b(g17), .y(g55));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g56 (.a(g11), .b(g15), .y(g56));
    lfsr_crc_x2 #(.INV(0), .X(1)) u_g57 (.a(x5), .b(g14), .y(g57));
    lfsr_crc_x2 #(.INV(1), .X(1)) u_g58 (.a(x5), .b(g12), .y(g58));
    assign nxt[0] = g20;
    assign nxt[1] = g22;
    assign nxt[2] = g24;
    assign nxt[3] = g26;
    assign nxt[4] = g28;
    assign nxt[5] = g29;
    assign nxt[6] = g30;
    assign nxt[7] = g32;
    assign nxt[8] = g33;
    assign nxt[9] = g34;
    assign nxt[10] = g35;
    assign nxt[11] = g36;
    assign nxt[12] = g37;
    assign nxt[13] = g38;
    assign nxt[14] = g40;
    assign nxt[15] = g42;
    assign nxt[16] = g43;
    assign nxt[17] = g45;
    assign nxt[18] = g47;
    assign nxt[19] = g49;
    assign nxt[20] = g50;
    assign nxt[21] = g51;
    assign nxt[22] = g52;
    assign nxt[23] = g53;
    assign nxt[24] = g54;
    assign nxt[25] = g55;
    assign nxt[26] = g56;
    assign nxt[27] = g57;
    assign nxt[28] = g18;
    assign nxt[29] = g58;
    assign nxt[30] = g12;
    assign nxt[31] = g0;

    always @(posedge gclk)
        crc_q <= nxt;

    assign crc_out = crc_q;
endmodule

                                                            
module lfsr_crc_x2 #(parameter INV = 0, parameter X = 1) (
    input  wire a,
    input  wire b,
    output wire y
);
`ifdef SYNTHESIS
    generate
        if (INV == 0 && X == 1) begin : g
            (* keep *) sky130_fd_sc_hd__xor2_1 c (.A(a), .B(b), .X(y));
        end
        else if (INV == 0 && X == 2) begin : g
            (* keep *) sky130_fd_sc_hd__xor2_2 c (.A(a), .B(b), .X(y));
        end
        else if (INV == 0 && X == 4) begin : g
            (* keep *) sky130_fd_sc_hd__xor2_4 c (.A(a), .B(b), .X(y));
        end
        else if (INV == 1 && X == 1) begin : g
            (* keep *) sky130_fd_sc_hd__xnor2_1 c (.A(a), .B(b), .Y(y));
        end
        else if (INV == 1 && X == 2) begin : g
            (* keep *) sky130_fd_sc_hd__xnor2_2 c (.A(a), .B(b), .Y(y));
        end
        else if (INV == 1 && X == 4) begin : g
            (* keep *) sky130_fd_sc_hd__xnor2_4 c (.A(a), .B(b), .Y(y));
        end
    endgenerate
`else
    assign y = INV ? ~(a ^ b) : (a ^ b);
`endif
endmodule

                                                                  
                                                                                    
module lfsr_crc_r2 #(parameter NAND = 0, parameter X = 1) (
    input  wire a,
    input  wire r,
    output wire y
);
`ifdef SYNTHESIS
    generate
        if (NAND == 0 && X == 1) begin : g
            (* keep *) sky130_fd_sc_hd__nor2_1 c (.B(a), .A(r), .Y(y));
        end
        else if (NAND == 0 && X == 2) begin : g
            (* keep *) sky130_fd_sc_hd__nor2_2 c (.B(a), .A(r), .Y(y));
        end
        else if (NAND == 0 && X == 4) begin : g
            (* keep *) sky130_fd_sc_hd__nor2_4 c (.B(a), .A(r), .Y(y));
        end
        else if (NAND == 1 && X == 1) begin : g
            (* keep *) sky130_fd_sc_hd__nand2_1 c (.A(a), .B(r), .Y(y));
        end
        else if (NAND == 1 && X == 2) begin : g
            (* keep *) sky130_fd_sc_hd__nand2_2 c (.A(a), .B(r), .Y(y));
        end
        else if (NAND == 1 && X == 4) begin : g
            (* keep *) sky130_fd_sc_hd__nand2_4 c (.A(a), .B(r), .Y(y));
        end
    endgenerate
`else
    assign y = NAND ? ~(a & r) : ~(a | r);
`endif
endmodule

                                                           
                                                                             
module lfsr_crc_icg (
    input  wire clk,
    input  wire en,
    input  wire force_en,
    output wire gclk
);
`ifdef SYNTHESIS
    sky130_fd_sc_hd__sdlclkp_4 icg (.CLK(clk), .GATE(en), .SCE(force_en), .GCLK(gclk));
`else
    reg en_l;
    always @(clk or en or force_en)
        if (!clk) en_l = en | force_en;
    assign gclk = clk & en_l;
`endif
endmodule
