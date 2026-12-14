                                        
  
                                                                         
                                                                     
                                                                               
                                                                            
                                                           
  
                                                                                          
                                                                           
                                                                            
                       
  
                                                                              
                                                                                
                                                                             
                                                                        
                                                             
                                                                               
                                                                               
                                                                              
                                                                                 
                                                                              
                                                                            

`default_nettype none

                                                             
                                                                                
module chacha_sdff #(parameter W = 1)
  (input wire clk, input wire sce, input wire [W-1:0] scd, input wire [W-1:0] d,
   output wire [W-1:0] q);
  reg [W-1:0] r;
  assign q = r;
  always @(posedge clk) r <= sce ? scd : d;
endmodule

                                                                                
module chacha_g_nand2(input wire a, b, output wire y);     assign y = ~(a & b);        endmodule
module chacha_g_nor2 (input wire a, b, output wire y);     assign y = ~(a | b);        endmodule
module chacha_g_inv  (input wire a, output wire y);        assign y = ~a;              endmodule
module chacha_g_xor2 (input wire a, b, output wire y);     assign y = a ^ b;           endmodule
module chacha_g_xnor2(input wire a, b, output wire y);     assign y = ~(a ^ b);        endmodule
module chacha_g_aoi21(input wire a1, a2, b1, output wire y); assign y = ~((a1 & a2) | b1); endmodule
module chacha_g_oai21(input wire a1, a2, b1, output wire y); assign y = ~((a1 | a2) & b1); endmodule

module chacha_qr(input wire [31:0] a, b, c, d, output wire [31:0] a_o, b_o, c_o, d_o);
  wire [31:0] a1, c1, t1, t2, t3, t4;
  chacha_add32 u1 (.a(a),  .b(b),   .e(d),  .s(a1),  .t(t1));
  wire [31:0] d1 = {t1[15:0], t1[31:16]};                      
  chacha_add32 u2 (.a(c),  .b(d1),  .e(b),  .s(c1),  .t(t2));
  wire [31:0] b1 = {t2[19:0], t2[31:20]};                      
  chacha_add32 u3 (.a(a1), .b(b1),  .e(d1), .s(a_o), .t(t3));
  assign d_o = {t3[23:0], t3[31:24]};                         
  chacha_add32 u4 (.a(c1), .b(d_o), .e(b1), .s(c_o), .t(t4));
  assign b_o = {t4[24:0], t4[31:25]};                         
endmodule

module chacha(
  input  wire         clk,
  input  wire         reset_n,
  input  wire         cs,
  input  wire         we,
  input  wire [7 : 0] addr,
  input  wire [31 : 0] write_data,
  output wire [31 : 0] read_data
);

  function [31:0] bswap(input [31:0] w);
    bswap = {w[7:0], w[15:8], w[23:16], w[31:24]};
  endfunction

                                                                    
                                                                              
                                                        
                                                                    
  wire wr = cs & we;
  wire [31:0] wd = write_data & {32{reset_n}};
  wire page_0 = addr[7:4] == 4'h0;
  wire page_1 = addr[7:4] == 4'h1;
  wire page_2 = addr[7:4] == 4'h2;
  wire page_4 = addr[7:4] == 4'h4;
  wire page_8 = addr[7:4] == 4'h8;

  wire [7:0]  we_key;
  wire [1:0]  we_iv;
  wire [15:0] we_din;
  genvar gi;
  generate
    for (gi = 0; gi < 8; gi = gi + 1) begin : g_wekey
      assign we_key[gi] = (wr & page_1 & (addr[3:0] == gi)) | ~reset_n;
    end
    for (gi = 0; gi < 2; gi = gi + 1) begin : g_weiv
      assign we_iv[gi] = (wr & page_2 & (addr[3:0] == gi)) | ~reset_n;
    end
    for (gi = 0; gi < 16; gi = gi + 1) begin : g_wedin
      assign we_din[gi] = (wr & page_4 & (addr[3:0] == gi)) | ~reset_n;
    end
  endgenerate
  wire ctrl_wr   = wr & page_0 & (addr[3:0] == 4'h8);
  wire keylen_we = wr & page_0 & (addr[3:0] == 4'ha);
  wire rounds_we = wr & page_0 & (addr[3:0] == 4'hb);

                                                                    
                                                                    
                                                                    
  wire [255:0] key_q;
  wire [63:0]  iv_q;
  wire [511:0] din_q;
  wire         keylen_q;
  wire [4:0]   rounds_q;
  generate
    for (gi = 0; gi < 8; gi = gi + 1) begin : g_key
      chacha_sdff #(32) r (.clk(clk), .sce(we_key[gi]), .scd(wd),
                           .d(key_q[gi*32 +: 32]), .q(key_q[gi*32 +: 32]));
    end
    for (gi = 0; gi < 2; gi = gi + 1) begin : g_iv
      chacha_sdff #(32) r (.clk(clk), .sce(we_iv[gi]), .scd(wd),
                           .d(iv_q[gi*32 +: 32]), .q(iv_q[gi*32 +: 32]));
    end
    for (gi = 0; gi < 16; gi = gi + 1) begin : g_din
      chacha_sdff #(32) r (.clk(clk), .sce(we_din[gi]), .scd(wd),
                           .d(din_q[gi*32 +: 32]), .q(din_q[gi*32 +: 32]));
    end
  endgenerate
  chacha_sdff #(1) r_keylen (.clk(clk), .sce(keylen_we | ~reset_n), .scd(wd[0]),
                             .d(keylen_q), .q(keylen_q));
  chacha_sdff #(5) r_rounds (.clk(clk), .sce(rounds_we | ~reset_n), .scd(wd[4:0]),
                             .d(rounds_q), .q(rounds_q));

                                                                    
                                                                              
                                                                    
  reg       busy, valid, ctr_set;
  reg [4:0] n;
  wire last    = busy & (n[4:1] == 4'd0);                                       
  wire can     = ~busy | (n[4:1] == 4'd0);
  wire a_init  = ctrl_wr & write_data[0] & can & reset_n;
  wire a_next  = ctrl_wr & ~write_data[0] & write_data[1] & ctr_set & can & reset_n;
  wire accept  = a_init | a_next;
  wire colph   = ~n[0];                                                       

  always @(posedge clk) begin
    if (!reset_n) begin
      busy    <= 1'b0;
      valid   <= 1'b0;
      ctr_set <= 1'b0;
      n       <= 5'd0;
    end else begin
      if (accept) begin
        busy  <= 1'b1;
        valid <= 1'b0;
        n     <= {rounds_q[4:1], 1'b0};
      end else begin
        if (n != 5'd0) n <= n - 5'd1;
        if (last) begin
          busy  <= 1'b0;
          valid <= 1'b1;
        end
      end
      if (a_init) ctr_set <= 1'b1;
    end
  end

                                                                    
                                                                              
                                                                   
                                                                    
  wire [63:0] ctr_q;
  wire [63:0] ctr_d = a_init ? 64'd0 : (ctr_q + 64'd1);
  chacha_sdff #(64) r_ctr (.clk(clk), .sce(accept), .scd(ctr_d), .d(ctr_q), .q(ctr_q));

                                                                    
                                             
                                                                    
  wire [31:0] c1_w = keylen_q ? 32'h3320646e : 32'h3120646e;
  wire [31:0] c2_w = keylen_q ? 32'h79622d32 : 32'h79622d36;
  wire [511:0] init_w;                                 
  assign init_w[31:0]    = 32'h61707865;
  assign init_w[63:32]   = c1_w;
  assign init_w[95:64]   = c2_w;
  assign init_w[127:96]  = 32'h6b206574;
  generate
    for (gi = 0; gi < 4; gi = gi + 1) begin : g_init
      assign init_w[(4+gi)*32 +: 32] = bswap(key_q[gi*32 +: 32]);
      assign init_w[(8+gi)*32 +: 32] = keylen_q ? bswap(key_q[(4+gi)*32 +: 32])
                                                : bswap(key_q[gi*32 +: 32]);
    end
  endgenerate
  assign init_w[12*32 +: 32] = ctr_d[31:0];
  assign init_w[13*32 +: 32] = ctr_d[63:32];
  assign init_w[14*32 +: 32] = bswap(iv_q[31:0]);
  assign init_w[15*32 +: 32] = bswap(iv_q[63:32]);

                                                                                 
  wire [319:0] snap_d = {init_w[16*32-1 : 14*32], init_w[12*32-1 : 4*32]};
  wire [319:0] snap_q;
  wire         kl_snap;
  chacha_sdff #(320) r_snap (.clk(clk), .sce(accept), .scd(snap_d), .d(snap_q), .q(snap_q));
  chacha_sdff #(1)   r_kl   (.clk(clk), .sce(accept), .scd(keylen_q), .d(kl_snap), .q(kl_snap));

                                                                    
                                                                           
                                                                     
                                                                    
  wire [511:0] x_q, x_d, y;
  wire [127:0] c_in;
  generate
    for (gi = 0; gi < 4; gi = gi + 1) begin : g_qr
                                                                                          
      assign c_in[gi*32 +: 32] = colph ? x_q[(8+((gi+1)&3))*32 +: 32]
                                       : x_q[(8+((gi+3)&3))*32 +: 32];
      chacha_qr u (.a(x_q[gi*32 +: 32]), .b(x_q[(4+gi)*32 +: 32]),
                   .c(c_in[gi*32 +: 32]), .d(x_q[(12+gi)*32 +: 32]),
                   .a_o(y[gi*32 +: 32]), .b_o(y[(4+gi)*32 +: 32]),
                   .c_o(y[(8+gi)*32 +: 32]), .d_o(y[(12+gi)*32 +: 32]));
    end
    for (gi = 0; gi < 4; gi = gi + 1) begin : g_wb
      assign x_d[gi*32 +: 32]       = colph ? y[((gi+1)&3)*32 +: 32]
                                            : y[((gi+3)&3)*32 +: 32];
      assign x_d[(4+gi)*32 +: 32]   = y[(4+((gi+2)&3))*32 +: 32];
      assign x_d[(8+gi)*32 +: 32]   = y[(8+gi)*32 +: 32];
      assign x_d[(12+gi)*32 +: 32]  = y[(12+gi)*32 +: 32];
    end
  endgenerate
                                                                 
                                                                      
  wire [511:0] init_p = {init_w[511:384], init_w[351:256], init_w[383:352],
                         init_w[255:0]};
  wire         x_sce = accept | ~busy;
  wire [511:0] x_scd = accept ? init_p : x_q;
  chacha_sdff #(512) r_x (.clk(clk), .sce(x_sce), .scd(x_scd), .d(x_d), .q(x_q));

                                                                    
                                                                          
                                   
                                                                    
  wire [511:0] o_q;
  chacha_sdff #(512) r_o (.clk(clk), .sce(accept), .scd(din_q), .d(o_q), .q(o_q));

                                                                    
                                                                 
                                                                    
  wire [511:0] x0_w;
  assign x0_w[31:0]   = 32'h61707865;
  assign x0_w[63:32]  = kl_snap ? 32'h3320646e : 32'h3120646e;
  assign x0_w[95:64]  = kl_snap ? 32'h79622d32 : 32'h79622d36;
  assign x0_w[127:96] = 32'h6b206574;
  assign x0_w[12*32-1 : 4*32]  = snap_q[255:0];               
  assign x0_w[14*32-1 : 12*32] = ctr_q;                           
  assign x0_w[16*32-1 : 14*32] = snap_q[319:256];               

                                                                                         
  wire [511:0] x_nat = {x_q[511:384], x_q[287:256], x_q[383:288], x_q[255:0]};

  wire [15:0] w_sel;
  generate
    for (gi = 0; gi < 16; gi = gi + 1) begin : g_wsel
      assign w_sel[gi] = addr[3:0] == gi;
    end
  endgenerate
  reg [31:0] rx, rx0, ro, rkey, riv;
  integer i;
  always @* begin
    rx = 32'h0; rx0 = 32'h0; ro = 32'h0; rkey = 32'h0; riv = 32'h0;
    for (i = 0; i < 16; i = i + 1) begin
      rx  = rx  | ({32{w_sel[i]}} & x_nat[i*32 +: 32]);
      rx0 = rx0 | ({32{w_sel[i]}} & x0_w[i*32 +: 32]);
      ro  = ro  | ({32{w_sel[i]}} & o_q[i*32 +: 32]);
    end
    for (i = 0; i < 8; i = i + 1) rkey = rkey | ({32{w_sel[i]}} & key_q[i*32 +: 32]);
    for (i = 0; i < 2; i = i + 1) riv  = riv  | ({32{w_sel[i]}} & iv_q[i*32 +: 32]);
  end
  wire [31:0] sum_unused, out_b;
  chacha_add32f #(.WITH_S(0)) u_rd (.a(rx0), .b(rx), .e(bswap(ro)), .s(sum_unused), .t(out_b));
  wire [31:0] out_w = bswap(out_b);

  wire [31:0] rmux0 =
      ({32{w_sel[0]}} & 32'h63686163) |
      ({32{w_sel[1]}} & 32'h68612020) |
      ({32{w_sel[2]}} & 32'h302e3830) |
      ({32{w_sel[9]}} & {30'h0, valid, ~busy}) |
      ({32{w_sel[10]}} & {31'h0, keylen_q}) |
      ({32{w_sel[11]}} & {27'h0, rounds_q});

  wire s_p0 = cs & page_0;
  wire s_p1 = cs & page_1 & ~addr[3];
  wire s_p2 = cs & page_2 & ~addr[3] & ~addr[2] & ~addr[1];
  wire s_p8 = cs & page_8 & valid;
  assign read_data = ({32{s_p0}} & rmux0) | ({32{s_p1}} & rkey) |
                     ({32{s_p2}} & riv) | ({32{s_p8}} & out_w);
endmodule

`default_nettype wire
