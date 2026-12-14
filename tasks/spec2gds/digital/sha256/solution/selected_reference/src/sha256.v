                                                   
                                                                             
                                                                           
                                                                  
`default_nettype none
module sha256(
              input  wire          clk,
              input  wire          reset_n,
              input  wire          cs,
              input  wire          we,
              input  wire  [7 : 0] address,
              input  wire  [31 : 0] write_data,
              output wire  [31 : 0] read_data,
              output wire          error
             );
  parameter R = 2;
  parameter SCANFF = 1;                                                
  parameter RIPH = 0;                                                 
  parameter RIPW = 0;                                          
  parameter KREG = 1;                                                              
  parameter HKW = 1;                                                                  
  localparam NR = 64 / R;                             
  localparam CW = (R == 2) ? 6 : 5;                    
                                                           
  localparam ADD1 = (R == 2) ? NR - 1 : NR;

                                                                          
  wire zero;
  sky130_fd_sc_hd__xor2_1 u_zero (.A(reset_n), .B(reset_n), .X(zero));
  assign error = zero;

                                                                       
              
                                                                       
  function [31:0] ror(input [31:0] x, input integer n);
    ror = (x >> n) | (x << (32 - n));
  endfunction
  function [31:0] bsig0(input [31:0] x); bsig0 = ror(x,2) ^ ror(x,13) ^ ror(x,22); endfunction
  function [31:0] bsig1(input [31:0] x); bsig1 = ror(x,6) ^ ror(x,11) ^ ror(x,25); endfunction
  function [31:0] ssig0(input [31:0] x); ssig0 = ror(x,7) ^ ror(x,18) ^ (x >> 3); endfunction
  function [31:0] ssig1(input [31:0] x); ssig1 = ror(x,17) ^ ror(x,19) ^ (x >> 10); endfunction
  function [31:0] fch (input [31:0] x, y, z); fch  = (x & y) ^ (~x & z); endfunction
  function [31:0] fmaj(input [31:0] x, y, z); fmaj = (x & y) | (x & z) | (y & z); endfunction
                                                       
  function [63:0] csa(input [31:0] x, y, z);
    reg [31:0] s, c;
    begin
      s = x ^ y ^ z;
      c = (x & y) | (x & z) | (y & z);
      csa = {c[30:0], 1'b0, s};
    end
  endfunction

                                                                  
  function [31:0] radd(input [31:0] x, y);
    integer i;
    reg c;
    begin
      c = 1'b0;
      for (i = 0; i < 32; i = i + 1) begin
        radd[i] = x[i] ^ y[i] ^ c;
        c = (x[i] & y[i]) | (x[i] & c) | (y[i] & c);
      end
    end
  endfunction

  function [31:0] kconst(input [5:0] i);
    case (i)
      6'd0 : kconst = 32'h428a2f98; 6'd1 : kconst = 32'h71374491; 6'd2 : kconst = 32'hb5c0fbcf; 6'd3 : kconst = 32'he9b5dba5;
      6'd4 : kconst = 32'h3956c25b; 6'd5 : kconst = 32'h59f111f1; 6'd6 : kconst = 32'h923f82a4; 6'd7 : kconst = 32'hab1c5ed5;
      6'd8 : kconst = 32'hd807aa98; 6'd9 : kconst = 32'h12835b01; 6'd10: kconst = 32'h243185be; 6'd11: kconst = 32'h550c7dc3;
      6'd12: kconst = 32'h72be5d74; 6'd13: kconst = 32'h80deb1fe; 6'd14: kconst = 32'h9bdc06a7; 6'd15: kconst = 32'hc19bf174;
      6'd16: kconst = 32'he49b69c1; 6'd17: kconst = 32'hefbe4786; 6'd18: kconst = 32'h0fc19dc6; 6'd19: kconst = 32'h240ca1cc;
      6'd20: kconst = 32'h2de92c6f; 6'd21: kconst = 32'h4a7484aa; 6'd22: kconst = 32'h5cb0a9dc; 6'd23: kconst = 32'h76f988da;
      6'd24: kconst = 32'h983e5152; 6'd25: kconst = 32'ha831c66d; 6'd26: kconst = 32'hb00327c8; 6'd27: kconst = 32'hbf597fc7;
      6'd28: kconst = 32'hc6e00bf3; 6'd29: kconst = 32'hd5a79147; 6'd30: kconst = 32'h06ca6351; 6'd31: kconst = 32'h14292967;
      6'd32: kconst = 32'h27b70a85; 6'd33: kconst = 32'h2e1b2138; 6'd34: kconst = 32'h4d2c6dfc; 6'd35: kconst = 32'h53380d13;
      6'd36: kconst = 32'h650a7354; 6'd37: kconst = 32'h766a0abb; 6'd38: kconst = 32'h81c2c92e; 6'd39: kconst = 32'h92722c85;
      6'd40: kconst = 32'ha2bfe8a1; 6'd41: kconst = 32'ha81a664b; 6'd42: kconst = 32'hc24b8b70; 6'd43: kconst = 32'hc76c51a3;
      6'd44: kconst = 32'hd192e819; 6'd45: kconst = 32'hd6990624; 6'd46: kconst = 32'hf40e3585; 6'd47: kconst = 32'h106aa070;
      6'd48: kconst = 32'h19a4c116; 6'd49: kconst = 32'h1e376c08; 6'd50: kconst = 32'h2748774c; 6'd51: kconst = 32'h34b0bcb5;
      6'd52: kconst = 32'h391c0cb3; 6'd53: kconst = 32'h4ed8aa4a; 6'd54: kconst = 32'h5b9cca4f; 6'd55: kconst = 32'h682e6ff3;
      6'd56: kconst = 32'h748f82ee; 6'd57: kconst = 32'h78a5636f; 6'd58: kconst = 32'h84c87814; 6'd59: kconst = 32'h8cc70208;
      6'd60: kconst = 32'h90befffa; 6'd61: kconst = 32'ha4506ceb; 6'd62: kconst = 32'hbef9a3f7; default: kconst = 32'hc67178f2;
    endcase
  endfunction

                                                                       
               
                                                                       
  wire wr       = cs & we;
  wire ctrl_wr  = wr & (address == 8'h08);
  wire [15:0] blk_we;
  genvar gi;
  generate for (gi = 0; gi < 16; gi = gi + 1) begin : g_bwe
    assign blk_we[gi] = wr & (address == (8'h10 + gi));
  end endgenerate

                                                                       
                  
                                                                       
  reg          mode;                    
  reg          rdy;
  reg          vld;
  reg          busy;
  reg          hvalid;                                     
  reg [CW-1:0] cnt;
  reg          clr;                                                                 
  reg          initq;                                               
  reg          modeq;                                   

  wire start   = ctrl_wr & (write_data[0] | write_data[1]) & rdy;
  wire initc   = write_data[0];
  wire nmode   = write_data[2];
  wire rnd     = busy & (cnt < NR);                            
  wire add1    = busy & (cnt == ADD1);
  wire add2    = busy & (cnt == ADD1 + 1);
  wire hadd    = add1 | add2;

  always @(posedge clk or negedge reset_n) begin
    if (!reset_n) begin
      mode   <= 1'b1;
      rdy    <= 1'b0;
      vld    <= 1'b0;
      busy   <= 1'b0;
      hvalid <= 1'b0;
      cnt    <= {CW{1'b0}};
      clr    <= 1'b1;
      initq  <= 1'b0;
      modeq  <= 1'b1;
    end else begin
      if (ctrl_wr) mode <= nmode;
      clr <= zero;
      if (start) begin
        initq <= initc;
        modeq <= nmode;
        busy <= 1'b1;
        rdy  <= 1'b0;
        vld  <= 1'b0;
        cnt  <= {CW{1'b0}};
      end else if (busy) begin
        cnt <= cnt + 1'b1;
        if (add2) begin
          busy   <= 1'b0;
          rdy    <= 1'b1;
          vld    <= 1'b1;
          hvalid <= 1'b1;
        end
      end else begin
        rdy <= 1'b1;
      end
    end
  end

                                                                       
                
                                                                       
  wire [15:0] blk_gclk;
  generate for (gi = 0; gi < 16; gi = gi + 1) begin : g_bcg
    sky130_fd_sc_hd__dlclkp_1 u_cg (.CLK(clk), .GATE(blk_we[gi] | clr), .GCLK(blk_gclk[gi]));
  end endgenerate

  wire st_en = start | rnd;
  wire h_en  = hadd;
  wire st_gclk, w_gclk, h_gclk;
  sky130_fd_sc_hd__dlclkp_1 u_cg_st (.CLK(clk), .GATE(st_en), .GCLK(st_gclk));
  sky130_fd_sc_hd__dlclkp_1 u_cg_w  (.CLK(clk), .GATE(st_en), .GCLK(w_gclk));
  sky130_fd_sc_hd__dlclkp_1 u_cg_h  (.CLK(clk), .GATE(h_en),  .GCLK(h_gclk));

                                                                       
                                                                       
                                             
                                                                       
  reg  [511:0] blkv;
  wire [31:0] blk [0:15];
  wire [31:0] bwd = write_data & {32{~clr}};
  generate for (gi = 0; gi < 16; gi = gi + 1) begin : g_blk
    always @(posedge blk_gclk[gi]) blkv[32*gi +: 32] <= bwd;
    assign blk[gi] = blkv[32*gi +: 32];
  end endgenerate

                                                                       
                                                                       
                                                                       
  reg  [127:0] hxv, hyv;
  wire [31:0] hx [0:3];
  wire [31:0] hy [0:3];
  generate for (gi = 0; gi < 4; gi = gi + 1) begin : g_hw
    assign hx[gi] = hxv[32*gi +: 32];
    assign hy[gi] = hyv[32*gi +: 32];
  end endgenerate
  wire [31:0] sa, sb, sc, sd, se, sf, sg, sh;
  wire [31:0] st4 [0:3];
  assign st4[0] = sa; assign st4[1] = sb; assign st4[2] = se; assign st4[3] = sf;

  function [255:0] ivf(input m);
    ivf = m ?
      {32'h6a09e667, 32'hbb67ae85, 32'h3c6ef372, 32'ha54ff53a,
       32'h510e527f, 32'h9b05688c, 32'h1f83d9ab, 32'h5be0cd19} :
      {32'hc1059ed8, 32'h367cd507, 32'h3070dd17, 32'hf70e5939,
       32'hffc00b31, 32'h68581511, 32'h64f98fa7, 32'hbefa4fa4};
  endfunction
  wire [255:0] iv  = ivf(nmode);                                          
  wire [255:0] ivq = ivf(modeq);                                               
  wire [31:0] ivw [0:7];
  wire [31:0] ivqw [0:7];
  generate for (gi = 0; gi < 8; gi = gi + 1) begin : g_iv
    assign ivw[gi]  = iv[255 - 32*gi -: 32];
    assign ivqw[gi] = ivq[255 - 32*gi -: 32];
  end endgenerate
                                                                           
  wire [31:0] hop [0:3];
  assign hop[0] = initq ? (add1 ? ivqw[2] : ivqw[0]) : hy[0];
  assign hop[1] = initq ? (add1 ? ivqw[3] : ivqw[1]) : hy[1];
  assign hop[2] = initq ? (add1 ? ivqw[6] : ivqw[4]) : hy[2];
  assign hop[3] = initq ? (add1 ? ivqw[7] : ivqw[5]) : hy[3];

  generate for (gi = 0; gi < 4; gi = gi + 1) begin : g_h
    wire [31:0] hsum = RIPH ? radd(hop[gi], st4[gi]) : hop[gi] + st4[gi];
    always @(posedge h_gclk) begin
      hxv[32*gi +: 32] <= hsum;
      hyv[32*gi +: 32] <= hx[gi];
    end
  end endgenerate

                                                                       
                     
                                                                       
  wire [511:0] wv;
  wire [31:0] w [0:15];
  wire [31:0] wx [0:15+R];
  generate for (gi = 0; gi < 16; gi = gi + 1) begin : g_wx
    assign w[gi] = wv[32*gi +: 32];
    assign wx[gi] = w[gi];
  end endgenerate
  generate for (gi = 0; gi < R; gi = gi + 1) begin : g_wn
    wire [63:0] c1 = csa(ssig1(wx[14+gi]), wx[9+gi], ssig0(wx[1+gi]));
    wire [63:0] c2 = csa(c1[31:0], c1[63:32], wx[gi]);
    assign wx[16+gi] = RIPW ? radd(c2[31:0], c2[63:32]) : c2[31:0] + c2[63:32];
  end endgenerate
  generate for (gi = 0; gi < 16; gi = gi + 1) begin : g_w
    if (SCANFF) begin : g_s
      sfr32 u_w (.clk(w_gclk), .d(wx[gi + R]), .ld(blk[gi]), .sel(~busy), .q(wv[32*gi +: 32]));
    end else begin : g_n
      ffr32 u_w (.clk(w_gclk), .d(wx[gi + R]), .ld(blk[gi]), .sel(~busy), .q(wv[32*gi +: 32]));
    end
  end endgenerate

                                                                       
           
                                                                       
                                                                    
  wire [31:0] ah [0:R+3];                                                                      
  wire [31:0] eh [0:R+3];
  assign ah[0] = sd; assign ah[1] = sc; assign ah[2] = sb; assign ah[3] = sa;
  assign eh[0] = sh; assign eh[1] = sg; assign eh[2] = sf; assign eh[3] = se;

                                                                
  wire [31:0] v0 = initc ? ivw[0] : hx[0];
  wire [31:0] v1 = initc ? ivw[1] : hx[1];
  wire [31:0] v2 = initc ? ivw[2] : hy[0];
  wire [31:0] v3 = initc ? ivw[3] : hy[1];
  wire [31:0] v4 = initc ? ivw[4] : hx[2];
  wire [31:0] v5 = initc ? ivw[5] : hx[3];
  wire [31:0] v6 = initc ? ivw[6] : hy[2];
  wire [31:0] v7 = initc ? ivw[7] : hy[3];

  generate for (gi = 0; gi < R; gi = gi + 1) begin : g_rnd
                                                                        
                                                                        
    wire [31:0] kw;
    if (KREG && !HKW) begin : g_kq
                                                                        
      wire [5:0] kidx = busy ? ((cnt + 1'b1) * R) + gi : gi;
      reg  [31:0] kq;
      always @(posedge st_gclk) kq <= kconst(kidx[5:0]);
      assign kw = kq;
    end else begin : g_kc
      wire [5:0] kidx = (cnt * R) + gi;
      assign kw = kconst(kidx[5:0]);
    end
    wire [31:0] s1 = bsig1(eh[gi+3]);
    wire [31:0] ch = fch(eh[gi+3], eh[gi+2], eh[gi+1]);
    wire [31:0] s0 = bsig0(ah[gi+3]);
    wire [31:0] mj = fmaj(ah[gi+3], ah[gi+2], ah[gi+1]);
                                                       
    wire [63:0] t1;
    if (HKW) begin : g_hkw
                                                                           
                                                                         
                                                                 
      wire [5:0]  kidx = busy ? ((cnt + 1'b1) * R) + gi : gi;
      wire [31:0] hn = busy ? eh[R + gi] : ((gi == 0) ? v7 : v6);
      wire [31:0] wn = busy ? w[R + gi] : blk[gi];
      wire [63:0] q  = csa(hn, kconst(kidx[5:0]), wn);
      reg  [31:0] hkwq;
      always @(posedge st_gclk) hkwq <= q[31:0] + q[63:32];
      assign t1 = csa(s1, ch, hkwq);
    end else begin : g_t1
      wire [63:0] p0 = csa(eh[gi], kw, w[gi]);
      wire [63:0] u  = csa(s1, ch, p0[31:0]);
      assign t1 = csa(u[31:0], u[63:32], p0[63:32]);
    end
                  
    wire [63:0] e1 = csa(t1[31:0], t1[63:32], ah[gi]);
    assign eh[gi+4] = e1[31:0] + e1[63:32];
                         
    wire [63:0] a1 = csa(t1[31:0], t1[63:32], s0);
    wire [63:0] a2 = csa(a1[31:0], a1[63:32], mj);
    assign ah[gi+4] = a2[31:0] + a2[63:32];
  end endgenerate

                      
  wire [31:0] na = ah[R+3], nb = ah[R+2], nc = ah[R+1], nd = ah[R];
  wire [31:0] ne = eh[R+3], nf = eh[R+2], ng = eh[R+1], nh = eh[R];


  wire sel = ~busy;
  generate if (SCANFF) begin : g_sts
    sfr32 u_a (.clk(st_gclk), .d(na), .ld(v0), .sel(sel), .q(sa));
    sfr32 u_b (.clk(st_gclk), .d(nb), .ld(v1), .sel(sel), .q(sb));
    sfr32 u_c (.clk(st_gclk), .d(nc), .ld(v2), .sel(sel), .q(sc));
    sfr32 u_d (.clk(st_gclk), .d(nd), .ld(v3), .sel(sel), .q(sd));
    sfr32 u_e (.clk(st_gclk), .d(ne), .ld(v4), .sel(sel), .q(se));
    sfr32 u_f (.clk(st_gclk), .d(nf), .ld(v5), .sel(sel), .q(sf));
    sfr32 u_g (.clk(st_gclk), .d(ng), .ld(v6), .sel(sel), .q(sg));
    sfr32 u_h (.clk(st_gclk), .d(nh), .ld(v7), .sel(sel), .q(sh));
  end else begin : g_stn
    ffr32 u_a (.clk(st_gclk), .d(na), .ld(v0), .sel(sel), .q(sa));
    ffr32 u_b (.clk(st_gclk), .d(nb), .ld(v1), .sel(sel), .q(sb));
    ffr32 u_c (.clk(st_gclk), .d(nc), .ld(v2), .sel(sel), .q(sc));
    ffr32 u_d (.clk(st_gclk), .d(nd), .ld(v3), .sel(sel), .q(sd));
    ffr32 u_e (.clk(st_gclk), .d(ne), .ld(v4), .sel(sel), .q(se));
    ffr32 u_f (.clk(st_gclk), .d(nf), .ld(v5), .sel(sel), .q(sf));
    ffr32 u_g (.clk(st_gclk), .d(ng), .ld(v6), .sel(sel), .q(sg));
    ffr32 u_h (.clk(st_gclk), .d(nh), .ld(v7), .sel(sel), .q(sh));
  end endgenerate

                                                                       
              
                                                                       
  sha256_rdmux u_rd (
    .cs(cs), .we(we), .address(address), .mode(mode), .vld(vld), .rdy(rdy),
    .bvalid(~clr), .hvalid(hvalid), .blk(blkv),
    .dig({hy[3], hy[2], hx[3], hx[2], hy[1], hy[0], hx[1], hx[0]}),
    .read_data(read_data));

endmodule

                                                                          
                                                                          
                                                                                       
(* keep_hierarchy *)
module sha256_rdmux #(parameter NB = 8) (
  input  wire          cs, we,
  input  wire [7:0]    address,
  input  wire          mode, vld, rdy, bvalid, hvalid,
  input  wire [511:0]  blk,                  
  input  wire [255:0]  dig,                  
  output wire [31:0]   read_data);
  localparam [31:0] C0 = 32'h73686132, C1 = 32'h2d323536, C2 = 32'h312e3830;
                                                                              
  wire t5, nlo, r1n, r1, a0n;
  wire [2:0] nctl;
  sky130_fd_sc_hd__nor4_1  u_t5  (.A(we), .B(address[7]), .C(address[6]), .D(address[5]), .Y(t5));
  sky130_fd_sc_hd__nor3_1  u_lo  (.A(address[4]), .B(address[2]), .C(address[1]), .Y(nlo));
  sky130_fd_sc_hd__nand4_1 u_r1  (.A(cs), .B(t5), .C(address[3]), .D(nlo), .Y(r1n));
  sky130_fd_sc_hd__inv_1   u_r1i (.A(r1n), .Y(r1));
  sky130_fd_sc_hd__inv_1   u_a0n (.A(address[0]), .Y(a0n));
  sky130_fd_sc_hd__nand3_1 u_c0  (.A(r1), .B(address[0]), .C(rdy), .Y(nctl[0]));
  sky130_fd_sc_hd__nand3_1 u_c1  (.A(r1), .B(address[0]), .C(vld), .Y(nctl[1]));
  sky130_fd_sc_hd__nand3_1 u_c2  (.A(r1), .B(a0n), .C(mode), .Y(nctl[2]));
  wire [767:0] src = {dig, blk};
                                               
                                                                         
                                                                               
                                                                               
  localparam NG = 32 / NB;
  wire [24*NG-1:0] selg;
  wire [NG-1:0] r0g, x10g, n11g, ia0g, ia1g, ebg, edg;
  genvar i, b, g;
  generate for (g = 0; g < NG; g = g + 1) begin : g_dec
    wire [3:0] ia;
    for (i = 0; i < 4; i = i + 1) begin : g_ia
      sky130_fd_sc_hd__inv_1 u_i (.A(address[i]), .Y(ia[i]));
    end
    wire t1, t2;
    sky130_fd_sc_hd__nor4_1  u_t1 (.A(we), .B(address[7]), .C(address[6]), .D(address[5]), .Y(t1));
    sky130_fd_sc_hd__and4_1  u_eb (.A(cs), .B(bvalid), .C(address[4]), .D(t1), .X(ebg[g]));
    sky130_fd_sc_hd__nor4_1  u_t2 (.A(we), .B(address[7]), .C(address[6]), .D(address[4]), .Y(t2));
    sky130_fd_sc_hd__and4_1  u_ed (.A(cs), .B(hvalid), .C(address[5]), .D(t2), .X(edg[g]));
                                                            
    wire t4, r0n, r0, x10;
    sky130_fd_sc_hd__nor3_1  u_t4  (.A(address[4]), .B(address[3]), .C(address[2]), .Y(t4));
    sky130_fd_sc_hd__nand3_1 u_r0  (.A(cs), .B(t1), .C(t4), .Y(r0n));
    sky130_fd_sc_hd__inv_1   u_r0i (.A(r0n), .Y(r0));
    sky130_fd_sc_hd__xor2_1  u_x10 (.A(address[1]), .B(address[0]), .X(x10));
    assign r0g[g] = r0; assign x10g[g] = x10;
    assign ia0g[g] = ia[0]; assign ia1g[g] = ia[1];
    wire [3:0] na, nbk;
    for (i = 0; i < 4; i = i + 1) begin : g_p
      wire l0 = (i & 1) ? address[0] : ia[0];
      wire l1 = (i & 2) ? address[1] : ia[1];
      wire l2 = (i & 1) ? address[2] : ia[2];
      wire l3 = (i & 2) ? address[3] : ia[3];
      sky130_fd_sc_hd__nand2_1 u_na (.A(l1), .B(l0), .Y(na[i]));
      sky130_fd_sc_hd__nand2_1 u_nb (.A(l3), .B(l2), .Y(nbk[i]));
    end
    assign n11g[g] = na[3];
    for (i = 0; i < 16; i = i + 1) begin : g_sb
      sky130_fd_sc_hd__nor2_1 u_s (.A(na[i % 4]), .B(nbk[i / 4]), .Y(selg[24*g + i]));
    end
                                                                          
    for (i = 0; i < 8; i = i + 1) begin : g_sd
      sky130_fd_sc_hd__nor2_1 u_s (.A(na[i % 4]), .B(nbk[i / 4]), .Y(selg[24*g + 16 + i]));
    end
  end endgenerate
  generate for (b = 0; b < 32; b = b + 1) begin : g_b
    wire [23:0] sel = selg[24*(b / NB) +: 24];
    wire [11:0] y;
    wire [2:0]  z;
    wire [1:0]  n;
    for (i = 0; i < 12; i = i + 1) begin : g_y
      sky130_fd_sc_hd__a22oi_1 u_y (.A1(sel[2*i]), .A2(src[32*(2*i) + b]),
                                    .B1(sel[2*i+1]), .B2(src[32*(2*i+1) + b]), .Y(y[i]));
    end
    for (i = 0; i < 3; i = i + 1) begin : g_z
      sky130_fd_sc_hd__nand4_1 u_z (.A(y[4*i]), .B(y[4*i+1]), .C(y[4*i+2]), .D(y[4*i+3]), .Y(z[i]));
    end
                                                        
    sky130_fd_sc_hd__o21ai_1 u_n0 (.A1(z[0]), .A2(z[1]), .B1(ebg[b / NB]), .Y(n[0]));
    sky130_fd_sc_hd__nand2_1 u_n1 (.A(z[2]), .B(edg[b / NB]), .Y(n[1]));
                                                                            
    localparam [2:0] CP = {C2[b], C1[b], C0[b]};
    wire ncst;
    if (CP == 3'b001) begin : g_k1
      sky130_fd_sc_hd__nand3_1 u_k (.A(r0g[b / NB]), .B(ia1g[b / NB]), .C(ia0g[b / NB]), .Y(ncst));
    end else if (CP == 3'b010) begin : g_k2
      sky130_fd_sc_hd__nand3_1 u_k (.A(r0g[b / NB]), .B(ia1g[b / NB]), .C(address[0]), .Y(ncst));
    end else if (CP == 3'b100) begin : g_k4
      sky130_fd_sc_hd__nand3_1 u_k (.A(r0g[b / NB]), .B(address[1]), .C(ia0g[b / NB]), .Y(ncst));
    end else if (CP == 3'b011) begin : g_k3
      sky130_fd_sc_hd__nand2_1 u_k (.A(r0g[b / NB]), .B(ia1g[b / NB]), .Y(ncst));
    end else if (CP == 3'b101) begin : g_k5
      sky130_fd_sc_hd__nand2_1 u_k (.A(r0g[b / NB]), .B(ia0g[b / NB]), .Y(ncst));
    end else if (CP == 3'b110) begin : g_k6
      sky130_fd_sc_hd__nand2_1 u_k (.A(r0g[b / NB]), .B(x10g[b / NB]), .Y(ncst));
    end else if (CP == 3'b111) begin : g_k7
      sky130_fd_sc_hd__nand2_1 u_k (.A(r0g[b / NB]), .B(n11g[b / NB]), .Y(ncst));
    end
    if (b < 3 && CP != 3'b000) begin : g_ck
      sky130_fd_sc_hd__nand4_1 u_o (.A(n[0]), .B(n[1]), .C(ncst), .D(nctl[b]), .Y(read_data[b]));
    end else if (b < 3) begin : g_c
      sky130_fd_sc_hd__nand3_1 u_o (.A(n[0]), .B(n[1]), .C(nctl[b]), .Y(read_data[b]));
    end else if (CP != 3'b000) begin : g_k
      sky130_fd_sc_hd__nand3_1 u_o (.A(n[0]), .B(n[1]), .C(ncst), .Y(read_data[b]));
    end else begin : g_n
      sky130_fd_sc_hd__nand2_1 u_o (.A(n[0]), .B(n[1]), .Y(read_data[b]));
    end
  end endgenerate
endmodule

                                                           
module sfr32(input wire clk, input wire [31:0] d, input wire [31:0] ld,
             input wire sel, output wire [31:0] q);
  genvar i;
  generate for (i = 0; i < 32; i = i + 1) begin : g
    sky130_fd_sc_hd__sdfxtp_1 u_ff (.CLK(clk), .D(d[i]), .SCD(ld[i]), .SCE(sel), .Q(q[i]));
  end endgenerate
endmodule

                                           
module ffr32(input wire clk, input wire [31:0] d, input wire [31:0] ld,
             input wire sel, output reg [31:0] q);
  always @(posedge clk) q <= sel ? ld : d;
endmodule
`default_nettype wire
