                                                                      
                                                                     
                                                                   

module ocs_audio_ch #(parameter MOD = 1) (
  input             clk,
  input             rst_n,
                                              
  input             ext_wr,
  input       [1:0] w,
  input       [3:0] sel,
  input      [31:0] wdat,
                                               
  input             mod_wr,
  input             mod_per,
  input      [15:0] mod_dat,
                  
  input             dma_ena,
  input             is_mod,
  input       [1:0] mod_ab,                                                
  input             line_start,
  input             pulse_color,
                                                                           
  input             dma_done,
  input      [15:0] h,
  input      [30:0] inc_addr,
  output     [30:0] dma_addr,
  output reg        dma_req,
  output reg        irq,
  output reg        du,
  output reg        ew,
  output     [15:0] data,
  output      [7:0] sample,
  output      [5:0] volume
);

  reg  [1:0] state;                                        
  reg  [1:0] avail;
  reg [31:1] location;
  reg [15:0] length;
  wire [15:0] period;
  reg  [5:0] vol_n;                                                       
  reg [15:0] data2;
  reg [15:0] wc;                                     
  reg        lp;                                  
  wire [15:0] pl;                              

  wire st_idle = ~state[0] & ~state[1];
  wire st_dir  = state[0];
  wire st_dma  = state[1];

                                                                            
  wire modw    = mod_wr & ~ext_wr;
  wire wr_any  = ext_wr | mod_wr;
  wire w0      = ext_wr & (w == 2'd0);
  wire w1      = ext_wr & (w == 2'd1);
  wire w2      = ext_wr & (w == 2'd2);

                                                                        
  wire refill  = line_start & ~avail[1];
  wire g2a = st_idle & ~dma_ena & w2 & (sel[0] | sel[1]);
  wire g2b = (st_dir & dma_ena) | (st_dma & ~dma_ena);
  wire g2c = st_idle & dma_ena & line_start & (|length);
  wire g2d = st_dma & dma_ena & refill;
  wire g2e = st_dma & dma_ena & ~refill & dma_done;
  wire load = g2a | g2c;

                                                                        
  wire active = ~st_idle & pulse_color;
  wire pl_le1, wc_hz;                                       
  ocs_nz15 u_plz (.a(pl[15:1]), .z(pl_le1));
  ocs_nz15 u_wcz (.a(wc[15:1]), .z(wc_hz));
  wire expire = active & pl_le1;
                                                                           
                                                       
  wire wc_z   = wc_hz & ~wc[0];
  wire wc_1   = wc_hz & wc[0];
  wire ll_le1 = wc_z;
  wire ll_le2 = wc_z | (wc_1 & ~lp);
  wire endb   = expire & (is_mod ? ll_le2 : ll_le1);
  wire t6     = expire & (|avail) & (is_mod | lp);
  wire dec    = is_mod | ~lp;                                  

                                                                                
  wire dcap   = dma_done & ~wr_any;
  wire cap_d  = dcap & ~|avail;
  wire cap_d2 = dcap & |avail;
  wire t6mv   = t6 & avail[1];

                                                                                 
                                                                             
  wire gc_st, gc_av;
                                                                          
                                                                  
  wire st_en;
  ocs_or2 u_sten (.a(endb | g2b | g2c | g2d | g2e | irq | du | expire), .b(g2a), .y(st_en));
  ocs_icg i_st (.CLK(clk), .EN(st_en), .GCLK(gc_st));
  assign gc_av = gc_st;

  always @(posedge gc_st or negedge rst_n)
    if (!rst_n) begin
      state   <= 2'd0;
      dma_req <= 1'b0;
      irq     <= 1'b0;
      du      <= 1'b0;
    end else begin
      if (endb)      state <= 2'd0;
      else if (g2a)  state <= 2'd1;
      else if (g2b)  state <= 2'd0;
      else if (g2c)  state <= 2'd2;
      if (g2c | g2d) dma_req <= 1'b1;
      else if (g2e)  dma_req <= 1'b0;
      irq <= g2c | (endb & st_dir);
      du  <= expire & is_mod;
    end

                                                
  always @(posedge gc_av) begin
    if (t6)        avail <= avail - 2'd1;
    else if (load) avail <= 2'd0;
    else if (g2e)  avail <= avail + 2'd1;
    if (load)                 ew <= 1'b0;
    else if (expire & is_mod) ew <= ~ew;
  end

                                                                                     
                                                                    
  wire rclk;
  ocs_icg2 i_rw (.CLK(clk), .EN(wr_any), .GCLK(rclk));

  wire [3:0] gc_loc;
  wire [1:0] gc_len, gc_per, gc_dat;
  wire       gc_vol, gc_d2, gc_adr, gc_wc, gc_pl, gc_smp;

  ocs_icg i_loc0 (.CLK(rclk), .EN(w0 & sel[0]), .GCLK(gc_loc[0]));
  ocs_icg i_loc1 (.CLK(rclk), .EN(w0 & sel[1]), .GCLK(gc_loc[1]));
  ocs_icg i_loc2 (.CLK(rclk), .EN(w0 & sel[2]), .GCLK(gc_loc[2]));
  ocs_icg i_loc3 (.CLK(rclk), .EN(w0 & sel[3]), .GCLK(gc_loc[3]));
  ocs_icg i_len0 (.CLK(rclk), .EN(w1 & sel[2]), .GCLK(gc_len[0]));
  ocs_icg i_len1 (.CLK(rclk), .EN(w1 & sel[3]), .GCLK(gc_len[1]));
                                                                       
                                                         
  ocs_icg i_per0 (.CLK(rclk), .EN((w1 & sel[0]) | (modw & mod_per)), .GCLK(gc_per[0]));
  ocs_icg i_per1 (.CLK(rclk), .EN((w1 & sel[1]) | (modw & mod_per)), .GCLK(gc_per[1]));
  ocs_icg i_vol  (.CLK(rclk), .EN((w2 & sel[2]) | (modw & ~mod_per)), .GCLK(gc_vol));
                                                            
  wire gc_dm;
  ocs_icg i_dm   (.CLK(clk), .EN(w2 | dcap | t6mv), .GCLK(gc_dm));
  ocs_icg i_dat0 (.CLK(gc_dm), .EN((w2 & sel[0]) | cap_d | t6mv), .GCLK(gc_dat[0]));
  ocs_icg i_dat1 (.CLK(gc_dm), .EN((w2 & sel[1]) | cap_d | t6mv), .GCLK(gc_dat[1]));
  ocs_icg i_d2   (.CLK(gc_dm), .EN(cap_d2), .GCLK(gc_d2));
  ocs_icg2 i_adr (.CLK(clk), .EN(g2c | g2e), .GCLK(gc_adr));
  ocs_icg i_wc   (.CLK(gc_st), .EN(load | (expire & dec)), .GCLK(gc_wc));
  ocs_icg i_pl   (.CLK(clk), .EN(load | active), .GCLK(gc_pl));
  ocs_icg i_smp  (.CLK(gc_st), .EN(expire), .GCLK(gc_smp));

  always @(posedge gc_loc[0] or negedge rst_n) if (!rst_n) location[7:1]   <= 7'd0; else location[7:1]   <= wdat[7:1];
  always @(posedge gc_loc[1] or negedge rst_n) if (!rst_n) location[15:8]  <= 8'd0; else location[15:8]  <= wdat[15:8];
  always @(posedge gc_loc[2] or negedge rst_n) if (!rst_n) location[23:16] <= 8'd0; else location[23:16] <= wdat[23:16];
  always @(posedge gc_loc[3] or negedge rst_n) if (!rst_n) location[31:24] <= 8'd0; else location[31:24] <= wdat[31:24];

  always @(posedge gc_len[0] or negedge rst_n) if (!rst_n) length[7:0]  <= 8'd0; else length[7:0]  <= wdat[23:16];
  always @(posedge gc_len[1] or negedge rst_n) if (!rst_n) length[15:8] <= 8'd0; else length[15:8] <= wdat[31:24];

                                                                       
  if (MOD) begin : g_per
    ocs_sdffr #(8) r_per0 (.CK(gc_per[0]), .RN(rst_n), .SE(ext_wr), .SD(wdat[7:0]),  .D(mod_dat[7:0]),  .Q(period[7:0]));
    ocs_sdffr #(8) r_per1 (.CK(gc_per[1]), .RN(rst_n), .SE(ext_wr), .SD(wdat[15:8]), .D(mod_dat[15:8]), .Q(period[15:8]));
  end else begin : g_per
    reg [15:0] per_q;
    always @(posedge gc_per[0] or negedge rst_n) if (!rst_n) per_q[7:0]  <= 8'd0; else per_q[7:0]  <= wdat[7:0];
    always @(posedge gc_per[1] or negedge rst_n) if (!rst_n) per_q[15:8] <= 8'd0; else per_q[15:8] <= wdat[15:8];
    assign period = per_q;
  end

  always @(posedge gc_vol or negedge rst_n)
    if (!rst_n) vol_n <= 6'h3f;
    else        vol_n <= ~({6{ext_wr}} & (wdat[21:16] | {6{wdat[22]}}));

  wire [15:0] data_fill = cap_d ? h : data2;
  ocs_sdffr #(8) r_dat0 (.CK(gc_dat[0]), .RN(rst_n), .SE(w2 & sel[0]), .SD(wdat[7:0]),  .D(data_fill[7:0]),  .Q(data[7:0]));
  ocs_sdffr #(8) r_dat1 (.CK(gc_dat[1]), .RN(rst_n), .SE(w2 & sel[1]), .SD(wdat[15:8]), .D(data_fill[15:8]), .Q(data[15:8]));

  always @(posedge gc_d2 or negedge rst_n)
    if (!rst_n) data2 <= 16'd0;
    else        data2 <= h;

  ocs_sdff #(31) r_adr (.CK(gc_adr), .SE(g2c), .SD(location), .D(inc_addr), .Q(dma_addr));

                                                                         
                                                                        
  always @(posedge gc_wc)
    wc <= g2a ? 16'd1 : g2c ? length : wc - 16'd1;
  always @(posedge gc_av)
    if (load | expire) lp <= ~load & (lp ^ ~is_mod);

  ocs_sdff #(16) r_pl (.CK(gc_pl), .SE(st_idle | pl_le1), .SD(period), .D(pl - 16'd1), .Q(pl));

  ocs_sdffr #(8) r_smp (.CK(gc_smp), .RN(rst_n), .SE(lp), .SD(data[7:0]), .D(data[15:8]), .Q(sample));

                                                                        
  genvar vi;
  for (vi = 0; vi < 6; vi = vi + 1) begin : g_vol
    sky130_fd_sc_hd__nor3_1 u_v (.A(vol_n[vi]), .B(mod_ab[0]), .C(mod_ab[1]), .Y(volume[vi]));
  end

endmodule

                                                                             
                                                                
(* keep_hierarchy *)
module ocs_nz15 (input [14:0] a, output z);
  assign z = ~|a;
endmodule

(* keep_hierarchy *)
module ocs_or2 (input a, input b, output y);
  assign y = a | b;
endmodule

module ocs_sdff #(parameter W = 8) (input CK, input SE, input [W-1:0] SD, input [W-1:0] D, output [W-1:0] Q);
  genvar i;
  for (i = 0; i < W; i = i + 1) begin : g
    sky130_fd_sc_hd__sdfxtp_1 u_f (.CLK(CK), .D(D[i]), .SCD(SD[i]), .SCE(SE), .Q(Q[i]));
  end
endmodule

module ocs_sdffr #(parameter W = 8) (input CK, input RN, input SE, input [W-1:0] SD, input [W-1:0] D, output [W-1:0] Q);
  genvar i;
  for (i = 0; i < W; i = i + 1) begin : g
    sky130_fd_sc_hd__sdfrtp_1 u_f (.CLK(CK), .RESET_B(RN), .D(D[i]), .SCD(SD[i]), .SCE(SE), .Q(Q[i]));
  end
endmodule

module ocs_icg (input CLK, input EN, output GCLK);
  sky130_fd_sc_hd__dlclkp_1 u_cg (.CLK(CLK), .GATE(EN), .GCLK(GCLK));
endmodule

module ocs_icg2 (input CLK, input EN, output GCLK);
  sky130_fd_sc_hd__dlclkp_2 u_cg (.CLK(CLK), .GATE(EN), .GCLK(GCLK));
endmodule
