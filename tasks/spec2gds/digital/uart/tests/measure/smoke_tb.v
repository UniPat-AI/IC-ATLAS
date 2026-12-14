//======================================================================
// smoke_tb.v — PUBLIC iteration testbench for the `uart` task.
//
// Both this suite and reference_tb.v participate in functional grading.
// Passing this suite alone is not sufficient. The specification is the contract.
//
// Vector provenance (all public, all from the upstream project at the
// pinned commit, which is MIT-licensed and published on GitHub):
//   * payload bytes 0x00, 0x01, 0x02, 0x03 — the first four bytes of the
//     upstream public cocotb test's `incrementing_payload` generator,
//     tb/uart_tx/test_uart_tx.py:107-108 and
//     tb/uart_rx/test_uart_rx.py:107-108
//     (`bytearray(itertools.islice(itertools.cycle(range(256)), length))`).
//   * prescale = 2 — the default `prescale` of the upstream public
//     behavioural UART endpoint model, tb/uart_ep.py:46 and :112.
//   * bit period = 8 * prescale clock cycles, sampling at 4 * prescale
//     into the bit, LSB first, one start bit, one stop bit — the upstream
//     public endpoint model tb/uart_ep.py:69-86 (source) and :135-160
//     (sink), and README.md:24-30.
// Nothing here is drawn from the graded suite's vector set.
//
// Sampling / driving discipline
//   Every stimulus change and every check happens at a clk NEGEDGE, one
//   half period away from the posedge that updates DUT state. That is
//   what keeps zero-delay gate-level simulation race-free. If you write
//   your own testbench, drive on the negedge too.
//
// Bit-slot sampling of txd
//   The start-bit falling edge is located first; bit slot k (k=0 start,
//   k=1..8 data d0..d7, k=9 stop) is then sampled at t_fall +
//   (8*P*k + 4*P) clock periods + half a period, i.e. at the CENTRE of
//   the slot, on a negedge. Only slot centres are checked.
//
// Metric contract — these four counters are what the scored ruler reads,
// so emit them identically if you replace this file:
//   pass_count / total_count      functional checks passed / attempted
//   total_op_cycles / op_count    one 'op' is ONE BYTE TRANSMITTED. The
//     recorded latency L of an op is the number of clk cycles from the
//     rising edge that accepts the byte on the AXI-Stream input
//     (s_axis_tvalid & s_axis_tready both high) up to and including the
//     edge after which s_axis_tready reads 1 again. Ops are measured in
//     section F ONLY, at prescale = 2 — the graded suite measures its ops
//     at prescale = 2 as well, so for an implementation whose timing is
//     proportional to prescale the two averages agree exactly.
//   The scored performance figure is the effective clock period the
//   delivered layout achieves, not this cycle count: the cycles per byte
//   are fixed by the line protocol and by `prescale`
//   (/app/spec/functional.md §8), so they are reported but not scored.
//
// Usage:
//   RTL:        iverilog -g2012 -o /tmp/rtl.vvp /app/tb/smoke_tb.v /app/src/*.v
//               vvp /tmp/rtl.vvp
//   gate-level: add -DFUNCTIONAL -DUNIT_DELAY='#0' and compile your
//               netlist together with $IC_ATLAS_GLSIM_LIB.
//======================================================================

`timescale 1ns/1ps
`default_nettype wire                                                           

