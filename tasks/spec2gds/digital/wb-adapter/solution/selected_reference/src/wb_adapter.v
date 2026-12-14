                                                                               
                                                        
module wb_adapter #
(
    parameter ADDR_WIDTH = 32,
    parameter WBM_DATA_WIDTH = 32,
    parameter WBM_SELECT_WIDTH = (WBM_DATA_WIDTH/8),
    parameter WBS_DATA_WIDTH = 32,
    parameter WBS_SELECT_WIDTH = (WBS_DATA_WIDTH/8)
)
(
    input  wire                        clk,
    input  wire                        rst,

    input  wire [ADDR_WIDTH-1:0]       wbm_adr_i,
    input  wire [WBM_DATA_WIDTH-1:0]   wbm_dat_i,
    output wire [WBM_DATA_WIDTH-1:0]   wbm_dat_o,
    input  wire                        wbm_we_i,
    input  wire [WBM_SELECT_WIDTH-1:0] wbm_sel_i,
    input  wire                        wbm_stb_i,
    output wire                        wbm_ack_o,
    output wire                        wbm_err_o,
    output wire                        wbm_rty_o,
    input  wire                        wbm_cyc_i,

    output wire [ADDR_WIDTH-1:0]       wbs_adr_o,
    input  wire [WBS_DATA_WIDTH-1:0]   wbs_dat_i,
    output wire [WBS_DATA_WIDTH-1:0]   wbs_dat_o,
    output wire                        wbs_we_o,
    output wire [WBS_SELECT_WIDTH-1:0] wbs_sel_o,
    output wire                        wbs_stb_o,
    input  wire                        wbs_ack_i,
    input  wire                        wbs_err_i,
    input  wire                        wbs_rty_i,
    output wire                        wbs_cyc_o
);

                                                                              
                                                                                
                         
                                                                              
                                                                             
                                                                              
                            
localparam NPG = 6;                                               
localparam NDG = 3;                                         
localparam PW  = ADDR_WIDTH + WBS_DATA_WIDTH + WBS_SELECT_WIDTH;

wire                stb_q;            
wire                stbr_n;            
wire                idle_q;            
wire                we_q;
reg  [PW-1:0]       pay_q;
wire                cyc_q;
reg  [WBM_DATA_WIDTH-1:0] dat_i_reg;
wire                ack_q, err_q, rty_q;

                    
wire rst_n, cyc_n_in, req_n, x1, x2, ack_n_in, err_n_in, rty_n_in, req_ok;
wb_adapter_inv   u_rst_n  (.a(rst), .y(rst_n));
wb_adapter_inv   u_cyc_n  (.a(wbm_cyc_i), .y(cyc_n_in));
wb_adapter_nand2 u_req_n  (.a(wbm_cyc_i), .b(wbm_stb_i), .y(req_n));
wb_adapter_nor2  u_req_ok (.a(rst), .b(req_n), .y(req_ok));                            
wb_adapter_nor2  u_x1     (.a(rst), .b(wbs_ack_i), .y(x1));                             
wb_adapter_nor2  u_x2     (.a(wbs_err_i), .b(wbs_rty_i), .y(x2));                   
wb_adapter_nand2 u_ack_n  (.a(rst_n), .b(wbs_ack_i), .y(ack_n_in));
wb_adapter_nand2 u_err_n  (.a(rst_n), .b(wbs_err_i), .y(err_n_in));
wb_adapter_nand2 u_rty_n  (.a(rst_n), .b(wbs_rty_i), .y(rty_n_in));

                                                                                
wire stb_n0, stb_n1, stb_d;
wb_adapter_nand3 u_stb_n0 (.a(stb_q), .b(x1), .c(x2), .y(stb_n0));
wb_adapter_nand2_2 u_stb_n1 (.a(idle_q), .b(req_ok), .y(stb_n1));
wb_adapter_nand2 u_stb_d  (.a(stb_n0), .b(stb_n1), .y(stb_d));
wb_adapter_dff2  u_stb    (.clk(clk), .d(stb_d),  .q(stb_q));
wb_adapter_inv   u_stbr   (.a(stb_q), .y(stbr_n));

                                                                            
wire idle_b, idle_d;
wb_adapter_a21o  u_idle_b (.a1(idle_q), .a2(req_ok), .b1(stb_q), .x(idle_b));
wb_adapter_nand2 u_idle_d (.a(rst_n),  .b(idle_b), .y(idle_d));
wb_adapter_dff2  u_idle   (.clk(clk), .d(idle_d), .q(idle_q));

                                                        
wire ack_d, err_d, rty_d, cyc_d;
wb_adapter_nor2 u_ack_d  (.a(stbr_n), .b(ack_n_in),  .y(ack_d));
wb_adapter_nor2 u_err_d  (.a(stbr_n), .b(err_n_in),  .y(err_d));
wb_adapter_nor2 u_rty_d  (.a(stbr_n), .b(rty_n_in),  .y(rty_d));
wb_adapter_dff  u_ack  (.clk(clk), .d(ack_d),  .q(ack_q));
wb_adapter_dff  u_err  (.clk(clk), .d(err_d),  .q(err_q));
wb_adapter_dff  u_rty  (.clk(clk), .d(rty_d),  .q(rty_q));

                                                                 
wb_adapter_a21oi u_cyc_d (.a1(stbr_n), .a2(cyc_n_in), .b1(rst), .y(cyc_d));
wb_adapter_dff   u_cyc   (.clk(clk), .d(cyc_d), .q(cyc_q));

                                                                         
wire launch;
wire [NPG-1:0] pay_ck;
wb_adapter_inv_4 u_launch (.a(stb_n1), .y(launch));
wire [PW-1:0] pay_i = {wbm_sel_i, wbm_dat_i, wbm_adr_i};
wire [PW-1:0] pay_d;
genvar g;
generate
for (g = 0; g < NPG; g = g + 1) begin : g_payck
    wb_adapter_icg u_icg (.clk(clk), .en(launch), .gclk(pay_ck[g]));
