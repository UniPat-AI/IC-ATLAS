                                                                        
                                                          
  
                  
                                                                      
                                                                     
                                                                          
                                                                          
                                                                    
                                                                          
                                                    
  
                                                                        
                                                                         
                                                                    
                                                                       
                                                                       
                            
  
                                                                        
                                                    
                                                                         
                                                           
                                                                   
                                                                       
                                         
                                                                       
                                                                       
                                                                       
               
                                                                  
                                                                          
  
                                
                                                                        
                                                                      
                                                                       
                                                                          
                                                           
  
                                                                    
                      
                                                                       
                                                                          
                                                                          
                                                                       
                                                                           
                                                                         
                                                                       
                                                                          
                                                                          
                                                                
                                     
  
                                  
                                                                   
                  
  
                                                                         
                                                                
                                                                        

`timescale 1ns/1ps
`default_nettype wire

module smoke_tb;

  localparam integer CLK = 10;                           

                                                                        
  reg         clk           = 1'b0;
  reg         rst           = 1'b1;
  reg  [7:0]  data_in       = 8'h00;
  reg         data_in_valid = 1'b0;
  wire [31:0] crc_out;

  lfsr_crc dut (
    .clk           (clk),
    .rst           (rst),
    .data_in       (data_in),
    .data_in_valid (data_in_valid),
    .crc_out       (crc_out)
  );

  always #(CLK/2) clk = ~clk;

                                                                        
  integer cycle           = 0;                                   
  integer total           = 0;
  integer errors          = 0;
  integer total_op_cycles = 0;
  integer op_count        = 0;

  integer accept_cycle    = 0;                                                
  integer i, si;
  integer m_first, m_last, m_acc;
  reg [31:0] snap;
  reg [8*16-1:0] sbuf;                                                         

  always @(posedge clk) cycle <= cycle + 1;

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

                                                                          
                                                  
  task check_reset_edges;
    integer saved_op_count, saved_op_cycles;
    begin
      saved_op_count = op_count;
      saved_op_cycles = total_op_cycles;
      @(negedge clk);
      rst = 1'b1;
      data_in_valid = 1'b1;
      data_in = 8'hAA;
      @(negedge clk);
      chk("N_reset_edge", 0, crc_out, 32'h00000000);
      rst = 1'b0;
      data_in = 8'h61;
      @(negedge clk);
      chk("N_first_accept", 0, crc_out, 32'he8b7be43);
      data_in_valid = 1'b0;
      #1;
      rst = 1'b1;
      #1;
      chk("N_between_edges", 0, crc_out, 32'he8b7be43);
      rst = 1'b0;
      @(negedge clk);
      chk("N_short_pulse", 0, crc_out, 32'he8b7be43);
      op_count = saved_op_count;
      total_op_cycles = saved_op_cycles;
    end
  endtask

  task do_reset;
    begin
      @(negedge clk);
      data_in_valid = 1'b0;
      data_in       = 8'h00;
      rst           = 1'b1;
      repeat (2) @(negedge clk);
      rst           = 1'b0;
      @(negedge clk);
    end
  endtask

                                                                          
                                                                            
                                                                      
                            
  task beat(input [7:0] b);
    begin
      @(negedge clk);
      data_in       = b;
      data_in_valid = 1'b1;
      accept_cycle  = cycle + 1;
      @(posedge clk);                                     
      @(negedge clk);
      data_in_valid = 1'b0;
    end
  endtask

                                                                        
                                                                          
  task burst_begin;
    begin
      @(negedge clk);
      data_in_valid = 1'b1;
    end
  endtask

  task burst_byte(input [7:0] b);
    begin
      data_in      = b;
      accept_cycle = cycle + 1;
      @(posedge clk);                                     
      @(negedge clk);
    end
  endtask

  task burst_end;
    begin
      data_in_valid = 1'b0;
      data_in       = 8'h00;
    end
  endtask

                                                            
  task feed_str_burst(input integer nb);
    begin
      burst_begin;
      for (si = nb - 1; si >= 0; si = si - 1) burst_byte(sbuf[8*si +: 8]);
      burst_end;
    end
  endtask

                                                                        
  initial begin : main

                                                                        
                                                                         
                                                                    
                                            
    rst           = 1'b1;
    data_in_valid = 1'b0;
    repeat (4) @(negedge clk);
    chk("A_reset_state", 0, crc_out, 32'h00000000);

                                                                         
                       
    @(negedge clk);
    data_in       = 8'h31;
    data_in_valid = 1'b1;
    repeat (4) @(negedge clk);
    chk("A_reset_dominates", 0, crc_out, 32'h00000000);
    @(negedge clk);
    data_in_valid = 1'b0;
    data_in       = 8'h00;
    @(negedge clk);
    rst           = 1'b0;                          
    @(negedge clk);
    chk("A_after_reset", 0, crc_out, 32'h00000000);
    repeat (4) @(negedge clk);
    chk("A_after_reset", 1, crc_out, 32'h00000000);

                                                                        
                                                                         
                                                                          
                                                                          
                                                                      
                                 
    do_reset;
    sbuf = "123456789";
    feed_str_burst(9);
    chk("B_check_value", 0, crc_out, 32'hcbf43926);

                                                                         
                                                                          
                              
    do_reset;
    for (i = 0; i < 9; i = i + 1) begin
      beat("1" + i[7:0]);
      repeat (2) @(negedge clk);
    end
    chk("B_check_value", 1, crc_out, 32'hcbf43926);

                                                                        
                                                                       
                                                                         
                                                                          
                                                  
    do_reset;
    sbuf = "123456789";
    feed_str_burst(9);
    snap = crc_out;
    chk("C_hold", 0, snap, 32'hcbf43926);
    @(negedge clk);
    data_in       = 8'hFF;                                               
    data_in_valid = 1'b0;
    repeat (6) @(negedge clk);
    chk("C_hold", 1, crc_out, snap);
    @(negedge clk);
    data_in = 8'h5A;
    repeat (6) @(negedge clk);
    chk("C_hold", 2, crc_out, snap);
                                                                
    @(negedge clk);
    data_in       = 8'h26;
    data_in_valid = 1'b1;
    chk("C_latency", 0, crc_out, snap);                       
    accept_cycle  = cycle + 1;
    @(posedge clk);                                       
    @(negedge clk);
    data_in_valid = 1'b0;
    chk("C_latency", 1, (crc_out !== snap) ? 1 : 0, 1);
    chk("C_latency", 2, cycle - accept_cycle, 0);
    snap = crc_out;
    repeat (4) @(negedge clk);
    chk("C_latency", 3, crc_out, snap);                            

                                                                       
                                                                          
                                                                         
                                                                 
                                                                      
                                                           
    do_reset;
    sbuf = "123456789";
    feed_str_burst(9);
    chk("D_fcs_selftest", 0, crc_out, 32'hcbf43926);
    burst_begin;
    burst_byte(8'h26);
    burst_byte(8'h39);
    burst_byte(8'hf4);
    burst_byte(8'hcb);
    burst_end;
    chk("D_fcs_selftest", 1, crc_out, 32'h2144df1c);

                                                                        
                                                                           
                                                                          
                                                                        
                                                                      
                                                                    
    do_reset;
    beat(8'h11);
    chk("E_upstream_block", 0, crc_out, 32'hb8b2cf7f);

    do_reset;
    burst_begin;
    for (i = 0; i < 1024; i = i + 1) burst_byte(i[7:0]);
    burst_end;
    chk("E_upstream_block", 1, crc_out, 32'hb70b4c26);

                                                                       
                                                                          
                                                                   
    do_reset;
    beat(8'h11);
    beat(8'h22);
    @(negedge clk);
    rst = 1'b1;
    @(posedge clk);                                                 
    @(negedge clk);
    rst = 1'b0;
    chk("F_mid_reset", 0, crc_out, 32'h00000000);
    @(negedge clk);
    sbuf = "123456789";
    feed_str_burst(9);
    chk("F_mid_reset", 1, crc_out, 32'hcbf43926);

                                                                        
                                                                         
                                                             
    do_reset;
    m_first = 0;
    m_last  = 0;
    sbuf    = "123456789";
    burst_begin;
    for (i = 8; i >= 0; i = i - 1) begin
      data_in = sbuf[8*i +: 8];
      m_acc   = cycle + 1;
      if (i == 8) m_first = m_acc;
      m_last  = m_acc;
      @(posedge clk);                                     
      @(negedge clk);
      op_count = op_count + 1;
    end
    burst_end;
    total_op_cycles = m_last - m_first + 1;
    chk("M_perf", 0, crc_out,         32'hcbf43926);
    chk("M_perf", 1, op_count,        9);
    chk("M_perf", 2, total_op_cycles, 9);
    repeat (4) @(negedge clk);
    chk("M_perf", 3, crc_out,         32'hcbf43926);

                                                                      
    check_reset_edges;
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
    #400000;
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

                                                                        
                 
                                                                        
