                                                                        
                                                                 
  
                                                                          
                                                                         
                                                                      
           
  
                                                                      
                                                                           
                                                                           
                                                                       
                                                                    
                                                                      
                                                                    
                                                                         
                                                                          
                                                               
                                                                       
                                                             
                                                                  
                                       
  
                                
                                                                        
                                                                      
                                                           
  
                                                                
                                   
                                                                       
                                                                          
                                                                          
                                                                       
                                                                           
                                                                         
                                                                       
                                                                          
                                                                          
                                                                         
                 
  
                                                                         
                                                                
                                                                        

`timescale 1ns/1ps
`default_nettype wire                                                           

module reference_tb;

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
  integer i, si, n;
  integer m_first, m_last, m_acc;
  reg [31:0] snap, snap2;
  reg [8*72-1:0] sbuf;                                                         

  always @(posedge clk) cycle <= cycle + 1;

                                              
  integer functional_sections = 0;
  integer functional_passed = 0;
  integer functional_total_before = 0;
  integer functional_passed_before = 0;
  reg [8*64:1] functional_group;
  reg functional_section_pass;

  task functional_section_begin(input [8*64:1] group_id);
    begin
      functional_group = group_id;
      functional_total_before = (total);
      functional_passed_before = (total - errors);
    end
  endtask

  task functional_section_end;
    begin
      functional_section_pass = (((total) - functional_total_before) > 0) &&
          (((total) - functional_total_before) == ((total - errors) - functional_passed_before));
      functional_sections = functional_sections + 1;
      if (functional_section_pass === 1'b1) functional_passed = functional_passed + 1;
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"all_assertions\",\"passed\":%0s}", functional_group, (functional_section_pass === 1'b1) ? "true" : "false");
      $display("IC_ATLAS_FUNCTIONAL_SECTION={\"group_id\":\"%0s\",\"assertion_count\":%0d,\"passed_count\":%0d}", functional_group, (total) - functional_total_before, (total - errors) - functional_passed_before);
    end
  endtask
                                            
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

                                                                            
  task feed_str_gapped(input integer nb);
    begin
      for (si = nb - 1; si >= 0; si = si - 1) beat(sbuf[8*si +: 8]);
    end
  endtask

                                         
  task feed_str_burst(input integer nb);
    begin
      burst_begin;
      for (si = nb - 1; si >= 0; si = si - 1) burst_byte(sbuf[8*si +: 8]);
      burst_end;
    end
  endtask

                                                           
  task one_byte(input [8*24:1] what, input integer id,
                input [7:0] b, input [31:0] exp_v);
    begin
      do_reset;
      beat(b);
      chk(what, id, crc_out, exp_v);
    end
  endtask

                                                                        
  initial begin : main

                                                
    functional_section_begin("F01_reset");
                                              
                                                                        
                                                                        
                                         
    rst           = 1'b1;
    data_in_valid = 1'b0;
    repeat (4) @(negedge clk);
    chk("A_reset_state", 0, crc_out, 32'h00000000);
    repeat (3) @(negedge clk);
    chk("A_reset_state", 1, crc_out, 32'h00000000);

                                                                         
                                                     
    @(negedge clk);
    data_in       = 8'h31;
    data_in_valid = 1'b1;
    repeat (4) @(negedge clk);
    chk("A_reset_dominates", 0, crc_out, 32'h00000000);
    @(negedge clk);
    data_in       = 8'hFF;
    repeat (4) @(negedge clk);
    chk("A_reset_dominates", 1, crc_out, 32'h00000000);
    @(negedge clk);
    data_in_valid = 1'b0;
    data_in       = 8'h00;
    @(negedge clk);
    rst           = 1'b0;                          
    @(negedge clk);
    chk("A_after_reset", 0, crc_out, 32'h00000000);
    repeat (5) @(negedge clk);
    chk("A_after_reset", 1, crc_out, 32'h00000000);

                                                                            
                                                                          
                                                           
    beat(8'h61);
    chk("A_first_txn", 0, crc_out, 32'he8b7be43);

                                                
    functional_section_end;
    functional_section_begin("F02_published_prefixes");
                                              
                                                                        
                                                                   
                                                                       
                                                                         
    do_reset;
    chk("B_empty", 0, crc_out, 32'h00000000);                          
    beat(8'h31); chk("B_prefix", 1, crc_out, 32'h83dcefb7);
    beat(8'h32); chk("B_prefix", 2, crc_out, 32'h4f5344cd);
    beat(8'h33); chk("B_prefix", 3, crc_out, 32'h884863d2);
    beat(8'h34); chk("B_prefix", 4, crc_out, 32'h9be3e0a3);
    beat(8'h35); chk("B_prefix", 5, crc_out, 32'hcbf53a1c);
    beat(8'h36); chk("B_prefix", 6, crc_out, 32'h0972d361);
    beat(8'h37); chk("B_prefix", 7, crc_out, 32'h5003699f);
    beat(8'h38); chk("B_prefix", 8, crc_out, 32'h9ae0daaf);
    beat(8'h39); chk("B_check", 9, crc_out, 32'hcbf43926);

                                                
    functional_section_end;
    functional_section_begin("F03_byte_order");
                                              
                                                                        
                                                                       
                                                                          
                          
    one_byte("C_one_byte",  0, 8'h01, 32'ha505df1b);
    one_byte("C_one_byte",  1, 8'h02, 32'h3c0c8ea1);
    one_byte("C_one_byte",  2, 8'h04, 32'hd56f2b94);
    one_byte("C_one_byte",  3, 8'h08, 32'hdcd967bf);
    one_byte("C_one_byte",  4, 8'h10, 32'hcfb5ffe9);
    one_byte("C_one_byte",  5, 8'h20, 32'he96ccf45);
    one_byte("C_one_byte",  6, 8'h40, 32'ha4deae1d);
    one_byte("C_one_byte",  7, 8'h80, 32'h3fba6cad);
    one_byte("C_one_byte",  8, 8'h00, 32'hd202ef8d);
    one_byte("C_one_byte",  9, 8'hff, 32'hff000000);
    one_byte("C_one_byte", 10, 8'h7f, 32'h12b88320);
    one_byte("C_one_byte", 11, 8'h5a, 32'h59bc5767);
    one_byte("C_one_byte", 12, 8'ha5, 32'h74beb8ea);
    one_byte("C_one_byte", 13, 8'h61, 32'he8b7be43);
    one_byte("C_one_byte", 14, 8'h03, 32'h4b0bbe37);
    one_byte("C_one_byte", 15, 8'h0f, 32'h42bdf21c);
    one_byte("C_one_byte", 16, 8'h11, 32'hb8b2cf7f);
    one_byte("C_one_byte", 17, 8'h22, 32'h0762ae69);
    one_byte("C_one_byte", 18, 8'h33, 32'h6dd28e9b);
    one_byte("C_one_byte", 19, 8'h44, 32'ha3b36a04);
    one_byte("C_one_byte", 20, 8'h55, 32'hc9034af6);
    one_byte("C_one_byte", 21, 8'h69, 32'he66c3671);
    one_byte("C_one_byte", 22, 8'h88, 32'h3161e49f);
    one_byte("C_one_byte", 23, 8'h96, 32'hcb6ed9fc);
    one_byte("C_one_byte", 24, 8'hcc, 32'h40d06116);
    one_byte("C_one_byte", 25, 8'hde, 32'hb369105e);
    one_byte("C_one_byte", 26, 8'had, 32'h7a6530d8);
    one_byte("C_one_byte", 27, 8'hbe, 32'hfedb7106);
    one_byte("C_one_byte", 28, 8'hef, 32'he2b71064);

                                                
    functional_section_end;
    functional_section_begin("F04_messages");
                                              
                                                                        
    do_reset;
    sbuf = "abc";
    feed_str_gapped(3);
    chk("D_string", 0, crc_out, 32'h352441c2);

    do_reset;
    sbuf = "message digest";
    feed_str_gapped(14);
    chk("D_string", 1, crc_out, 32'h20159d7f);

    do_reset;
    sbuf = "abcdefghijklmnopqrstuvwxyz";
    feed_str_gapped(26);
    chk("D_string", 2, crc_out, 32'h4c2750bd);

    do_reset;
    sbuf = "The quick brown fox jumps over the lazy dog";
    feed_str_gapped(43);
    chk("D_string", 3, crc_out, 32'h414fa339);

                                                                           
                              
    do_reset;
    sbuf = "The quick brown fox jumps over the lazy cog";
    feed_str_gapped(43);
    chk("D_string", 4, crc_out, 32'h4400b5bc);

    do_reset;
    sbuf = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
    feed_str_gapped(62);
    chk("D_string", 5, crc_out, 32'h2dc86ef1);

    do_reset;
    sbuf = "0123456789";
    feed_str_gapped(10);
    chk("D_string", 6, crc_out, 32'ha684c7c6);

    do_reset;
    sbuf = "Hello, World!";
    feed_str_gapped(13);
    chk("D_string", 7, crc_out, 32'hec4ac3d0);

                                                                     
    do_reset;
    sbuf = "AAAAAAAA";
    feed_str_gapped(8);
    chk("D_string", 8, crc_out, 32'h79b71c0a);

    do_reset;
    sbuf = "aaaaaaaa";
    feed_str_gapped(8);
    chk("D_string", 9, crc_out, 32'hbf848046);

                                
    do_reset;
    beat(8'hde); beat(8'had); beat(8'hbe); beat(8'hef);
    chk("D_bytes", 0, crc_out, 32'h7c9ca35a);

    do_reset;
    for (i = 1; i <= 8; i = i + 1) beat(i[7:0]);
    chk("D_bytes", 1, crc_out, 32'h3fca88c5);

    do_reset;
    beat(8'h5a); beat(8'h5a); beat(8'h5a);
    chk("D_bytes", 2, crc_out, 32'h55807f40);

    do_reset;
    beat(8'hff); beat(8'hff);
    chk("D_bytes", 3, crc_out, 32'hffff0000);

    do_reset;
    beat(8'hff); beat(8'h00); beat(8'hff); beat(8'h00);
    chk("D_bytes", 4, crc_out, 32'h6c65249f);

                                                                     
                                                               
    do_reset;
    sbuf = "abc";
    feed_str_burst(3);
    chk("D_burst", 0, crc_out, 32'h352441c2);

    do_reset;
    sbuf = "message digest";
    feed_str_burst(14);
    chk("D_burst", 1, crc_out, 32'h20159d7f);

    do_reset;
    sbuf = "abcdefghijklmnopqrstuvwxyz";
    feed_str_burst(26);
    chk("D_burst", 2, crc_out, 32'h4c2750bd);

    do_reset;
    sbuf = "The quick brown fox jumps over the lazy dog";
    feed_str_burst(43);
    chk("D_burst", 3, crc_out, 32'h414fa339);

                                                
    functional_section_end;
    functional_section_begin("F05_valid_hold");
                                              
                                                                         
    do_reset;
    sbuf = "abc";
    feed_str_gapped(3);
    snap = crc_out;
    chk("E_hold", 0, snap, 32'h352441c2);
    @(negedge clk);
    data_in       = 8'hFF;                                                
    data_in_valid = 1'b0;
    repeat (5) @(negedge clk);
    chk("E_hold", 1, crc_out, snap);
    @(negedge clk);
    data_in = 8'h00;
    repeat (5) @(negedge clk);
    chk("E_hold", 2, crc_out, snap);
    @(negedge clk);
    data_in = 8'h5A;
    repeat (11) @(negedge clk);
    chk("E_hold", 3, crc_out, snap);
                                                                         
                                                                        
                                                               
    beat(8'h64);                                
    chk("E_resume", 0, crc_out, 32'hed82cd11);            

                                                
    functional_section_end;
    functional_section_begin("F06_registered_latency");
                                              
                                                                         
                                                                          
                                                                       
                                                                     
               
    do_reset;
    beat(8'h31);
    chk("F_latency", 0, crc_out, 32'h83dcefb7);
    @(negedge clk);
    data_in       = 8'h32;
    data_in_valid = 1'b1;                                             
    chk("F_latency", 1, crc_out, 32'h83dcefb7);
    accept_cycle  = cycle + 1;
    @(posedge clk);                                         
    @(negedge clk);
    data_in_valid = 1'b0;
    chk("F_latency", 2, crc_out, 32'h4f5344cd);
                                                                            
                                                                          
    chk("F_latency", 3, cycle - accept_cycle, 0);
                                          
    repeat (4) @(negedge clk);
    chk("F_latency", 4, crc_out, 32'h4f5344cd);
                                                                         
                                                                          
                                                                        
    @(negedge clk);
    data_in       = 8'hAA;                                       
    data_in_valid = 1'b0;
    chk("F_only_valid_edge", 0, crc_out, 32'h4f5344cd);
    @(negedge clk);
    data_in       = 8'h33;                                            
    data_in_valid = 1'b1;
    @(posedge clk);
    @(negedge clk);
    data_in_valid = 1'b0;
    chk("F_only_valid_edge", 1, crc_out, 32'h884863d2);           

                                                
    functional_section_end;
    functional_section_begin("F07_gaps");
                                              
                                                                        
                                                                       
                              
    do_reset;
    sbuf = "123456789";
    feed_str_burst(9);
    chk("G_gap", 0, crc_out, 32'hcbf43926);

    do_reset;
    for (si = 0; si < 9; si = si + 1) begin
      beat("1" + si[7:0]);
      repeat (3) @(negedge clk);
    end
    chk("G_gap", 1, crc_out, 32'hcbf43926);

    do_reset;
    for (si = 0; si < 9; si = si + 1) begin
      beat("1" + si[7:0]);
      repeat (17) @(negedge clk);
    end
    chk("G_gap", 2, crc_out, 32'hcbf43926);

                                                
    functional_section_end;
    functional_section_begin("F08_long_messages");
                                              
                                                                        
                                                                       
                                                                       
                         
    do_reset;
    burst_begin;
    for (i = 0; i < 2; i = i + 1) burst_byte(8'h00);
    burst_end;
    chk("H_block", 0, crc_out, 32'h41d912ff);

    do_reset;
    burst_begin;
    for (i = 0; i < 4; i = i + 1) burst_byte(8'h00);
    burst_end;
    chk("H_block", 1, crc_out, 32'h2144df1c);

    do_reset;
    burst_begin;
    for (i = 0; i < 8; i = i + 1) burst_byte(8'hff);
    burst_end;
    chk("H_block", 2, crc_out, 32'h2144df1c);

    do_reset;
    burst_begin;
    for (i = 0; i < 64; i = i + 1) burst_byte(8'h00);
    burst_end;
    chk("H_block", 3, crc_out, 32'h758d6336);

    do_reset;
    burst_begin;
    for (i = 0; i < 64; i = i + 1) burst_byte(8'hff);
    burst_end;
    chk("H_block", 4, crc_out, 32'h0f6187ba);

                                                      
    do_reset;
    burst_begin;
    for (i = 0; i < 15; i = i + 1) burst_byte(8'h00);
    burst_end;
    chk("H_len", 0, crc_out, 32'hd7d303e7);

    do_reset;
    burst_begin;
    for (i = 0; i < 17; i = i + 1) burst_byte(8'h00);
    burst_end;
    chk("H_len", 1, crc_out, 32'hc9eff1bd);

    do_reset;
    burst_begin;
    for (i = 0; i < 15; i = i + 1) burst_byte(i[7:0]);
    burst_end;
    chk("H_len", 2, crc_out, 32'ha06c675e);

    do_reset;
    burst_begin;
    for (i = 0; i < 17; i = i + 1) burst_byte(i[7:0]);
    burst_end;
    chk("H_len", 3, crc_out, 32'h2c183a19);

    do_reset;
    burst_begin;
    for (i = 0; i < 31; i = i + 1) burst_byte(i[7:0]);
    burst_end;
    chk("H_len", 4, crc_out, 32'h4d786d77);

                                      
    do_reset;
    burst_begin;
    for (i = 0; i < 256; i = i + 1) burst_byte(i[7:0]);
    burst_end;
    chk("H_block", 5, crc_out, 32'h29058c73);

                                                                          
                                      
    do_reset;
    burst_begin;
    for (i = 0; i < 1024; i = i + 1) burst_byte(i[7:0]);
    burst_end;
    chk("H_block", 6, crc_out, 32'hb70b4c26);

                                                                     
    do_reset;
    for (i = 0; i < 1024; i = i + 1) beat(i[7:0]);
    chk("H_block", 7, crc_out, 32'hb70b4c26);

                                                
    functional_section_end;
    functional_section_begin("F09_mid_message_reset");
                                              
                                                                        
                                                                       
                                      
    do_reset;
    sbuf = "123";
    feed_str_gapped(3);
    chk("I_mid_reset", 0, crc_out, 32'h884863d2);
    @(negedge clk);
    rst = 1'b1;
    @(negedge clk);
    chk("I_mid_reset", 1, crc_out, 32'h00000000);
    rst = 1'b0;
    @(negedge clk);
    sbuf = "abc";
    feed_str_gapped(3);
    chk("I_mid_reset", 2, crc_out, 32'h352441c2);

                                                                
    do_reset;
    sbuf = "12";
    feed_str_gapped(2);
    chk("I_mid_reset", 3, crc_out, 32'h4f5344cd);
    @(negedge clk);
    rst           = 1'b1;
    data_in       = 8'h33;
    data_in_valid = 1'b1;
    @(posedge clk);
    @(negedge clk);
    rst           = 1'b0;
    data_in_valid = 1'b0;
    chk("I_mid_reset", 4, crc_out, 32'h00000000);
    @(negedge clk);
    beat(8'h61);
    chk("I_mid_reset", 5, crc_out, 32'he8b7be43);

                                                
    functional_section_end;
    functional_section_begin("F10_reset_pulse");
                                              
                                                                       
                                                                          
                                             
    do_reset;
    sbuf = "abc";
    feed_str_gapped(3);
    chk("J_short_rst", 0, crc_out, 32'h352441c2);
    @(negedge clk);
    rst = 1'b1;
    @(posedge clk);                                                       
    @(negedge clk);
    rst = 1'b0;
    chk("J_short_rst", 1, crc_out, 32'h00000000);
    beat(8'h31);
    chk("J_short_rst", 2, crc_out, 32'h83dcefb7);
                                         
    @(negedge clk);
    rst = 1'b1;
    repeat (12) @(negedge clk);
    chk("J_long_rst", 0, crc_out, 32'h00000000);
    rst = 1'b0;
    @(negedge clk);
    beat(8'h31);
    chk("J_long_rst", 1, crc_out, 32'h83dcefb7);

                                                
    functional_section_end;
    functional_section_begin("F11_determinism");
                                              
                                                                        
    do_reset;
    sbuf = "The quick brown fox jumps over the lazy dog";
    feed_str_burst(43);
    snap = crc_out;
    do_reset;
    sbuf = "The quick brown fox jumps over the lazy dog";
    feed_str_burst(43);
    snap2 = crc_out;
    chk("K_determinism", 0, snap,  32'h414fa339);
    chk("K_determinism", 1, snap2, snap);

                                                
    functional_section_end;
    functional_section_begin("F12_long_idle");
                                              
                                                                       
    do_reset;
    sbuf = "1234";
    feed_str_gapped(4);
    chk("L_idle", 0, crc_out, 32'h9be3e0a3);
    @(negedge clk);
    data_in       = 8'h5A;                                           
    data_in_valid = 1'b0;
    repeat (200) @(negedge clk);
    chk("L_idle", 1, crc_out, 32'h9be3e0a3);
    sbuf = "56789";
    feed_str_gapped(5);
    chk("L_idle", 2, crc_out, 32'hcbf43926);

                                                
    functional_section_end;
    functional_section_begin("F13_throughput");
                                              
                                                                       
                                                                     
                                                 
    do_reset;
    m_first = 0;
    m_last  = 0;
    burst_begin;
    for (i = 0; i < 16; i = i + 1) begin
      data_in = i[7:0];
      m_acc   = cycle + 1;
      if (i == 0) m_first = m_acc;
      m_last  = m_acc;
      @(posedge clk);                                       
      @(negedge clk);
      op_count = op_count + 1;
    end
    burst_end;
    total_op_cycles = m_last - m_first + 1;
    chk("M_perf", 0, crc_out,         32'hcecee288);
    chk("M_perf", 1, op_count,        16);
    chk("M_perf", 2, total_op_cycles, 16);
    repeat (4) @(negedge clk);
    chk("M_perf", 3, crc_out,         32'hcecee288);

                                                
    functional_section_end;
    functional_section_begin("F14_reset_edges");
    check_reset_edges;
    functional_section_end;
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", functional_sections, functional_passed);
                                              
                                                                      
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

                                                                        
                     
                                                                        
