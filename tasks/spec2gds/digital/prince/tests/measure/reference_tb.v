                                                                        
                                                                   
                                       
  
                                                                         
                                                   
                                                                            
                                                                               
                                    
  
                                                                        
                    
                                                                        
                                                                              
                                                     
  
                                                                           
                                                  
                                                                            
  
                                                                               
                                                                          
                                                                             
                                                                  
  
                                                                        
                                                                              
                                                                             
                                                                             
                                                                        
                                                                              
                                                                        
                                                                      
                                                                    
                                                                           
                                                                        
                                                                           
                                     
  
                                                                            
                                                                           
                                                                             
                                                                       
  
                                                                        
                                                             
                                                                        
                                           
  
                                                                         
                                                                       
  
                                                                        
                                        
                                                                          
                                                                       
                                                                 
                                                 
  
                                                                              
                                                                               
                                     
  
                                                    
                                            
  
                                                                          
                                                                               
                                                                            
                                                              
  
                                                                              
                                                                             
                                                                                
                                                                              
                                                            
                                                                        

`timescale 1ns/1ps
                                                             
`default_nettype wire

module reference_tb;

                                                                        
                                        
                                                                        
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

                                              
  integer functional_sections = 0;
  integer functional_passed = 0;
  integer functional_total_before = 0;
  integer functional_passed_before = 0;
  reg [8*64:1] functional_group;
  reg functional_section_pass;

  task functional_section_begin(input [8*64:1] group_id);
    begin
      functional_group = group_id;
      functional_total_before = (total_count);
      functional_passed_before = (pass_count);
    end
  endtask

  task functional_section_end;
    begin
      functional_section_pass = (((total_count) - functional_total_before) > 0) &&
          (((total_count) - functional_total_before) == ((pass_count) - functional_passed_before));
      functional_sections = functional_sections + 1;
      if (functional_section_pass === 1'b1) functional_passed = functional_passed + 1;
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"all_assertions\",\"passed\":%0s}", functional_group, (functional_section_pass === 1'b1) ? "true" : "false");
      $display("IC_ATLAS_FUNCTIONAL_SECTION={\"group_id\":\"%0s\",\"assertion_count\":%0d,\"passed_count\":%0d}", functional_group, (total_count) - functional_total_before, (pass_count) - functional_passed_before);
    end
  endtask
                                            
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

                                                                      
                                                
    functional_section_begin("F01_reset_map");
                                              
                                                          
                                                                      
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

                                                                      
                                                
    functional_section_end;
    functional_section_begin("F02_published_vectors");
                                              
                                                           
                                                                      
    vec(128'h00000000000000000000000000000000, 64'h0000000000000000, 64'h818665aa0d02dfda);
    vec(128'h00000000000000000000000000000000, 64'hffffffffffffffff, 64'h604ae6ca03c20ada);
    vec(128'hffffffffffffffff0000000000000000, 64'h0000000000000000, 64'h9fb51935fc3df524);
    vec(128'h0000000000000000ffffffffffffffff, 64'h0000000000000000, 64'h78a54cbe737bb7ef);
    vec(128'h0000000000000000fedcba9876543210, 64'h0123456789abcdef, 64'hae25ad3ca8fa9ccf);
    vec(128'h00112233445566778899aabbccddeeff, 64'h0123456789abcdef, 64'hd6dcb5978de756ee);
    vec(128'h0112233445566778899aabbccddeeff0, 64'h0123456789abcdef, 64'h392f599f46761cd3);
    vec(128'h0112233445566778899aabbccddeeff0, 64'hf0123456789abcde, 64'h4fb5e332b9b409bb);
    vec(128'hd8cdb78070b4c55a818665aa0d02dfda, 64'h69c4e0d86a7b0430, 64'h43c6b256d79de7e8);

                                                                      
                                                
    functional_section_end;
    functional_section_begin("F03_structural_vectors");
                                              
                                   
                                                                      
    vec(128'hffffffffffffffffffffffffffffffff, 64'hffffffffffffffff, 64'h875ab3418c844811);
    vec(128'hffffffffffffffffffffffffffffffff, 64'h0000000000000000, 64'hb9f952807615743f);
    vec(128'h80000000000000000000000000000000, 64'h0000000000000000, 64'h79decba6ef265b88);
    vec(128'h00000000000000000000000000000001, 64'h0000000000000000, 64'h6dca6f616f123590);
    vec(128'h00000000000000000000000000000000, 64'h8000000000000000, 64'h39decba6ef265b89);
    vec(128'h00000000000000000000000000000000, 64'h0000000000000001, 64'h92b4151443700edb);
    vec(128'h0123456789abcdef0123456789abcdef, 64'hfedcba9876543210, 64'hd84c5375d84cea2c);
    vec(128'hc0ac29b7c97c50ddc0ac29b7c97c50dd, 64'h0f1e2d3c4b5a6978, 64'h992da2edae52cb4c);
    vec(128'haaaaaaaaaaaaaaaa5555555555555555, 64'h5a5a5a5a5a5a5a5a, 64'h7ec1375c3f0a8469);
    vec(128'h0000000000000001ffffffffffffffff, 64'hffffffffffffffff, 64'h6c45bf1a4f73a7b7);

                                                                      
                                                
    functional_section_end;
    functional_section_begin("F04_seeded_vectors");
                                              
                                                                   
                                                                      
    vec(128'h28097e25b628aced409dcf9921c76829, 64'hd05542b4c4c9aafb, 64'h0983f5d291568d9a);
    vec(128'hb3b2b0b175df09c612a816feba473015, 64'h7cc34e3cbf1cfba7, 64'h7ebfd7aac9953945);
    vec(128'h50f3bacd46575752c7481f4de657b51d, 64'h4c31272cc428d38d, 64'h5e74f8d59e5f29e4);
    vec(128'hcb2b9092f43c440f2bb31450f8fb6213, 64'h24fb400826d5cc4e, 64'h4f89c174f3cc7326);
    vec(128'hcbe8f94a65b9c5dac11b109a5f07b52a, 64'ha418d8861d044b41, 64'hced062836fe62a01);
    vec(128'hb0982e6fe9a2e97b15cbb9547004cf49, 64'h8a80fc985c400cb7, 64'h70e4dac9a2e01712);
    vec(128'hb4a138d11d4c89d29064cd4e4593eae6, 64'hdd4758bc9992b29d, 64'hfb6579a8e6229341);
    vec(128'h4af0ad31dc38e2ce6caf4c3cc2003287, 64'h94f6a78714d8710a, 64'h48ab17e156d674cd);
    vec(128'h50bba62e0d25a0404ee1ac0fce5dce72, 64'hec664aadd86cca61, 64'h5b2794e488419031);
    vec(128'h42116fa74aea410753370180e9be2e6d, 64'hc57188e9aa0be8f2, 64'hf5b30ef747915d1b);
    vec(128'hc6a877db02bd328acfe71871057767b7, 64'h14a76abdd5d2b714, 64'hb035640559eec0bf);
    vec(128'h0fe72dc421da506a5eaa4b2820eec329, 64'hd9aad26ad95557d1, 64'hfad65f0b98d906ea);
    vec(128'hf61027ca7bb9e227b034ad0149b446c5, 64'h56997203c72b3eee, 64'he014f1a19c49984a);
    vec(128'h84e334195064e98c16d208214309659b, 64'h967dbce012bfbd4b, 64'h3035213a357032ca);
    vec(128'hd4684ee6a7b78a58d4eebbe3d43fda00, 64'h2c801a3aa249d9b4, 64'hcb83384bf8604f03);
    vec(128'hb23956ad1418d18873296c1643e99c12, 64'h6f539430155dbd45, 64'he1092f22575cf1f8);
    vec(128'hb6779e6ae878e56520c849db99a3f844, 64'h2914c622ad04e820, 64'h926d1c2a5de4f787);
    vec(128'h588bd73f39e33ea91b9d186c46bf7e4e, 64'h865a6b7fd9a18de6, 64'hdd81aa897f1d8cce);
    vec(128'h15f05ed19b67a5574770dd12e3e73db3, 64'h6affe2f1ae722ec1, 64'h6cd00847392f53a0);
    vec(128'hbf88f4b8750d6cc05e1cd8c7dc2a580b, 64'h98476be90bd77fe1, 64'h2e3e79662352f487);

                                                                      
    // Phase E — protocol
                                                                      
    do_reset;

                                                
    functional_section_end;
    functional_section_begin("F05_busy_writes");
                                              
                                                                             
                                                                           
                                                                              
                                                                            
    load_key(128'h00000000000000000000000000000000);
    set_config(1'b1);
    load_block(64'h0000000000000000);
    busy_write_test(ADDR_BLOCK0, 32'hdeadbeef, 64'h818665aa0d02dfda,
                    "BLOCK write while busy ignored");
    busy_write_test(ADDR_KEY0,   32'hdeadbeef, 64'h818665aa0d02dfda,
                    "KEY write while busy ignored");
    busy_write_test(ADDR_CONFIG, 32'h00000000, 64'h818665aa0d02dfda,
                    "CONFIG write while busy ignored");

                                                
    functional_section_end;
    functional_section_begin("F06_command_mask");
                                              
                                                        
    bus_write(ADDR_CTRL, 32'h00000000);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "CTRL=0 does not start an operation");
    bus_write(ADDR_CTRL, 32'hfffffffe);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "CTRL bits 31:1 are ignored");
    read_result(got);
    chk(got === 64'h818665aa0d02dfda, "result held across non-start writes");

                                                
    functional_section_end;
    functional_section_begin("F07_readonly_registers");
                                              
                                                       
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

                                                
    functional_section_end;
    functional_section_begin("F08_write_decode");
                                              
                                                                               
                                                              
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

                                                
    functional_section_end;
    functional_section_begin("F09_retained_key");
                                              
                                                               
    load_block(64'hffffffffffffffff);
    start_and_wait(lat, busy);
    count_op(lat);
    chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), "retained-key latency");
    read_result(got);
    chk(got === 64'h604ae6ca03c20ada, "KEY and CONFIG retained across ops");

                                                
    functional_section_end;
    functional_section_begin("F10_back_to_back");
                                              
                                                                             
                                           
    start_and_wait(lat, busy);
    count_op(lat);
    chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), "back-to-back latency");
    read_result(got);
    chk(got === 64'h604ae6ca03c20ada, "back-to-back result");

                                                
    functional_section_end;
    functional_section_begin("F11_reset_abort");
                                              
                                                                                
                                                                     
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

                                                
    functional_section_end;
    functional_section_begin("F12_idle_hold");
                                              
                                                             
    repeat (8) bus_idle;
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "STATUS stable while idle");
    read_result(got);
    chk(got === 64'h43c6b256d79de7e8, "result stable while idle");

                                                
    functional_section_end;
    functional_section_begin("F13_boundary_contract");
    boundary_contract;
    functional_section_end;
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", functional_sections, functional_passed);
                                              
    emit_metrics;
    $finish;
  end

endmodule

`default_nettype wire
                                                                        
                     
                                                                        
