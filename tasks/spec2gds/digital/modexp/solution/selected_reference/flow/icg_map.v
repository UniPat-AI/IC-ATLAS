                                                                  
module montprod_icg(input wire clk, input wire en, output wire gclk);
  sky130_fd_sc_hd__dlclkp_4 u (.CLK(clk), .GATE(en), .GCLK(gclk));
endmodule

