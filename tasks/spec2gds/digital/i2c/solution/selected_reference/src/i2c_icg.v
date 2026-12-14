                                                                     
                                                             
module i2c_icg (
    input  wire clk,
    input  wire en,
    output wire gclk
);

`ifdef SYNTHESIS
sky130_fd_sc_hd__dlclkp_4 u_cg (.CLK(clk), .GATE(en), .GCLK(gclk));
`else
reg en_l;
always @(clk or en)
    if (!clk)
        en_l <= en;
assign gclk = clk & en_l;
`endif

endmodule
