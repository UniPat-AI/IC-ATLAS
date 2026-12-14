                                                                           
                                                                         
                                                                       

module axm_inv    (input a, output y);                     sky130_fd_sc_hd__inv_1     u (.A(a), .Y(y));                                                 endmodule
module axm_nand2  (input a, b, output y);                  sky130_fd_sc_hd__nand2_1   u (.A(a), .B(b), .Y(y));                                          endmodule
module axm_nand3  (input a, b, c, output y);               sky130_fd_sc_hd__nand3_1   u (.A(a), .B(b), .C(c), .Y(y));                                   endmodule
module axm_nand4  (input a, b, c, d, output y);            sky130_fd_sc_hd__nand4_1   u (.A(a), .B(b), .C(c), .D(d), .Y(y));                            endmodule
module axm_nor2   (input a, b, output y);                  sky130_fd_sc_hd__nor2_1    u (.A(a), .B(b), .Y(y));                                          endmodule
module axm_o21ai  (input a1, a2, b1, output y);            sky130_fd_sc_hd__o21ai_1   u (.A1(a1), .A2(a2), .B1(b1), .Y(y));                             endmodule
module axm_a22oi  (input a1, a2, b1, b2, output y);        sky130_fd_sc_hd__a22oi_1   u (.A1(a1), .A2(a2), .B1(b1), .B2(b2), .Y(y));                    endmodule
module axm_nor3   (input a, b, c, output y);           sky130_fd_sc_hd__nor3_1   u (.A(a), .B(b), .C(c), .Y(y)); endmodule
module axm_a211oi (input a1, a2, b1, c1, output y);    sky130_fd_sc_hd__a211oi_1 u (.A1(a1), .A2(a2), .B1(b1), .C1(c1), .Y(y)); endmodule
module axm_nor4   (input a, b, c, d, output y);        sky130_fd_sc_hd__nor4_1   u (.A(a), .B(b), .C(c), .D(d), .Y(y)); endmodule
