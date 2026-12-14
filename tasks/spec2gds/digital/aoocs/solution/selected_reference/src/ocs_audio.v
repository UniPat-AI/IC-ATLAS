                                                      
                                                                          

module ocs_audio (
  input             CLK_I,
  input             reset_n,
  output            CYC_O,
  output            STB_O,
  output            WE_O,
  output     [31:2] ADR_O,
  output      [3:0] SEL_O,
  input      [31:0] master_DAT_I,
  input             ACK_I,
  input             CYC_I,
  input             STB_I,
  input             WE_I,
  input       [8:2] ADR_I,
  input       [3:0] SEL_I,
  input      [31:0] slave_DAT_I,
  output reg        ACK_O,
  input             pulse_color,
  input             line_start,
  input      [10:0] dma_con,
  input      [14:0] adk_con,
  output      [3:0] audio_irq,
  output      [5:0] volume0,
  output      [5:0] volume1,
  output      [5:0] volume2,
  output      [5:0] volume3,
  output      [7:0] sample0,
  output      [7:0] sample1,
  output      [7:0] sample2,
  output      [7:0] sample3
);

                                                                         
                                       
  wire sel_one;
  sky130_fd_sc_hd__and2b_1 u_we  (.A_N(reset_n), .B(reset_n), .X(WE_O));
  sky130_fd_sc_hd__or2b_1  u_sel (.A(reset_n), .B_N(reset_n), .X(sel_one));
  assign SEL_O = {4{sel_one}};

                                                                                  
  wire       req    = CYC_I & STB_I;
  wire       sw     = req & WE_I;
  wire       rd     = req & ~WE_I;
  wire       w_ok   = ~(ADR_I[3] & ADR_I[2]);
  wire [1:0] w      = ADR_I[3:2];
  wire [3:0] ext_wr;
  assign ext_wr[0] = sw & w_ok & (ADR_I[8:4] == 5'h0A);
  assign ext_wr[1] = sw & w_ok & (ADR_I[8:4] == 5'h0B);
  assign ext_wr[2] = sw & w_ok & (ADR_I[8:4] == 5'h0C);
  assign ext_wr[3] = sw & w_ok & (ADR_I[8:4] == 5'h0D);

                                                                
  wire gc_bus;
  reg  cyc;
  wire [3:0] dma_req;
  ocs_icg i_bus (.CLK(CLK_I), .EN(ACK_O | req | (cyc ? ACK_I : (|dma_req))), .GCLK(gc_bus));

  always @(posedge gc_bus or negedge reset_n)
    if (!reset_n) ACK_O <= 1'b0;
    else          ACK_O <= ~ACK_O & ((|ext_wr) | rd);

                                                                                            
  wire [3:0] dma_ena = {4{dma_con[9]}} & dma_con[3:0];
  wire [3:0] is_mod  = adk_con[3:0] | adk_con[7:4];

                                                                                 
  wire [3:0]  gnt;
  assign gnt[0] = dma_req[0];
  assign gnt[1] = ~dma_req[0] & dma_req[1];
  assign gnt[2] = ~dma_req[0] & ~dma_req[1] & dma_req[2];
  assign gnt[3] = ~dma_req[0] & ~dma_req[1] & ~dma_req[2];

  wire [30:0] addr0, addr1, addr2, addr3;                          
                                                                      
                                          
  wire [30:0] cur_addr = ({31{gnt[0]}} & addr0) |
                         ({31{gnt[1]}} & addr1) |
                         ({31{gnt[2]}} & addr2) |
                         ({31{gnt[3] & dma_req[3]}} & addr3);
  assign ADR_O = cur_addr[30:1];
  wire [30:0] inc_addr = cur_addr + 31'd1;
                                                                            
                                                                         
  wire [15:0] h;
  wire        hsel_n = ~cur_addr[0];
  genvar hi;
  for (hi = 0; hi < 16; hi = hi + 1) begin : g_h
    sky130_fd_sc_hd__o221a_1 u_h (.A1(master_DAT_I[hi]), .A2(hsel_n), .B1(master_DAT_I[hi+16]), .B2(cur_addr[0]),
                                  .C1(ACK_I), .X(h[hi]));
  end

  always @(posedge gc_bus or negedge reset_n)
    if (!reset_n) cyc <= 1'b0;
    else          cyc <= cyc ? ~ACK_I : (|dma_req);
  assign CYC_O = cyc;
  assign STB_O = cyc;

                                                                              
  wire [15:0] data0, data1, data2, data3;
  wire [3:0]  du, ew;

                                                     
  wire [3:1] mod_wr  = is_mod[2:0] & du[2:0];
  wire [3:1] mod_per = adk_con[6:4] & (~adk_con[2:0] | ~ew[2:0]);

  ocs_audio_ch #(.MOD(0)) ch0 (
    .clk(CLK_I), .rst_n(reset_n),
    .ext_wr(ext_wr[0]), .w(w), .sel(SEL_I), .wdat(slave_DAT_I),
    .mod_wr(1'b0), .mod_per(1'b0), .mod_dat(16'd0),
    .dma_ena(dma_ena[0]), .is_mod(is_mod[0]), .mod_ab({adk_con[4], adk_con[0]}),
    .line_start(line_start), .pulse_color(pulse_color),
    .dma_done(gnt[0] & ACK_I), .h(h), .inc_addr(inc_addr),
    .dma_addr(addr0), .dma_req(dma_req[0]), .irq(audio_irq[0]),
    .du(du[0]), .ew(ew[0]), .data(data0), .sample(sample0), .volume(volume0));

  ocs_audio_ch ch1 (
    .clk(CLK_I), .rst_n(reset_n),
    .ext_wr(ext_wr[1]), .w(w), .sel(SEL_I), .wdat(slave_DAT_I),
    .mod_wr(mod_wr[1]), .mod_per(mod_per[1]), .mod_dat(data0),
    .dma_ena(dma_ena[1]), .is_mod(is_mod[1]), .mod_ab({adk_con[5], adk_con[1]}),
    .line_start(line_start), .pulse_color(pulse_color),
    .dma_done(gnt[1] & ACK_I), .h(h), .inc_addr(inc_addr),
    .dma_addr(addr1), .dma_req(dma_req[1]), .irq(audio_irq[1]),
    .du(du[1]), .ew(ew[1]), .data(data1), .sample(sample1), .volume(volume1));

  ocs_audio_ch ch2 (
    .clk(CLK_I), .rst_n(reset_n),
    .ext_wr(ext_wr[2]), .w(w), .sel(SEL_I), .wdat(slave_DAT_I),
    .mod_wr(mod_wr[2]), .mod_per(mod_per[2]), .mod_dat(data1),
    .dma_ena(dma_ena[2]), .is_mod(is_mod[2]), .mod_ab({adk_con[6], adk_con[2]}),
    .line_start(line_start), .pulse_color(pulse_color),
    .dma_done(gnt[2] & ACK_I), .h(h), .inc_addr(inc_addr),
    .dma_addr(addr2), .dma_req(dma_req[2]), .irq(audio_irq[2]),
    .du(du[2]), .ew(ew[2]), .data(data2), .sample(sample2), .volume(volume2));

  ocs_audio_ch ch3 (
    .clk(CLK_I), .rst_n(reset_n),
    .ext_wr(ext_wr[3]), .w(w), .sel(SEL_I), .wdat(slave_DAT_I),
    .mod_wr(mod_wr[3]), .mod_per(mod_per[3]), .mod_dat(data2),
    .dma_ena(dma_ena[3]), .is_mod(is_mod[3]), .mod_ab({adk_con[7], adk_con[3]}),
    .line_start(line_start), .pulse_color(pulse_color),
    .dma_done(gnt[3] & ACK_I), .h(h), .inc_addr(inc_addr),
    .dma_addr(addr3), .dma_req(dma_req[3]), .irq(audio_irq[3]),
    .du(du[3]), .ew(ew[3]), .data(data3), .sample(sample3), .volume(volume3));

endmodule