end
for (g = 0; g < PW; g = g + 1) begin : g_pay
    wb_adapter_buf u_dly (.a(pay_i[g]), .y(pay_d[g]));
    always @(posedge pay_ck[g * NPG / PW]) pay_q[g] <= pay_d[g];
end
endgenerate

                                                                                
wire we_a, we_b, we_d;
wb_adapter_nand4 u_we_a (.a(we_q), .b(stb_q), .c(x1), .d(x2), .y(we_a));
wb_adapter_nand2 u_we_b (.a(idle_q), .b(wbm_we_i), .y(we_b));
wb_adapter_nand2 u_we_d (.a(we_a), .b(we_b), .y(we_d));
wb_adapter_dff   u_we   (.clk(clk), .d(we_d), .q(we_q));

                                                                             
wire [NDG-1:0] dat_ck;
wire ack_gn, ack_g;
wire stbc_q;
wb_adapter_dff   u_stbc   (.clk(clk), .d(stb_d), .q(stbc_q));
wb_adapter_nand3 u_ack_gn (.a(stbc_q), .b(wbs_ack_i), .c(rst_n), .y(ack_gn));
wb_adapter_inv   u_ack_g  (.a(ack_gn), .y(ack_g));
wire [WBM_DATA_WIDTH-1:0] dat_d;
generate
for (g = 0; g < NDG; g = g + 1) begin : g_datck
    wb_adapter_icg u_icg (.clk(clk), .en(ack_g), .gclk(dat_ck[g]));
end
for (g = 0; g < WBM_DATA_WIDTH; g = g + 1) begin : g_dat
    wb_adapter_buf u_dly (.a(wbs_dat_i[g]), .y(dat_d[g]));
    always @(posedge dat_ck[g * NDG / WBM_DATA_WIDTH]) dat_i_reg[g] <= dat_d[g];
end
endgenerate

assign wbs_adr_o = pay_q[ADDR_WIDTH-1:0];
assign wbs_dat_o = pay_q[ADDR_WIDTH +: WBS_DATA_WIDTH];
assign wbs_sel_o = pay_q[ADDR_WIDTH+WBS_DATA_WIDTH +: WBS_SELECT_WIDTH];
assign wbs_we_o  = we_q;
assign wbs_stb_o = stbc_q;
assign wbs_cyc_o = cyc_q;
assign wbm_dat_o = dat_i_reg;
assign wbm_ack_o = ack_q;
assign wbm_err_o = err_q;
assign wbm_rty_o = rty_q;

endmodule

                                                                  

                                                         
module wb_adapter_icg (input wire clk, input wire en, output wire gclk);
reg en_l;
always @* if (!clk) en_l = en;
assign gclk = clk & en_l;
endmodule

module wb_adapter_buf (input wire a, output wire y);
assign y = a;
endmodule

module wb_adapter_dff (input wire clk, input wire d, output reg q);
always @(posedge clk) q <= d;
endmodule

module wb_adapter_dff2 (input wire clk, input wire d, output reg q);
always @(posedge clk) q <= d;
endmodule

module wb_adapter_dff4 (input wire clk, input wire d, output reg q);
always @(posedge clk) q <= d;
endmodule

module wb_adapter_inv (input wire a, output wire y);
assign y = ~a;
endmodule

module wb_adapter_inv_4 (input wire a, output wire y);
assign y = ~a;
endmodule

module wb_adapter_nand2_2 (input wire a, input wire b, output wire y);
assign y = ~(a & b);
endmodule

module wb_adapter_nand2 (input wire a, input wire b, output wire y);
assign y = ~(a & b);
endmodule

module wb_adapter_nand3 (input wire a, input wire b, input wire c, output wire y);
assign y = ~(a & b & c);
endmodule

module wb_adapter_nand4 (input wire a, input wire b, input wire c, input wire d, output wire y);
assign y = ~(a & b & c & d);
endmodule

module wb_adapter_nor2 (input wire a, input wire b, output wire y);
assign y = ~(a | b);
endmodule

module wb_adapter_a21o (input wire a1, input wire a2, input wire b1, output wire x);
assign x = (a1 & a2) | b1;
endmodule

module wb_adapter_a21oi (input wire a1, input wire a2, input wire b1, output wire y);
assign y = ~((a1 & a2) | b1);
endmodule

module wb_adapter_o31ai (input wire a1, input wire a2, input wire a3, input wire b1, output wire y);
assign y = ~((a1 | a2 | a3) & b1);
endmodule


module wb_adapter_inv_1 (input wire a, output wire y);
assign y = ~a;
endmodule
