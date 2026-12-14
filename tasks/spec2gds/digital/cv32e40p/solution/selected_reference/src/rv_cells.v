                                                                       
                                                                           
                                                                            
                                                                         
module rv_a22oi (input wire A1, input wire A2, input wire B1, input wire B2, output wire Y);
  assign Y = ~((A1 & A2) | (B1 & B2));
endmodule

module rv_nand2 (input wire A, input wire B, output wire Y);
  assign Y = ~(A & B);
endmodule

module rv_nand4 (input wire A, input wire B, input wire C, input wire D, output wire Y);
  assign Y = ~(A & B & C & D);
endmodule

module rv_nor2 (input wire A, input wire B, output wire Y);
  assign Y = ~(A | B);
endmodule
