                                                        
module chacha_sdff #(parameter W = 1)
  (input wire clk, input wire sce, input wire [W-1:0] scd, input wire [W-1:0] d,
   output wire [W-1:0] q);
  genvar i;
  generate
    for (i = 0; i < W; i = i + 1) begin
      sky130_fd_sc_hd__sdfxtp_1 ff (.CLK(clk), .D(d[i]), .SCD(scd[i]), .SCE(sce), .Q(q[i]));
    end
  endgenerate
endmodule

                                                                               
module chacha_g_nand2(input wire a, b, output wire y); sky130_fd_sc_hd__nand2_1 c (.A(a), .B(b), .Y(y)); endmodule
module chacha_g_nor2 (input wire a, b, output wire y); sky130_fd_sc_hd__nor2_1  c (.A(a), .B(b), .Y(y)); endmodule
module chacha_g_inv  (input wire a, output wire y);    sky130_fd_sc_hd__inv_1   c (.A(a), .Y(y)); endmodule
module chacha_g_xor2 (input wire a, b, output wire y); sky130_fd_sc_hd__xor2_1  c (.A(a), .B(b), .X(y)); endmodule
module chacha_g_aoi21(input wire a1, a2, b1, output wire y); sky130_fd_sc_hd__a21oi_1 c (.A1(a1), .A2(a2), .B1(b1), .Y(y)); endmodule
module chacha_g_oai21(input wire a1, a2, b1, output wire y); sky130_fd_sc_hd__o21ai_1 c (.A1(a1), .A2(a2), .B1(b1), .Y(y)); endmodule
module chacha_g_xnor2(input wire a, b, output wire y); sky130_fd_sc_hd__xnor2_1 c (.A(a), .B(b), .Y(y)); endmodule

                                                                          
                                                                    
module chacha_g_dec4 #(parameter [3:0] V = 4'd0) (input wire [3:0] a, output wire y);
  function integer nth(input [3:0] v, input integer pol, input integer k);
    integer j, c;
    begin
      nth = 0; c = 0;
      for (j = 0; j < 4; j = j + 1)
        if (v[j] == pol) begin
          if (c == k) nth = j;
          c = c + 1;
        end
    end
  endfunction
  localparam integer N1 = V[0] + V[1] + V[2] + V[3];
  localparam integer T0 = nth(V, 1, 0), T1 = nth(V, 1, 1), T2 = nth(V, 1, 2), T3 = nth(V, 1, 3);
  localparam integer F0 = nth(V, 0, 0), F1 = nth(V, 0, 1), F2 = nth(V, 0, 2), F3 = nth(V, 0, 3);
  generate
    if (N1 == 4)
      sky130_fd_sc_hd__and4_1   c (.A(a[T0]), .B(a[T1]), .C(a[T2]), .D(a[T3]), .X(y));
    else if (N1 == 3)
      sky130_fd_sc_hd__and4b_1  c (.A_N(a[F0]), .B(a[T0]), .C(a[T1]), .D(a[T2]), .X(y));
    else if (N1 == 2)
      sky130_fd_sc_hd__and4bb_1 c (.A_N(a[F0]), .B_N(a[F1]), .C(a[T0]), .D(a[T1]), .X(y));
    else if (N1 == 1)
      sky130_fd_sc_hd__nor4b_1  c (.A(a[F0]), .B(a[F1]), .C(a[F2]), .D_N(a[T0]), .Y(y));
    else
      sky130_fd_sc_hd__nor4_1   c (.A(a[F0]), .B(a[F1]), .C(a[F2]), .D(a[F3]), .Y(y));
  endgenerate
endmodule
