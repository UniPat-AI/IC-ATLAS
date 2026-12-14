                                                              
  
                                                                        
                                                                               
                                                                              
                                                                             
                                    

`default_nettype none

module axm_inv    (input wire a, output wire y);                       assign y = ~a;                          endmodule
module axm_nand2  (input wire a, b, output wire y);                    assign y = ~(a & b);                    endmodule
module axm_nand3  (input wire a, b, c, output wire y);                 assign y = ~(a & b & c);                endmodule
module axm_nand4  (input wire a, b, c, d, output wire y);              assign y = ~(a & b & c & d);            endmodule
module axm_nor2   (input wire a, b, output wire y);                    assign y = ~(a | b);                    endmodule
module axm_nor3   (input wire a, b, c, output wire y);                 assign y = ~(a | b | c);                endmodule
module axm_nor4   (input wire a, b, c, d, output wire y);              assign y = ~(a | b | c | d);            endmodule
module axm_o21ai  (input wire a1, a2, b1, output wire y);              assign y = ~((a1 | a2) & b1);           endmodule
module axm_a22oi  (input wire a1, a2, b1, b2, output wire y);          assign y = ~((a1 & a2) | (b1 & b2));    endmodule
module axm_a211oi (input wire a1, a2, b1, c1, output wire y);          assign y = ~((a1 & a2) | b1 | c1);      endmodule

`default_nettype wire
