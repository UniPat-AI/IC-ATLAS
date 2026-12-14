                                                                         
                                                                            
                                                                            
                                                                  
                                                                          
                     
module rv_rdport (
  input  wire [31:0]   sel,                         
  input  wire [1023:0] q,                                   
  output wire [31:0]   m0,
  output wire [31:0]   m1
);
  genvar b, j;
  generate for (b = 0; b < 32; b = b + 1) begin : g_bit
    wire [15:0] n;
    for (j = 0; j < 15; j = j + 1) begin : g_leaf
      rv_a22oi u_l (.A1(sel[2*j+1]), .A2(q[32*(2*j+1) + b]),
                    .B1(sel[2*j+2]), .B2(q[32*(2*j+2) + b]), .Y(n[j]));
    end
    rv_nand2 u_l31 (.A(sel[31]), .B(q[32*31 + b]), .Y(n[15]));
    wire [3:0] p;
    for (j = 0; j < 4; j = j + 1) begin : g_or8
      rv_nand4 u_o (.A(n[4*j]), .B(n[4*j+1]), .C(n[4*j+2]), .D(n[4*j+3]), .Y(p[j]));
    end
    rv_nor2 u_m0 (.A(p[0]), .B(p[1]), .Y(m0[b]));
    rv_nor2 u_m1 (.A(p[2]), .B(p[3]), .Y(m1[b]));
  end endgenerate
endmodule
