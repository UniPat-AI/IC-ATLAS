                                                                        
                                                             
  
                                                                      
                                                                         
                                                                      
           
  
                                                                      
                                                                           
                                                                           
                                                                       
                                                                     
                                                                      
                                                                       
                                                                    
                                                                      
                                                     
  
                                
                                                                        
                                                                      
                                                           
  
                           
                                                                          
                                                                 
                                                                      
                                                                         
                                                                
                                                     
  
                                                                
                                   
                                                                       
                                                                        
                                                                       
                                                                
                                                                        
                                                                        
                                                                      
                                                             
  
                                                                         
                                                                
                                                                        

`timescale 1ns/1ps
`default_nettype wire                                                           

module reference_tb;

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
  reg               loopback = 1'b0;
  wire              rxd = loopback ? txd : rxd_drv;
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
    reg [8*32:1] group_id;
    begin
      case (what)
        "A_reset_state", "A_reset_holds", "A_after_reset": group_id = "F01_reset";
        "B_tx": group_id = "F02_transmit";
        "C_tx_p1", "C_tx_p3": group_id = "F03_transmit_prescale";
        "D_tx_b2b": group_id = "F04_transmit_back_to_back";
        "E_rx": group_id = "F05_receive";
        "F_rx_p1", "F_rx_p3": group_id = "F06_receive_prescale";
        "G_rx_b2b": group_id = "F07_receive_back_to_back";
        "H_rx_overrun": group_id = "F08_receive_overrun";
        "I_rx_frame_err": group_id = "F09_framing_error";
        "J_rx_false_start", "J_rx_resync": group_id = "F10_false_start_resync";
        "K_loopback": group_id = "F11_loopback";
        "L_tx_idle": group_id = "F12_idle";
        "M_perf_quiesce": group_id = "F13_measurement_completion";
        default: group_id = "UNKNOWN";
      endcase
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s:%0d\",\"passed\":%0s}",
               group_id, what, id, (got_v === exp_v) ? "true" : "false");
      total = total + 1;
      if (got_v !== exp_v) begin
        errors = errors + 1;
        $display("FAIL %0s #%0d: got %h expected %h  @%0t cyc=%0d",
                 what, id, got_v, exp_v, $time, cycle);
      end
    end
  endtask

  task set_prescale(input integer v);
    begin
      @(negedge clk);
      wait (tx_busy === 1'b0 && rx_busy === 1'b0);
      @(negedge clk);
      P        = v;
      prescale = v[15:0];
      repeat (8*v) @(negedge clk);
    end
  endtask

  task do_reset;
    begin
      @(negedge clk);
      s_axis_tvalid = 1'b0;
      m_axis_tready = 1'b0;
      rxd_drv       = 1'b1;
      loopback      = 1'b0;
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

                                                                      
  task rx_take(input [8*24:1] what, input integer id, input [7:0] b);
    begin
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
      rx_take(what, id, b);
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
                                                                   
    s_axis_tvalid = 1'b1;
    s_axis_tdata  = 8'h5A;
    rxd_drv       = 1'b0;
    repeat (4) @(negedge clk);
    chk("A_reset_holds", 0, txd,           1'b1);
    chk("A_reset_holds", 1, s_axis_tready, 1'b0);
    chk("A_reset_holds", 2, rx_busy,       1'b0);
    chk("A_reset_holds", 3, m_axis_tvalid, 1'b0);
    @(negedge clk);
    s_axis_tvalid = 1'b0;
    rxd_drv       = 1'b1;
    repeat (2) @(negedge clk);
    rst = 1'b0;                                       
    repeat (2) @(negedge clk);                                   
    chk("A_after_reset", 0, s_axis_tready, 1'b1);
    chk("A_after_reset", 1, txd,           1'b1);
    chk("A_after_reset", 2, tx_busy,       1'b0);
    chk("A_after_reset", 3, m_axis_tvalid, 1'b0);

                                                                      
    set_prescale(2);
    tx_one("B_tx", 0, 8'h00);
    tx_one("B_tx", 1, 8'hFF);
    tx_one("B_tx", 2, 8'h55);
    tx_one("B_tx", 3, 8'hAA);
    tx_one("B_tx", 4, 8'h01);
    tx_one("B_tx", 5, 8'h80);
    tx_one("B_tx", 6, 8'h3C);
    tx_one("B_tx", 7, 8'hA5);
    tx_one("B_tx", 8, 8'h69);
    tx_one("B_tx", 9, 8'hE7);

                                                                      
    set_prescale(1);
    tx_one("C_tx_p1", 0, 8'h96);
    tx_one("C_tx_p1", 1, 8'h0F);
    set_prescale(3);
    tx_one("C_tx_p3", 0, 8'h7E);
    tx_one("C_tx_p3", 1, 8'hC3);
    set_prescale(2);

                                                                      
                                                                      
                                                    
    axis_send(8'h12);
    @(negedge clk);
    s_axis_tdata  = 8'h34;
    s_axis_tvalid = 1'b1;                                                  
    tx_find_start;
    tx_sample("D_tx_b2b", 0, 8'h12, 0);                                     
                                                                       
                                                    
    tx_find_start;
    s_axis_tvalid = 1'b0;
    tx_sample("D_tx_b2b", 1, 8'h34, 1);

                                                                      
    rx_one("E_rx", 0, 8'h00);
    rx_one("E_rx", 1, 8'hFF);
    rx_one("E_rx", 2, 8'h55);
    rx_one("E_rx", 3, 8'hAA);
    rx_one("E_rx", 4, 8'h01);
    rx_one("E_rx", 5, 8'h80);
    rx_one("E_rx", 6, 8'h5A);
    rx_one("E_rx", 7, 8'hB4);
    rx_one("E_rx", 8, 8'h71);
    rx_one("E_rx", 9, 8'h8E);

    //==== F. receive at other prescale values =======================
    set_prescale(1);
    rx_one("F_rx_p1", 0, 8'h39);
    rx_one("F_rx_p1", 1, 8'hF0);
    set_prescale(3);
    rx_one("F_rx_p3", 0, 8'h81);
    rx_one("F_rx_p3", 1, 8'h6C);
    set_prescale(2);

                                                                      
    ovr0 = ovr_pulses;
    frm0 = frm_pulses;
    @(negedge clk);
    collect_rx = 1'b1;
    rx_pop_count = 0;
    m_axis_tready = 1'b1;
    rx_drive(8'h4D, 1'b1);
    m_axis_tready = 1'b1;                                    
    rx_drive(8'hB2, 1'b1);
    @(negedge clk);
    m_axis_tready = 1'b0;
    collect_rx = 1'b0;
    chk("G_rx_b2b", 0, rx_pop_count, 2);
    chk("G_rx_b2b", 4, rx_popped[0], 8'h4D);
    chk("G_rx_b2b", 5, rx_popped[1], 8'hB2);
    chk("G_rx_b2b", 1, frm_pulses - frm0, 0);
    chk("G_rx_b2b", 2, ovr_pulses - ovr0, 0);
                                                                      
                                    
    chk("G_rx_b2b", 3, m_axis_tvalid, 1'b0);

                                                                      
    do_reset;
    set_prescale(2);
    ovr0 = ovr_pulses;
    @(negedge clk);
    rx_drive(8'h3A, 1'b1);                                         
    #(2*P*CLK);
    chk("H_rx_overrun", 0, m_axis_tvalid,       1'b1);
    chk("H_rx_overrun", 1, m_axis_tdata,        8'h3A);
    chk("H_rx_overrun", 2, ovr_pulses - ovr0,   0);
    rx_drive(8'hC5, 1'b1);                                             
    #(2*P*CLK);
    chk("H_rx_overrun", 3, ovr_pulses - ovr0,   1);
    chk("H_rx_overrun", 4, m_axis_tvalid,       1'b1);
    chk("H_rx_overrun", 5, m_axis_tdata,        8'hC5);
    m_axis_tready = 1'b1;
    @(posedge clk);
    @(negedge clk);
    m_axis_tready = 1'b0;
    chk("H_rx_overrun", 6, m_axis_tvalid,       1'b0);

                                                                      
    do_reset;
    set_prescale(2);
    frm0 = frm_pulses;
    tv0  = tv_rises;
    @(negedge clk);
    rx_drive(8'h6D, 1'b0);                                        
    chk("I_rx_frame_err", 0, frm_pulses - frm0, 1);
    chk("I_rx_frame_err", 1, tv_rises - tv0,    0);
    chk("I_rx_frame_err", 2, m_axis_tvalid,     1'b0);
                                                                         
                                                                     
    do_reset;
    set_prescale(2);

                                                                      
    frm0 = frm_pulses;
    ovr0 = ovr_pulses;
    tv0  = tv_rises;
    @(negedge clk);
    rxd_drv = 1'b0;
    #(2*CLK);                                                         
    rxd_drv = 1'b1;
    #(12*8*P*CLK);
    chk("J_rx_false_start", 0, tv_rises - tv0,    0);
    chk("J_rx_false_start", 1, frm_pulses - frm0, 0);
    chk("J_rx_false_start", 2, ovr_pulses - ovr0, 0);
    chk("J_rx_false_start", 3, rx_busy,           1'b0);
                                                     
    rx_one("J_rx_resync", 0, 8'h2D);

                                                                      
    do_reset;
    set_prescale(2);
    for (i = 0; i < 3; i = i + 1) begin
      @(negedge clk);
      loopback = 1'b1;
      case (i)
        0: got = 8'h47;
        1: got = 8'h9C;
        default: got = 8'hF1;
      endcase
      axis_send(got);
      n = 0;
      while (m_axis_tvalid !== 1'b1 && n < 16*8*P) begin
        @(negedge clk);
        n = n + 1;
      end
      chk("K_loopback", i*10 + 0, m_axis_tvalid,    1'b1);
      chk("K_loopback", i*10 + 1, m_axis_tdata,     got);
      chk("K_loopback", i*10 + 2, rx_frame_error,   1'b0);
      m_axis_tready = 1'b1;
      @(posedge clk);
      @(negedge clk);
      m_axis_tready = 1'b0;
      loopback = 1'b0;
    end

                                                                      
    @(negedge clk);
    s_axis_tvalid = 1'b0;
    #(3*8*P*CLK);                                                         
    chk("L_tx_idle", 0, s_axis_tready, 1'b1);
    #(20*CLK);
    chk("L_tx_idle", 1, txd,           1'b1);
    chk("L_tx_idle", 2, s_axis_tready, 1'b1);
    chk("L_tx_idle", 3, tx_busy,       1'b0);
    chk("L_tx_idle", 4, rx_busy,       1'b0);
    chk("L_tx_idle", 5, m_axis_tvalid, 1'b0);

                                                                      
    set_prescale(2);
    for (i = 0; i < 8; i = i + 1) begin
      axis_send(8'h5A + i[7:0]);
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
    chk("M_perf_quiesce", 0, tx_busy, 1'b0);
    chk("M_perf_quiesce", 1, txd,     1'b1);

                                                                      
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", total, total - errors);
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
    #4000000;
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

                                                                        
                     
                                                                        