module smoke_tb;

  localparam integer CLK = 10;                           

                                                                        
  reg               clk = 1'b0;
  reg               rst = 1'b1;
  reg  [7:0]        s_axis_tdata = 8'h00;
  reg               s_axis_tvalid = 1'b0;
  wire              s_axis_tready;
  wire [7:0]        m_axis_tdata;
  wire              m_axis_tvalid;
  reg               m_axis_tready = 1'b0;
  wire              txd;
  reg               rxd_drv = 1'b1;
  wire              rxd = rxd_drv;
  wire              tx_busy;
  wire              rx_busy;
  wire              rx_overrun_error;
  wire              rx_frame_error;
  reg  [15:0]       prescale = 16'd2;

  uart dut (
    .clk               (clk),
    .rst               (rst),
    .s_axis_tdata      (s_axis_tdata),
    .s_axis_tvalid     (s_axis_tvalid),
    .s_axis_tready     (s_axis_tready),
    .m_axis_tdata      (m_axis_tdata),
    .m_axis_tvalid     (m_axis_tvalid),
    .m_axis_tready     (m_axis_tready),
    .rxd               (rxd),
    .txd               (txd),
    .tx_busy           (tx_busy),
    .rx_busy           (rx_busy),
    .rx_overrun_error  (rx_overrun_error),
    .rx_frame_error    (rx_frame_error),
    .prescale          (prescale)
  );

  always #(CLK/2) clk = ~clk;

                                                                        
  integer P               = 2;
  integer cycle           = 0;
  integer total           = 0;
  integer errors          = 0;
  integer total_op_cycles = 0;
  integer op_count        = 0;

  integer ovr_pulses      = 0;
  integer frm_pulses      = 0;
  integer tv_rises        = 0;
  reg     tv_d            = 1'b0;
  reg     collect_rx = 1'b0;
  integer rx_pop_count = 0;
  reg [7:0] rx_popped [0:1];

  always @(posedge clk) begin
    if (!rst && collect_rx && m_axis_tvalid === 1'b1 && m_axis_tready === 1'b1) begin
      if (rx_pop_count < 2) rx_popped[rx_pop_count] = m_axis_tdata;
      rx_pop_count = rx_pop_count + 1;
    end
  end

  integer accept_cycle    = 0;
  integer hunt, k, n, ovr0, frm0, tv0, L;
  reg [7:0] got;

  always @(posedge clk) cycle <= cycle + 1;

  always @(negedge clk) begin
    if (rst !== 1'b1) begin
      if (rx_overrun_error === 1'b1) ovr_pulses = ovr_pulses + 1;
      if (rx_frame_error   === 1'b1) frm_pulses = frm_pulses + 1;
    end
    if (m_axis_tvalid === 1'b1 && tv_d !== 1'b1) tv_rises = tv_rises + 1;
    tv_d = m_axis_tvalid;
  end

  task chk(input [8*24:1] what, input integer id,
           input [31:0] got_v, input [31:0] exp_v);
    begin
      total = total + 1;
      if (got_v !== exp_v) begin
        errors = errors + 1;
        $display("FAIL %0s #%0d: got %h expected %h  @%0t cyc=%0d",
                 what, id, got_v, exp_v, $time, cycle);
      end
    end
  endtask

  task do_reset;
    begin
      @(negedge clk);
      s_axis_tvalid = 1'b0;
      m_axis_tready = 1'b0;
      rxd_drv       = 1'b1;
      rst           = 1'b1;
      repeat (4) @(negedge clk);
      rst           = 1'b0;
      repeat (4) @(negedge clk);
    end
  endtask

  task axis_send(input [7:0] b);
    begin
      @(negedge clk);
      s_axis_tdata  = b;
      s_axis_tvalid = 1'b1;
      n = 0;
      while (s_axis_tready !== 1'b1 && n < 4000) begin
        @(negedge clk);
        n = n + 1;
      end
      accept_cycle = cycle + 1;
      @(posedge clk);                                         
      @(negedge clk);
      s_axis_tvalid = 1'b0;
    end
  endtask

  task tx_find_start;
    begin
      hunt = 0;
      while (txd !== 1'b0 && hunt < 24) begin
        @(negedge clk);
        hunt = hunt + 1;
      end
    end
  endtask

  task tx_sample(input [8*24:1] what, input integer id,
                 input [7:0] b, input integer check_idle);
    begin
      #(4*P*CLK);                                            
      chk(what, id*10 + 0, txd,     1'b0);
      chk(what, id*10 + 1, tx_busy, 1'b1);
      for (k = 0; k < 8; k = k + 1) begin
        #(8*P*CLK);
        got[k] = txd;
      end
      #(8*P*CLK);                                           
      chk(what, id*10 + 2, got, b);
      chk(what, id*10 + 3, txd,     1'b1);
      chk(what, id*10 + 4, tx_busy, 1'b1);
      if (check_idle) begin
        #(8*P*CLK);
        chk(what, id*10 + 5, txd,           1'b1);
        chk(what, id*10 + 6, tx_busy,       1'b0);
        chk(what, id*10 + 7, s_axis_tready, 1'b1);
      end
    end
  endtask

  task tx_one(input [8*24:1] what, input integer id, input [7:0] b);
    begin
      axis_send(b);
      tx_find_start;
      tx_sample(what, id, b, 1);
    end
  endtask

  task rx_drive(input [7:0] b, input stop_lvl);
    begin
      rxd_drv = 1'b0;                                
      #(8*P*CLK);
      for (k = 0; k < 8; k = k + 1) begin
        rxd_drv = b[k];                              
        #(8*P*CLK);
      end
      rxd_drv = stop_lvl;
      #(8*P*CLK);
      rxd_drv = 1'b1;
    end
  endtask

  task rx_one(input [8*24:1] what, input integer id, input [7:0] b);
    begin
      ovr0 = ovr_pulses;
      frm0 = frm_pulses;
      @(negedge clk);
      chk(what, id*10 + 3, rx_busy, 1'b0);
      rxd_drv = 1'b0;
      #(4*P*CLK);
      chk(what, id*10 + 4, rx_busy, 1'b1);
      #(4*P*CLK);
      for (k = 0; k < 8; k = k + 1) begin
        rxd_drv = b[k];
        #(8*P*CLK);
      end
      rxd_drv = 1'b1;
      #(8*P*CLK);
      n = 0;
      while (m_axis_tvalid !== 1'b1 && n < 14*8*P) begin
        @(negedge clk);
        n = n + 1;
      end
      chk(what, id*10 + 0, m_axis_tvalid, 1'b1);
      chk(what, id*10 + 1, m_axis_tdata,  b);
      m_axis_tready = 1'b1;
      @(posedge clk);
      @(negedge clk);
      m_axis_tready = 1'b0;
      chk(what, id*10 + 2, m_axis_tvalid, 1'b0);
      chk(what, id*10 + 5, frm_pulses - frm0, 0);
      chk(what, id*10 + 6, ovr_pulses - ovr0, 0);
      #(2*P*CLK);
      chk(what, id*10 + 7, rx_busy, 1'b0);
    end
  endtask

                                                                        
  initial begin : main
    integer i;

                                                                       
    rst = 1'b1;
    repeat (6) @(negedge clk);
    chk("A_reset_state", 0, txd,              1'b1);
    chk("A_reset_state", 1, s_axis_tready,    1'b0);
    chk("A_reset_state", 2, m_axis_tvalid,    1'b0);
    chk("A_reset_state", 3, m_axis_tdata,     8'h00);
    chk("A_reset_state", 4, tx_busy,          1'b0);
    chk("A_reset_state", 5, rx_busy,          1'b0);
    chk("A_reset_state", 6, rx_overrun_error, 1'b0);
    chk("A_reset_state", 7, rx_frame_error,   1'b0);
    @(negedge clk);
    rst = 1'b0;
    repeat (2) @(negedge clk);                                     
    chk("A_after_reset", 0, s_axis_tready, 1'b1);
    chk("A_after_reset", 1, txd,           1'b1);
    chk("A_after_reset", 2, tx_busy,       1'b0);

                                                                      
    tx_one("B_tx", 0, 8'h00);
    tx_one("B_tx", 1, 8'h01);
    tx_one("B_tx", 2, 8'h02);
    tx_one("B_tx", 3, 8'h03);

                                                                      
    rx_one("C_rx", 0, 8'h00);
    rx_one("C_rx", 1, 8'h01);
    rx_one("C_rx", 2, 8'h02);
    rx_one("C_rx", 3, 8'h03);

                                                                      
    do_reset;
    ovr0 = ovr_pulses;
    @(negedge clk);
    rx_drive(8'h02, 1'b1);                                         
    #(2*P*CLK);
    chk("D_rx_overrun", 0, m_axis_tvalid,     1'b1);
    chk("D_rx_overrun", 1, m_axis_tdata,      8'h02);
    chk("D_rx_overrun", 2, ovr_pulses - ovr0, 0);
    rx_drive(8'h03, 1'b1);                                             
    #(2*P*CLK);
    chk("D_rx_overrun", 3, ovr_pulses - ovr0, 1);
    chk("D_rx_overrun", 4, m_axis_tvalid,     1'b1);
    chk("D_rx_overrun", 5, m_axis_tdata,      8'h03);
    m_axis_tready = 1'b1;
    @(posedge clk);
    @(negedge clk);
    m_axis_tready = 1'b0;
    chk("D_rx_overrun", 6, m_axis_tvalid,     1'b0);

                                                                      
    do_reset;
    frm0 = frm_pulses;
    tv0  = tv_rises;
    @(negedge clk);
    rx_drive(8'h01, 1'b0);                                        
    chk("E_rx_frame_err", 0, frm_pulses - frm0, 1);
    chk("E_rx_frame_err", 1, tv_rises - tv0,    0);
    chk("E_rx_frame_err", 2, m_axis_tvalid,     1'b0);
                                                                       
                                                                           
    do_reset;

                                                                      
    for (i = 0; i < 4; i = i + 1) begin
      axis_send(i[7:0]);                                  
      @(negedge clk);
      n = 0;
      while (s_axis_tready !== 1'b1 && n < 4000) begin
        @(negedge clk);
        n = n + 1;
      end
      L = cycle - accept_cycle;
      total_op_cycles = total_op_cycles + L;
      op_count        = op_count + 1;
    end
    #(4*8*P*CLK);
    chk("F_perf_quiesce", 0, tx_busy, 1'b0);
    chk("F_perf_quiesce", 1, txd,     1'b1);

                                                                      
    @(negedge clk);
    collect_rx = 1'b1;
    rx_pop_count = 0;
    m_axis_tready = 1'b1;
    rx_drive(8'h4D, 1'b1);
    rx_drive(8'hB2, 1'b1);
    @(negedge clk);
    collect_rx = 1'b0;
    m_axis_tready = 1'b0;
    chk("G_rx_b2b", 0, rx_pop_count, 2);
    chk("G_rx_b2b", 1, rx_popped[0], 8'h4D);
    chk("G_rx_b2b", 2, rx_popped[1], 8'hB2);
    chk("G_rx_b2b", 3, m_axis_tvalid, 1'b0);
    $display("IC_ATLAS_METRIC=pass_count=%0d",      total - errors);
    $display("IC_ATLAS_METRIC=total_count=%0d",     total);
    $display("IC_ATLAS_METRIC=errors=%0d",          errors);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d",        (op_count == 0) ? 1 : op_count);
    if (errors == 0) $display("Passed %0d/%0d", total, total);
    else             $display("Failed %0d/%0d", total - errors, total);
    $finish;
  end

  initial begin : watchdog
    #2000000;
    $display("FAIL watchdog: simulation did not finish");
    $display("IC_ATLAS_METRIC=pass_count=%0d",      total - errors);
    $display("IC_ATLAS_METRIC=total_count=%0d",     total);
    $display("IC_ATLAS_METRIC=errors=%0d",          errors + 1);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d",        (op_count == 0) ? 1 : op_count);
    $display("Failed %0d/%0d", total - errors, total);
    $finish;
  end

endmodule

                                                                        
                 
                                                                        
