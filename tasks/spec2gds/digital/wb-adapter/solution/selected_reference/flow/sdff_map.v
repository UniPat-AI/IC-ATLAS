                                                                              
module \$_DFFE_PP_ (input D, input C, input E, output Q);
  sky130_fd_sc_hd__sdfxtp_1 _TECHMAP_REPLACE_ (.CLK(C), .D(Q), .SCD(D), .SCE(E), .Q(Q));
endmodule
module \$_DFFE_PN_ (input D, input C, input E, output Q);
  sky130_fd_sc_hd__sdfxtp_1 _TECHMAP_REPLACE_ (.CLK(C), .D(D), .SCD(Q), .SCE(E), .Q(Q));
endmodule
                                                                       
module wb_adapter_dff (input clk, input d, output q);
  sky130_fd_sc_hd__dfxtp_1 _TECHMAP_REPLACE_ (.CLK(clk), .D(d), .Q(q));
endmodule
module wb_adapter_dff4 (input clk, input d, output q);
  sky130_fd_sc_hd__dfxtp_4 _TECHMAP_REPLACE_ (.CLK(clk), .D(d), .Q(q));
endmodule
module wb_adapter_inv (input a, output y);
  sky130_fd_sc_hd__inv_2 _TECHMAP_REPLACE_ (.A(a), .Y(y));
endmodule
module wb_adapter_nand2 (input a, input b, output y);
  sky130_fd_sc_hd__nand2_1 _TECHMAP_REPLACE_ (.A(a), .B(b), .Y(y));
endmodule
module wb_adapter_nand3 (input a, input b, input c, output y);
  sky130_fd_sc_hd__nand3_1 _TECHMAP_REPLACE_ (.A(a), .B(b), .C(c), .Y(y));
endmodule
module wb_adapter_nand4 (input a, input b, input c, input d, output y);
  sky130_fd_sc_hd__nand4_1 _TECHMAP_REPLACE_ (.A(a), .B(b), .C(c), .D(d), .Y(y));
endmodule
module wb_adapter_nor2 (input a, input b, output y);
  sky130_fd_sc_hd__nor2_1 _TECHMAP_REPLACE_ (.A(a), .B(b), .Y(y));
endmodule
module wb_adapter_a21oi (input a1, input a2, input b1, output y);
  sky130_fd_sc_hd__a21oi_1 _TECHMAP_REPLACE_ (.A1(a1), .A2(a2), .B1(b1), .Y(y));
endmodule
module wb_adapter_o31ai (input a1, input a2, input a3, input b1, output y);
  sky130_fd_sc_hd__o31ai_1 _TECHMAP_REPLACE_ (.A1(a1), .A2(a2), .A3(a3), .B1(b1), .Y(y));
endmodule
module wb_adapter_inv_4 (input a, output y);
  sky130_fd_sc_hd__inv_4 _TECHMAP_REPLACE_ (.A(a), .Y(y));
endmodule
module wb_adapter_nand2_2 (input a, input b, output y);
  sky130_fd_sc_hd__nand2_2 _TECHMAP_REPLACE_ (.A(a), .B(b), .Y(y));
endmodule
module wb_adapter_dff2 (input clk, input d, output q);
  sky130_fd_sc_hd__dfxtp_2 _TECHMAP_REPLACE_ (.CLK(clk), .D(d), .Q(q));
endmodule
module wb_adapter_icg (input clk, input en, output gclk);
  sky130_fd_sc_hd__dlclkp_4 _TECHMAP_REPLACE_ (.CLK(clk), .GATE(en), .GCLK(gclk));
endmodule
module wb_adapter_buf (input a, output y);
  sky130_fd_sc_hd__buf_1 _TECHMAP_REPLACE_ (.A(a), .X(y));
endmodule
module wb_adapter_a21o (input a1, input a2, input b1, output x);
  sky130_fd_sc_hd__a21o_1 _TECHMAP_REPLACE_ (.A1(a1), .A2(a2), .B1(b1), .X(x));
endmodule
module wb_adapter_nor2_2 (input a, input b, output y);
  sky130_fd_sc_hd__nor2_2 _TECHMAP_REPLACE_ (.A(a), .B(b), .Y(y));
endmodule
module wb_adapter_inv_1 (input a, output y);
  sky130_fd_sc_hd__inv_1 _TECHMAP_REPLACE_ (.A(a), .Y(y));
endmodule
