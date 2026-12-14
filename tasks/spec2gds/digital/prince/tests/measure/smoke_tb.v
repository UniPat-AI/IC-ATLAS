                                                                        
                                                                     
  
                                                                        
                                        
                                                                        
                                                                           
                                                                             
                                                                               
                                   
  
                                                                            
                                                                            
                                                                             
                     
  
                                                         
                                                       
                                                                    
                                                            
  
                                                                               
                                                                               
                                                                           
  
                                                                        
                    
                                                                        
                                                                           
                                     
  
                                                                           
                                                              
  
                                                                               
                                                                              
                                                                              
                                                                               
                                                    
  
                                                                               
                                                                         
                               
  
                                                                        
                                                                 
                                                                        
                                           
  
                                                                         
                                                                       
  
                                                                        
                                        
                                                                          
                                                                       
                                                                 
                                                 
  
                                                                              
                                                                               
                                     
  
                                                    
                                            
  
                                                                          
                                                                               
                                                                            
                                                              
  
                                                                              
                                                                             
                                                                                
                                                                              
                                                            
  
                                                                        
             
                                                                        
                                                                   
                  
  
                                                                            
                                                                               
                                   
                                                                        

`timescale 1ns/1ps
                                                                
`default_nettype wire

module smoke_tb;

                                                                        
                 
                                                                        
  localparam [7:0] ADDR_NAME0   = 8'h00;
  localparam [7:0] ADDR_NAME1   = 8'h01;
  localparam [7:0] ADDR_VERSION = 8'h02;
  localparam [7:0] ADDR_CTRL    = 8'h08;
  localparam [7:0] ADDR_STATUS  = 8'h09;
  localparam [7:0] ADDR_CONFIG  = 8'h0a;
  localparam [7:0] ADDR_KEY0    = 8'h10;
  localparam [7:0] ADDR_BLOCK0  = 8'h20;
  localparam [7:0] ADDR_RESULT0 = 8'h30;

  localparam [31:0] EXP_NAME0   = 32'h7072696e;            
  localparam [31:0] EXP_NAME1   = 32'h63652020;            
  localparam [31:0] EXP_VERSION = 32'h302e3130;            

                                           
  localparam integer LAT_MIN = 2;
  localparam integer LAT_MAX = 32;

  localparam integer WATCHDOG_NS = 2000000;

                                                                        
                 
                                                                        
  reg          clk        = 1'b0;
  reg          reset_n    = 1'b0;
  reg          cs         = 1'b0;
  reg          we         = 1'b0;
  reg  [7:0]   address    = 8'h00;
  reg  [31:0]  write_data = 32'h0;
  wire [31:0]  read_data;

  prince dut (
    .clk        (clk),
    .reset_n    (reset_n),
    .cs         (cs),
    .we         (we),
    .address    (address),
    .write_data (write_data),
    .read_data  (read_data)
  );

                                                                        
                                     
                                                                        
  integer cyc    = 0;
  integer rd_cyc = 0;
  reg [31:0] rdata = 32'h0;

  integer pass_count      = 0;
  integer total_count     = 0;
  integer total_op_cycles = 0;
  integer op_count        = 0;

  reg clock_enabled = 1'b1;
  always #5 if (clock_enabled) clk = ~clk;
  always @(posedge clk) cyc = cyc + 1;

  task chk(input cond, input [511:0] label);
    begin
      total_count = total_count + 1;
      if (cond === 1'b1) begin
        pass_count = pass_count + 1;
      end else begin
        $display("FAIL [%0s] at cyc=%0d", label, cyc);
      end
    end
  endtask

  task count_op(input integer lat);
    begin
      total_op_cycles = total_op_cycles + lat;
      op_count        = op_count + 1;
    end
  endtask

                                                                        
                                                                             
                                                                           
                                                                        
  task bus_write(input [7:0] a, input [31:0] d);
    begin
      address    = a;
      write_data = d;
      cs         = 1'b1;
      we         = 1'b1;
      #1;
      chk(read_data === 32'h0, "write-cycle read_data is zero");
      @(negedge clk);
      cs         = 1'b0;
      we         = 1'b0;
    end
  endtask

  task bus_read(input [7:0] a);
    begin
      address = a;
      cs      = 1'b1;
      we      = 1'b0;
      #1;
      rdata   = read_data;
      rd_cyc  = cyc;
      @(negedge clk);
      cs      = 1'b0;
    end
  endtask

  task bus_idle;
    begin
      cs = 1'b0;
      we = 1'b0;
      @(negedge clk);
    end
  endtask

  task do_reset;
    begin
      reset_n = 1'b0;
      repeat (4) @(negedge clk);
      reset_n = 1'b1;
      @(negedge clk);
    end
  endtask

                                                                        
                 
                                                                        
  task load_key(input [127:0] k);
    begin
      bus_write(ADDR_KEY0 + 8'h0, k[31:0]);
      bus_write(ADDR_KEY0 + 8'h1, k[63:32]);
      bus_write(ADDR_KEY0 + 8'h2, k[95:64]);
      bus_write(ADDR_KEY0 + 8'h3, k[127:96]);
    end
  endtask

  task load_block(input [63:0] b);
    begin
      bus_write(ADDR_BLOCK0 + 8'h0, b[31:0]);
      bus_write(ADDR_BLOCK0 + 8'h1, b[63:32]);
    end
  endtask

  task set_config(input enc);
    begin
      bus_write(ADDR_CONFIG, {31'h0, enc});
    end
  endtask

                                                                           
                                                                            
                                                           
  task start_and_wait(output integer lat, output busy_seen);
    begin : saw
      integer t_start;
      integer polls;
      bus_write(ADDR_CTRL, 32'h1);
      t_start = cyc;
      @(negedge clk);                                                      
      bus_read(ADDR_STATUS);
      busy_seen = (rdata[0] === 1'b0);
      polls = 0;
      while ((rdata[0] !== 1'b1) && (polls < LAT_MAX)) begin
        bus_read(ADDR_STATUS);
        polls = polls + 1;
      end
      lat = rd_cyc - t_start;
    end
  endtask

  task read_result(output [63:0] r);
    begin
      bus_read(ADDR_RESULT0 + 8'h0);
      r[31:0] = rdata;
      bus_read(ADDR_RESULT0 + 8'h1);
      r[63:32] = rdata;
    end
  endtask

                                                                        
                                                                            
                                                                             
                 
                                                                        
  task vec(input [127:0] key, input [63:0] pt, input [63:0] ct);
    begin : one_vector
      reg [63:0] got;
      integer    lat;
      reg        busy;

      load_key(key);
      set_config(1'b1);
      load_block(pt);
      start_and_wait(lat, busy);
      count_op(lat);
      chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), "encrypt latency");
      read_result(got);
      chk(got === ct, "encrypt result");

      set_config(1'b0);
      load_block(ct);
      start_and_wait(lat, busy);
      count_op(lat);
      chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), "decrypt latency");
      read_result(got);
      chk(got === pt, "decrypt result");
    end
  endtask

                                                                        
                                                                       
                                                                               
                                                                               
                                                     
    
                                                                            
                                                                       
                                                                        
                               
                                                                        
  task busy_write_test(input [7:0] a, input [31:0] d, input [63:0] expect_ct,
                       input [511:0] label);
    begin : bwt
      reg [63:0] got;
      integer    lat;
      reg        busy;

      bus_write(ADDR_CTRL, 32'h1);
      @(negedge clk);                                        
      bus_write(a, d);                                               
      bus_read(ADDR_STATUS);
      while (rdata[0] !== 1'b1) bus_read(ADDR_STATUS);
      read_result(got);
                                                                             
      chk(got === expect_ct, label);

      start_and_wait(lat, busy);
      count_op(lat);
      chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), label);
      read_result(got);
      chk(got === expect_ct, label);
    end
  endtask

                                                                        
                    
                                                                        
  task boundary_contract;
    begin : boundary_case
      integer saved_ops, saved_cycles, attempt, elapsed;
      reg busy_ok;
      reg [63:0] result_value;
      saved_ops = op_count;
      saved_cycles = total_op_cycles;
      load_key(128'h0);
      set_config(1'b1);
      load_block(64'h0);
      for (attempt = 0; attempt < 2; attempt = attempt + 1) begin
        bus_write(ADDR_CTRL, 32'h1);
        elapsed = 0;
        rdata = 32'h0;
        busy_ok = 1'b1;
        while (rdata[0] !== 1'b1 && elapsed < LAT_MAX) begin
          @(negedge clk);
          cs = 1'b1; we = 1'b0; address = ADDR_STATUS;
          #1; rdata = read_data;
          elapsed = elapsed + 1;
          if (elapsed == 1) busy_ok = (rdata === 32'h0);
        end
        chk(busy_ok && rdata === 32'h1 && elapsed >= LAT_MIN && elapsed <= LAT_MAX,
            "earliest next command accepted");
      end
      @(negedge clk);
      cs = 1'b0;
      read_result(result_value);
      chk(result_value === 64'h818665aa0d02dfda, "earliest next command result");
      bus_write(ADDR_CTRL, 32'h1);
      @(negedge clk);
      clock_enabled = 1'b0;
      reset_n = 1'b0;
      #20;
      reset_n = 1'b1;
      cs = 1'b1; we = 1'b0; address = ADDR_RESULT0;
      #1; chk(read_data === 32'h0, "asynchronous reset without clock RESULT0");
      address = ADDR_RESULT0 + 1;
      #1; chk(read_data === 32'h0, "asynchronous reset without clock RESULT1");
      address = ADDR_STATUS;
      #1; chk(read_data === 32'h1, "asynchronous reset without clock STATUS");
      cs = 1'b0;
      clock_enabled = 1'b1;
      @(negedge clk);
      start_and_wait(elapsed, busy_ok);
      chk(busy_ok && elapsed >= LAT_MIN && elapsed <= LAT_MAX, "reset defaults command latency");
      read_result(result_value);
      chk(result_value === 64'hb11432a1eb527b85, "reset default key block and decryption");
      op_count = saved_ops;
      total_op_cycles = saved_cycles;
    end
  endtask

  task emit_metrics;
    begin
      $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
      $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
      $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
      $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
      if (pass_count == total_count)
        $display("Passed %0d/%0d", pass_count, total_count);
      else
        $display("Failed %0d/%0d", pass_count, total_count);
    end
  endtask

  initial begin : watchdog
    #WATCHDOG_NS;
    $display("FAIL [watchdog] simulation did not finish within %0d ns",
             WATCHDOG_NS);
    emit_metrics;
    $finish;
  end

                                                                        
             
                                                                        
  integer    lat;
  reg        busy;
  reg [63:0] got;

  initial begin : main

                                                                      
                                                          
                                                                      
    do_reset;

    bus_read(ADDR_NAME0);
    chk(rdata === EXP_NAME0, "NAME0");
    bus_read(ADDR_NAME1);
    chk(rdata === EXP_NAME1, "NAME1");
    bus_read(ADDR_VERSION);
    chk(rdata === EXP_VERSION, "VERSION");

    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "STATUS after reset");

    bus_read(ADDR_RESULT0 + 8'h0);
    chk(rdata === 32'h00000000, "RESULT0 after reset");
    bus_read(ADDR_RESULT0 + 8'h1);
    chk(rdata === 32'h00000000, "RESULT1 after reset");

                                                                          
    address = ADDR_NAME0;
    cs      = 1'b0;
    we      = 1'b0;
    #1;
    chk(read_data === 32'h00000000, "read_data with cs low");
    @(negedge clk);

                                             
    bus_read(ADDR_CTRL);
    chk(rdata === 32'h00000000, "CTRL reads zero");
    bus_read(ADDR_CONFIG);
    chk(rdata === 32'h00000000, "CONFIG reads zero");
    bus_read(ADDR_KEY0);
    chk(rdata === 32'h00000000, "KEY0 reads zero");
    bus_read(ADDR_KEY0 + 8'h3);
    chk(rdata === 32'h00000000, "KEY3 reads zero");
    bus_read(ADDR_BLOCK0);
    chk(rdata === 32'h00000000, "BLOCK0 reads zero");
    bus_read(ADDR_BLOCK0 + 8'h1);
    chk(rdata === 32'h00000000, "BLOCK1 reads zero");

                                                                            
                     
    bus_read(8'h03);
    chk(rdata === 32'h00000000, "unmapped 0x03");
    bus_read(8'h07);
    chk(rdata === 32'h00000000, "unmapped 0x07");
    bus_read(8'h0b);
    chk(rdata === 32'h00000000, "unmapped 0x0b");
    bus_read(8'h0f);
    chk(rdata === 32'h00000000, "unmapped 0x0f");
    bus_read(8'h14);
    chk(rdata === 32'h00000000, "unmapped 0x14");
    bus_read(8'h1f);
    chk(rdata === 32'h00000000, "unmapped 0x1f");
    bus_read(8'h22);
    chk(rdata === 32'h00000000, "unmapped 0x22");
    bus_read(8'h2f);
    chk(rdata === 32'h00000000, "unmapped 0x2f");
    bus_read(8'h32);
    chk(rdata === 32'h00000000, "unmapped 0x32");
    bus_read(8'hff);
    chk(rdata === 32'h00000000, "unmapped 0xff");

                                                                      
                                                                    
                                                                      
    vec(128'h00000000000000000000000000000000, 64'h0000000000000000, 64'h818665aa0d02dfda);
    vec(128'h00000000000000000000000000000000, 64'hffffffffffffffff, 64'h604ae6ca03c20ada);
    vec(128'hffffffffffffffff0000000000000000, 64'h0000000000000000, 64'h9fb51935fc3df524);
    vec(128'h0000000000000000ffffffffffffffff, 64'h0000000000000000, 64'h78a54cbe737bb7ef);
    vec(128'h0000000000000000fedcba9876543210, 64'h0123456789abcdef, 64'hae25ad3ca8fa9ccf);
    vec(128'h00112233445566778899aabbccddeeff, 64'h0123456789abcdef, 64'hd6dcb5978de756ee);
    vec(128'h0112233445566778899aabbccddeeff0, 64'h0123456789abcdef, 64'h392f599f46761cd3);
    vec(128'h0112233445566778899aabbccddeeff0, 64'hf0123456789abcde, 64'h4fb5e332b9b409bb);
    vec(128'hd8cdb78070b4c55a818665aa0d02dfda, 64'h69c4e0d86a7b0430, 64'h43c6b256d79de7e8);

                                                                      
                         
                                                                      
    do_reset;

                                                                             
                                                                           
                                                                              
                                                                            
    load_key(128'h00000000000000000000000000000000);
    set_config(1'b1);
    load_block(64'h0000000000000000);
    busy_write_test(ADDR_BLOCK0, 32'hdeadbeef, 64'h818665aa0d02dfda,
                    "BLOCK write while busy ignored");
    busy_write_test(ADDR_KEY0,   32'hdeadbeef, 64'h818665aa0d02dfda,
                    "KEY write while busy ignored");
    busy_write_test(ADDR_CONFIG, 32'h00000000, 64'h818665aa0d02dfda,
                    "CONFIG write while busy ignored");

                                                        
    bus_write(ADDR_CTRL, 32'h00000000);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "CTRL=0 does not start an operation");
    bus_write(ADDR_CTRL, 32'hfffffffe);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "CTRL bits 31:1 are ignored");
    read_result(got);
    chk(got === 64'h818665aa0d02dfda, "result held across non-start writes");

                                                       
    bus_write(ADDR_STATUS,  32'hffffffff);
    bus_write(ADDR_NAME0,   32'hffffffff);
    bus_write(ADDR_NAME1,   32'hffffffff);
    bus_write(ADDR_VERSION, 32'hffffffff);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "write to STATUS ignored");
    bus_read(ADDR_NAME0);
    chk(rdata === EXP_NAME0, "write to NAME0 ignored");
    bus_read(ADDR_NAME1);
    chk(rdata === EXP_NAME1, "write to NAME1 ignored");
    bus_read(ADDR_VERSION);
    chk(rdata === EXP_VERSION, "write to VERSION ignored");

                                                                               
                                                              
    bus_write(8'h0f, 32'hffffffff);
    bus_write(8'h14, 32'hffffffff);
    bus_write(8'h1f, 32'hffffffff);
    bus_write(8'h22, 32'hffffffff);
    bus_write(8'h55, 32'hffffffff);
    bus_write(8'hff, 32'hffffffff);
    start_and_wait(lat, busy);
    count_op(lat);
    chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), "post-stray-write latency");
    read_result(got);
    chk(got === 64'h818665aa0d02dfda, "stray writes touch no register");

                                                               
    load_block(64'hffffffffffffffff);
    start_and_wait(lat, busy);
    count_op(lat);
    chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), "retained-key latency");
    read_result(got);
    chk(got === 64'h604ae6ca03c20ada, "KEY and CONFIG retained across ops");

                                                                             
                                           
    start_and_wait(lat, busy);
    count_op(lat);
    chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), "back-to-back latency");
    read_result(got);
    chk(got === 64'h604ae6ca03c20ada, "back-to-back result");

                                                                                
                                                                     
    bus_write(ADDR_CTRL, 32'h1);
    @(negedge clk);
    @(negedge clk);
    reset_n = 1'b0;
    repeat (2) @(negedge clk);
    reset_n = 1'b1;
    @(negedge clk);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "STATUS after reset during operation");
    bus_read(ADDR_RESULT0 + 8'h0);
    chk(rdata === 32'h00000000, "RESULT0 cleared by reset");
    bus_read(ADDR_RESULT0 + 8'h1);
    chk(rdata === 32'h00000000, "RESULT1 cleared by reset");

    load_key(128'hd8cdb78070b4c55a818665aa0d02dfda);
    set_config(1'b1);
    load_block(64'h69c4e0d86a7b0430);
    start_and_wait(lat, busy);
    count_op(lat);
    chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), "post-abort latency");
    read_result(got);
    chk(got === 64'h43c6b256d79de7e8, "operation after aborted operation");

                                                             
    repeat (8) bus_idle;
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "STATUS stable while idle");
    read_result(got);
    chk(got === 64'h43c6b256d79de7e8, "result stable while idle");

    boundary_contract;
    emit_metrics;
    $finish;
  end

endmodule

`default_nettype wire
                                                                        
                 
                                                                        
