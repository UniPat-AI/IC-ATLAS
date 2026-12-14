                                                            
                                                
                                                              
                                                                
module rv_cg (
    input  wire CLK,
    input  wire GATE,
    output wire GCLK
);
  reg en;
  always @(CLK or GATE)
    if (!CLK) en = GATE;
  assign GCLK = CLK & en;
endmodule
