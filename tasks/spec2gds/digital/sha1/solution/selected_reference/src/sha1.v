                                                                               
  
                   
                                                                         
                                                                            
                                                                      
                                                                     
                                    
                                                                           
                                                                           
                                                                             
                                                                              
                                                                            
                                             
                                                                         
                                                                      
                                                                           
                                                                            
                                          

                                                          
`ifndef SHA1_ADD_H
`define SHA1_ADD_H 1
`endif
`ifndef SHA1_ADD_T
`define SHA1_ADD_T 1
`endif
`ifndef SHA1_ADD_Q
`define SHA1_ADD_Q 1
`endif
`ifndef SHA1_ADD_P
`define SHA1_ADD_P 1
`endif
                                                                      
                                                                           
`ifndef SHA1_WB
`define SHA1_WB 2
`endif
`ifndef SHA1_ICG
`define SHA1_ICG sky130_fd_sc_hd__dlclkp_4
`endif

module sha1 (
  input  wire        clk,
  input  wire        reset_n,
  input  wire        cs,
  input  wire        we,
  input  wire [7:0]  address,
  input  wire [31:0] write_data,
  output wire [31:0] read_data,
  output wire        error
);

                                                                       
               
                                                                       
  wire wr = cs & we;
  wire rd = cs & ~we;

  wire addr_blk  = (address[7:4] == 4'h1);
  wire addr_ctrl = (address == 8'h08);

                                                                            
                                                                      
  wire [1:0] gclk_c;
  sha1_icg u_icg_c0 (.clk(clk), .en(reset_n), .gclk(gclk_c[0]));
  sha1_icg u_icg_c1 (.clk(clk), .en(reset_n), .gclk(gclk_c[1]));

                                                                       
                                                                    
                                                                       
  wire [511:0] blk;                                      
  wire [15:0]  bvalid;
                                                               
  wire gclk_bv;
  sha1_icg u_icg_bv (.clk(clk), .en(wr & addr_blk), .gclk(gclk_bv));

  genvar gi, gj;
  generate
    for (gi = 0; gi < 16; gi = gi + 1) begin : g_blk
      wire wen = wr & addr_blk & (address[3:0] == gi);
      wire gclk;
      sha1_icg u_icg (.clk(clk), .en(wen), .gclk(gclk));
      reg [31:0] word;
      always @(posedge gclk) word <= write_data;
      assign blk[32*gi +: 32] = word;
      reg v;
      always @(posedge gclk_bv or negedge reset_n)
        if (!reset_n) v <= 1'b0;
        else          v <= v | wen;
      assign bvalid[gi] = v;
    end
  endgenerate

                                                                       
                               
                                                                       
  reg init_reg, next_reg, ready_reg, dv_reg;
  wire core_ready;
  reg  core_dv;

  always @(posedge gclk_c[1] or negedge reset_n) begin
    if (!reset_n) begin
      init_reg  <= 1'b0;
      next_reg  <= 1'b0;
      ready_reg <= 1'b0;
      dv_reg    <= 1'b0;
    end else begin
      init_reg  <= wr & addr_ctrl & write_data[0];
      next_reg  <= wr & addr_ctrl & write_data[1];
      ready_reg <= core_ready;
      dv_reg    <= core_dv;
    end
  end

                                                                       
                   
                                                                       
  localparam S_IDLE = 3'd0, S_LDIV = 3'd1, S_FEED = 3'd2, S_RND = 3'd3, S_FIN = 3'd4;

  reg [2:0] state;
  reg [6:0] cnt;
  reg       hvalid;
  reg [6:0] tq;                                           
  reg [3:0] ksel;                                                 
  reg [3:0] fsel;                                             

  assign core_ready = (state == S_IDLE);

  wire accept = (state == S_IDLE) & (init_reg | next_reg);
  wire do_iv  = init_reg | ~hvalid;
  wire last5  = (cnt == 7'd4);

  always @(posedge gclk_c[0] or negedge reset_n) begin
    if (!reset_n) begin
      state   <= S_IDLE;
      cnt     <= 7'd0;
      hvalid  <= 1'b0;
      core_dv <= 1'b0;
    end else begin
      case (state)
        S_IDLE: if (accept) begin
          state   <= do_iv ? S_LDIV : S_FEED;
          cnt     <= 7'd0;
          core_dv <= 1'b0;
          if (do_iv) hvalid <= 1'b1;
        end
        S_LDIV: begin
          cnt <= last5 ? 7'd0 : cnt + 7'd1;
          if (last5) state <= S_FEED;
        end
        S_FEED: begin
          cnt <= last5 ? 7'd0 : cnt + 7'd1;
          if (last5) state <= S_RND;
        end
        S_RND: begin
          cnt <= (cnt == 7'd79) ? 7'd0 : cnt + 7'd1;
          if (cnt == 7'd79) state <= S_FIN;
        end
        S_FIN: begin
          cnt <= last5 ? 7'd0 : cnt + 7'd1;
          if (last5) begin
            state   <= S_IDLE;
            core_dv <= 1'b1;
          end
        end
        default: state <= S_IDLE;
      endcase
    end
  end

                                                                            
                            
  wire gclk_t;
  sha1_icg u_icg_t (.clk(clk), .en(~core_ready), .gclk(gclk_t));
  wire q_start = (state == S_FEED) & (cnt == 7'd2);
  always @(posedge gclk_t) begin
    if (q_start) begin
      tq   <= 7'd0;
      ksel <= 4'b0001;
    end else begin
      tq <= tq + 7'd1;
      if (tq == 7'd19) ksel <= 4'b0010;
      else if (tq == 7'd39) ksel <= 4'b0100;
      else if (tq == 7'd59) ksel <= 4'b1000;
    end
    fsel <= ksel;
  end

                                                                      
  reg  c_ldiv, c_feed_rot, c_feed_pl, c_run, c_run_de, c_fin_lo, c_fin_hi, c_wshift;
  reg  [4:0] c_ivk;                                                     
  always @(posedge gclk_c[1] or negedge reset_n) begin
    if (!reset_n) begin
      c_ldiv <= 1'b0; c_feed_rot <= 1'b0; c_feed_pl <= 1'b0; c_run <= 1'b0;
      c_run_de <= 1'b0;
      c_fin_lo <= 1'b0; c_fin_hi <= 1'b0; c_wshift <= 1'b0; c_ivk <= 5'd0;
    end else begin
                               
      c_ldiv     <= (accept & do_iv) | ((state == S_LDIV) & ~last5);
      c_feed_rot <= (accept & ~do_iv) | ((state == S_LDIV) & last5) |
                    ((state == S_FEED) & (cnt < 7'd2));
      c_feed_pl  <= (state == S_FEED) & ((cnt == 7'd2) | (cnt == 7'd3));
      c_run      <= ((state == S_FEED) & last5) | ((state == S_RND) & (cnt != 7'd79));
      c_fin_lo   <= ((state == S_RND) & (cnt == 7'd79)) | ((state == S_FIN) & (cnt < 7'd2));
      c_fin_hi   <= (state == S_FIN) & ((cnt == 7'd2) | (cnt == 7'd3));
                                                                            
                                                                          
      c_run_de   <= (state == S_RND) & (cnt >= 7'd75) & (cnt != 7'd79);
      c_wshift   <= ((state == S_FEED) & (cnt >= 7'd2)) | (state == S_RND);
      c_ivk      <= (accept & do_iv) ? 5'b00001 :
                    (state == S_LDIV & ~last5) ? {c_ivk[3:0], 1'b0} : 5'b00000;
    end
  end

  wire en_h    = c_ldiv | c_feed_rot | c_feed_pl | c_fin_lo | c_fin_hi;
  wire en_ae   = c_feed_rot | c_feed_pl | c_run | c_fin_lo | c_fin_hi;
  wire en_de   = c_feed_rot | c_feed_pl | c_run_de | c_fin_lo | c_fin_hi;
  wire w_load  = accept;

                                                           
  localparam WB = `SHA1_WB;
  localparam WPB = (WB > 2) ? 2 : 1;
  reg  [WPB-1:0] wph;
  wire wph_last = (wph == WB - 1);
  always @(posedge gclk_c[1] or negedge reset_n)
    if (!reset_n)      wph <= 0;
    else if (w_load)   wph <= 0;
    else if (c_wshift) wph <= wph_last ? 0 : wph + 1'b1;

  wire en_w    = w_load | (c_wshift & wph_last);
  wire en_pq   = c_feed_pl | c_run;

                                                                       
                       
                                                                       
                                                                             
  wire [4:0]  gclk_h, gclk_ae;
  wire [15:0] gclk_w;
  wire [1:0]  gclk_pq;
  generate
    for (gi = 0; gi < 5; gi = gi + 1) begin : g_icg5
      sha1_icg u_h  (.clk(clk), .en(en_h),  .gclk(gclk_h[gi]));
      sha1_icg u_ae (.clk(clk), .en((gi < 3) ? en_ae : en_de), .gclk(gclk_ae[gi]));
    end
    for (gi = 0; gi < 16; gi = gi + 1) begin : g_icgw
      sha1_icg u_w (.clk(clk), .en(en_w), .gclk(gclk_w[gi]));
    end
    for (gi = 0; gi < 2; gi = gi + 1) begin : g_icgpq
      sha1_icg u_pq (.clk(clk), .en(en_pq), .gclk(gclk_pq[gi]));
    end
  endgenerate

  reg [31:0] h0, h1, h2, h3, h4;
  reg [31:0] a, b, c, d, e;

                                                                           
                       
  wire [31:0] xfin = ({32{c_fin_lo}} & e) | ({32{c_fin_hi}} & {e[29:0], e[31:30]});
  wire [31:0] hsum;
  sha1_add32 #(.KIND(`SHA1_ADD_H)) u_add_h (.x(h4), .y(xfin), .s(hsum));

                                                     
  wire [31:0] ivk = ({32{c_ivk[0]}} & 32'hC3D2E1F0) |
                    ({32{c_ivk[1]}} & 32'h10325476) |
                    ({32{c_ivk[2]}} & 32'h98BADCFE) |
                    ({32{c_ivk[3]}} & 32'hEFCDAB89) |
                    ({32{c_ivk[4]}} & 32'h67452301);

  always @(posedge gclk_h[0]) h0 <= c_ldiv ? ivk : hsum;
  always @(posedge gclk_h[1]) h1 <= h0;
  always @(posedge gclk_h[2]) h2 <= h1;
  always @(posedge gclk_h[3]) h3 <= h2;
  always @(posedge gclk_h[4]) h4 <= h3;

                                                                       
                           
                                                                       
  reg  [31:0] p, q;
  wire [31:0] t_sum;
  sha1_add32 #(.KIND(`SHA1_ADD_T)) u_add_t (.x({a[26:0], a[31:27]}), .y(p), .s(t_sum));

  wire [31:0] feedv = ({32{c_feed_rot}} & {h4[29:0], h4[31:30]}) |
                      ({32{c_feed_pl}}  & h4);

  always @(posedge gclk_ae[0]) a <= ({32{c_run}} & t_sum) | feedv;
  always @(posedge gclk_ae[1]) b <= a;
  always @(posedge gclk_ae[2]) c <= {b[1:0], b[31:2]};                   
  always @(posedge gclk_ae[3]) d <= c;
  always @(posedge gclk_ae[4]) e <= d;

                                                                       
                                                              
                                                                       
                                                            
  wire [511:0] w;
  wire [32*(16+WB)-1:0] wx;
  assign wx[511:0] = w;
  generate
    for (gj = 0; gj < WB; gj = gj + 1) begin : g_wn
      wire [31:0] x = wx[32*(13+gj) +: 32] ^ wx[32*(8+gj) +: 32] ^
                      wx[32*(2+gj) +: 32]  ^ wx[32*gj +: 32];
      assign wx[32*(16+gj) +: 32] = {x[30:0], x[31]};
    end
  endgenerate
  wire [511:0] wshift = wx[32*(16+WB)-1:32*WB];

  generate
    for (gj = 0; gj < 512; gj = gj + 1) begin : g_w
      sha1_sdff u_ff (.clk(gclk_w[gj/32]), .d(wshift[gj]), .sd(blk[gj]), .se(w_load), .q(w[gj]));
    end
  endgenerate

                                                                       
                   
                                                                       
                                                      
  wire [31:0] kval = ({32{ksel[0]}} & 32'h5A827999) |
                     ({32{ksel[1]}} & 32'h6ED9EBA1) |
                     ({32{ksel[2]}} & 32'h8F1BBCDC) |
                     ({32{ksel[3]}} & 32'hCA62C1D6);
                                                        
  reg  [31:0] w0;
  integer wi;
  always @(*) begin
    w0 = 32'h0;
    for (wi = 0; wi < WB; wi = wi + 1)
      w0 = w0 | ({32{wph == wi}} & w[32*wi +: 32]);
  end
  wire [31:0] qs   = c ^ kval ^ w0;
  wire [31:0] qc   = (c & kval) | (c & w0) | (kval & w0);
  wire [31:0] q_sum;
  assign q_sum[0] = qs[0];
  sha1_add31 #(.KIND(`SHA1_ADD_Q)) u_add_q (.x(qs[31:1]), .y(qc[30:0]), .s(q_sum[31:1]));

                                                                
  wire [31:0] fx = a;
  wire [31:0] fy = {b[1:0], b[31:2]};
  wire [31:0] fz = c;
  wire f_ch  = fsel[0];
  wire f_maj = fsel[2];
                     
  wire [31:0] f1 = f_ch ? fy : (f_maj ? (fy | fz) : ~(fy ^ fz));
  wire [31:0] f0 = f_ch ? fz : (f_maj ? (fy & fz) :  (fy ^ fz));
  wire [31:0] fv = (fx & f1) | (~fx & f0);
  wire [31:0] p_sum;
  sha1_add32 #(.KIND(`SHA1_ADD_P)) u_add_p (.x(fv), .y(q), .s(p_sum));

  always @(posedge gclk_pq[0]) q <= q_sum;
  always @(posedge gclk_pq[1]) p <= p_sum;

                                                                       
             
                                                                       
                                                                            
                                                                            
  wire [31:0] bgrp [0:3];
  wire [3:0]  bgv;
  generate
    for (gi = 0; gi < 4; gi = gi + 1) begin : g_bgrp
      assign bgrp[gi] = blk[128*gi + 32*address[1:0] +: 32];
      assign bgv[gi]  = bvalid[4*gi + address[1:0]] & (address[3:2] == gi);
    end
  endgenerate
  wire [31:0] bdata = ({32{bgv[0]}} & bgrp[0]) | ({32{bgv[1]}} & bgrp[1]) |
                      ({32{bgv[2]}} & bgrp[2]) | ({32{bgv[3]}} & bgrp[3]);

  reg [31:0] rdata;
  reg        rerr;
  always @(*) begin
    rdata = 32'h0;
    rerr  = 1'b0;
    if (rd) begin
      case (address)
        8'h00: rdata = 32'h73686131;
        8'h01: rdata = 32'h20202020;
        8'h02: rdata = 32'h302e3630;
        8'h08: rdata = {30'h0, next_reg, init_reg};
        8'h09: rdata = {30'h0, dv_reg, ready_reg};
        8'h20: begin rdata = {32{hvalid}} & h0; rerr = 1'b1; end
        8'h21: begin rdata = {32{hvalid}} & h1; rerr = 1'b1; end
        8'h22: begin rdata = {32{hvalid}} & h2; rerr = 1'b1; end
        8'h23: begin rdata = {32{hvalid}} & h3; rerr = 1'b1; end
        8'h24: begin rdata = {32{hvalid}} & h4; rerr = 1'b1; end
        default: begin
          rerr = 1'b1;
          if (addr_blk) rdata = bdata;
        end
      endcase
    end
  end

  assign read_data = rdata;
  assign error     = rerr;

endmodule

                                                                         
                                                                              
                            
module sha1_add32 #(parameter KIND = 0) (
  input  wire [31:0] x,
  input  wire [31:0] y,
  output wire [31:0] s
);
  generate
    if (KIND == 0)      begin : g_ks sha1_add_ks32 u (.x(x), .y(y), .s(s)); end
    else if (KIND == 1) begin : g_hc sha1_add_hc32 u (.x(x), .y(y), .s(s)); end
    else if (KIND == 2) begin : g_sk sha1_add_sk32 u (.x(x), .y(y), .s(s)); end
    else                begin : g_bk sha1_add_bk32 u (.x(x), .y(y), .s(s)); end
  endgenerate
endmodule

                                                             
module sha1_add31 #(parameter KIND = 0) (
  input  wire [30:0] x,
  input  wire [30:0] y,
  output wire [30:0] s
);
  generate
    if (KIND == 1) begin : g_hc sha1_add_hc31 u (.x(x), .y(y), .s(s)); end
    else           begin : g_ks sha1_add_ks31 u (.x(x), .y(y), .s(s)); end
  endgenerate
endmodule

                                                  
module sha1_icg (
  input  wire clk,
  input  wire en,
  output wire gclk
);
  `SHA1_ICG u_cg (.CLK(clk), .GATE(en), .GCLK(gclk));
endmodule

                                                    
module sha1_sdff (
  input  wire clk,
  input  wire d,
  input  wire sd,
  input  wire se,
  output wire q
);
  sky130_fd_sc_hd__sdfxtp_1 u_ff (.CLK(clk), .D(d), .SCD(sd), .SCE(se), .Q(q));
endmodule
