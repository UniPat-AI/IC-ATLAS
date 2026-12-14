                                                                               
                                                                               
                        
                                                                               
                                                                         
                                                                    
                                                                                 
                                                                                
                                                                                
                                                                          
module cv32e40p_clock_gate (
    input  wire clk_i,
    input  wire en_i,
    input  wire scan_cg_en_i,
    output wire clk_o
);
  assign clk_o = clk_i;
endmodule
