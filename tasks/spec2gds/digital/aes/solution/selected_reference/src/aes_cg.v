                                                                          
module aes_cg (input wire clk, input wire en, output wire gclk);
    sky130_fd_sc_hd__dlclkp_1 u_icg (.CLK(clk), .GATE(en), .GCLK(gclk));
endmodule
