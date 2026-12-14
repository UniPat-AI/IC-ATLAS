                                                                        
                                                                
                                    
  
                                                                         
                                                   
                                                                            
                                                                               
                                    
  
                                                                        
                    
                                                                        
                                                                              
                                             
  
                                                                  
                                                                          
                                                                  
  
                                                                            
                                                                              
                                                                         
                                                                               
                                                                             
                                                                               
                                                                       
  
                                                                               
                                                                   
                                                                               
                                                                                
                                                                             
                                                                            
                                                                                
                                                                          
                                                                         
                                                                       
                                                                              
                                                                           
                                                                            
                                                                             
                                                            
  
                                                                                
                                                                             
                                                                          
                                                                          
                            
  
                                                                        
                                                             
                                                                        
                                           
  
                                                                             
                                                                               
                        
  
                                                                        
                                       
                                                                          
                                                                       
                                                                 
                                                 
  
                                                                             
                                                                              
                                                                            
                                                                         
  
                                                    
                                            
  
                                                                           
                                                                         
                                                                               
                                  
  
                                                                              
                                                                          
                                    
                                                                        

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

  localparam [31:0] CMD_INIT = 32'h00000001;
  localparam [31:0] CMD_NEXT = 32'h00000002;

  localparam [31:0] EXP_NAME0   = 32'h61657320;            
  localparam [31:0] EXP_NAME1   = 32'h20202020;            
  localparam [31:0] EXP_VERSION = 32'h302e3630;            

                                                                        
  localparam integer LAT_MIN = 3;
  localparam integer LAT_MAX = 1024;

  localparam integer WATCHDOG_NS = 4000000;

                                                                        
                 
                                                                        
  reg          clk        = 1'b0;
  reg          reset_n    = 1'b1;
  reg          cs         = 1'b0;
  reg          we         = 1'b0;
  reg  [7:0]   address    = 8'h00;
  reg  [31:0]  write_data = 32'h0;
  wire [31:0]  read_data;

  aes dut (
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
  integer init_total_cycles = 0;
  integer init_op_count = 0;
  integer next_total_cycles = 0;
  integer next_op_count = 0;

                                                                             
                                                                           
                                                                
  reg [63:0] digest = 64'hcbf29ce484222325;

  always #5 clk = ~clk;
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

  reg [1:0] contract_config = 0;
  reg [7:0] contract_latency_known = 0;
  integer contract_latency [0:7];
  always @(negedge reset_n) contract_config = 0;

  task count_op(input [31:0] cmd, input integer lat);
    begin
      total_op_cycles = total_op_cycles + lat;
      op_count        = op_count + 1;
      if (cmd == CMD_INIT) begin
        init_total_cycles = init_total_cycles + lat;
        init_op_count = init_op_count + 1;
      end else begin
        next_total_cycles = next_total_cycles + lat;
        next_op_count = next_op_count + 1;
      end
    end
  endtask

  task fold(input [127:0] v);
    begin
      digest = (digest ^ v[63:0])   * 64'h00000100000001b3;
      digest = (digest ^ v[127:64]) * 64'h00000100000001b3;
    end
  endtask

                                                                        
                                                                             
                                                                           
                                                                        
  task bus_write(input [7:0] a, input [31:0] d);
    begin
      if (a == ADDR_CONFIG) contract_config = d[1:0];
      address    = a;
      write_data = d;
      cs         = 1'b1;
      we         = 1'b1;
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

                                                                        
                 
                                                                        
                                                                       
                                                                               
                                                              
  task load_key(input [255:0] k);
    begin
      bus_write(ADDR_KEY0 + 8'h0, k[255:224]);
      bus_write(ADDR_KEY0 + 8'h1, k[223:192]);
      bus_write(ADDR_KEY0 + 8'h2, k[191:160]);
      bus_write(ADDR_KEY0 + 8'h3, k[159:128]);
      bus_write(ADDR_KEY0 + 8'h4, k[127:96]);
      bus_write(ADDR_KEY0 + 8'h5, k[95:64]);
      bus_write(ADDR_KEY0 + 8'h6, k[63:32]);
      bus_write(ADDR_KEY0 + 8'h7, k[31:0]);
    end
  endtask

                                                                            
  task load_block(input [127:0] b);
    begin
      bus_write(ADDR_BLOCK0 + 8'h0, b[127:96]);
      bus_write(ADDR_BLOCK0 + 8'h1, b[95:64]);
      bus_write(ADDR_BLOCK0 + 8'h2, b[63:32]);
      bus_write(ADDR_BLOCK0 + 8'h3, b[31:0]);
    end
  endtask

  task set_config(input enc, input kl256);
    begin
      bus_write(ADDR_CONFIG, {30'h0, kl256, enc});
    end
  endtask

  task read_result(output [127:0] r);
    begin
      bus_read(ADDR_RESULT0 + 8'h0);
      r[127:96] = rdata;
      bus_read(ADDR_RESULT0 + 8'h1);
      r[95:64] = rdata;
      bus_read(ADDR_RESULT0 + 8'h2);
      r[63:32] = rdata;
      bus_read(ADDR_RESULT0 + 8'h3);
      r[31:0] = rdata;
      fold(r);
    end
  endtask

                                                                              
                                                                               
                                                                         
                                                            
  task start_and_wait(input [31:0] cmd, output integer lat, output busy_seen,
                      output vld);
    begin : saw
      integer t_start;
      integer polls;
      integer latency_index;
      reg status_ok;
      bus_write(ADDR_CTRL, cmd);
      t_start = cyc;
      bus_read(ADDR_STATUS);                               
      bus_read(ADDR_STATUS);                                 
      bus_read(ADDR_STATUS);                                             
      busy_seen = (rdata[0] === 1'b0);
      polls = 0;
      status_ok = 1'b1;
      while ((rdata[0] !== 1'b1) && (polls < LAT_MAX)) begin
        status_ok = status_ok && (rdata === 32'h0);
        bus_read(ADDR_STATUS);
        polls = polls + 1;
      end
      vld = rdata[1];
      lat = rd_cyc - t_start;
      chk(status_ok && (rdata[31:2] === 30'h0), "busy STATUS and reserved bits");
      latency_index = {contract_config, cmd[1]};
      if (!contract_latency_known[latency_index]) begin
        contract_latency[latency_index] = lat;
        contract_latency_known[latency_index] = 1'b1;
      end
      chk(lat == contract_latency[latency_index], "constant latency at fixed configuration");
    end
  endtask

                                                                        
                                                                              
                                                 
  task no_command(input [31:0] ctrlval, input [511:0] label);
    begin
      bus_write(ADDR_CTRL, ctrlval);
      bus_read(ADDR_STATUS);
      bus_read(ADDR_STATUS);
      bus_read(ADDR_STATUS);
      chk(rdata[0] === 1'b1, label);
    end
  endtask

                                                                        
                                                              
                                                                        
  task cmd_init(input [511:0] label);
    begin : ci
      integer lat;
      reg busy, vld;
      start_and_wait(CMD_INIT, lat, busy, vld);
      count_op(CMD_INIT, lat);
      chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), label);
      chk(vld === 1'b0, label);
    end
  endtask

  task cmd_next(input [511:0] label);
    begin : cn
      integer lat;
      reg busy, vld;
      start_and_wait(CMD_NEXT, lat, busy, vld);
      count_op(CMD_NEXT, lat);
      chk(busy && (lat >= LAT_MIN) && (lat <= LAT_MAX), label);
      chk(vld === 1'b1, label);
    end
  endtask

                                                                        
                                                                            
                                                                          
                             
                                                                        
  task vec(input integer klen, input [255:0] key, input [127:0] pt,
           input [127:0] ct);
    begin : one_vector
      reg [127:0] got;
      reg         kl;

      kl = (klen == 256);

      set_config(1'b1, kl);
      load_key(key);
      cmd_init("encrypt key expansion");
      load_block(pt);
      cmd_next("encrypt block");
      read_result(got);
      chk(got === ct, "encrypt result");

      set_config(1'b0, kl);
      cmd_init("decrypt key expansion");
      load_block(ct);
      cmd_next("decrypt block");
      read_result(got);
      chk(got === pt, "decrypt result");
    end
  endtask

                                                                        
                                                                              
                                                                           
                                           
                                                                        
  task ecb4(input integer klen, input [255:0] key,
            input [127:0] p0, input [127:0] c0,
            input [127:0] p1, input [127:0] c1,
            input [127:0] p2, input [127:0] c2,
            input [127:0] p3, input [127:0] c3);
    begin : four
      reg [127:0] got;
      reg         kl;

      kl = (klen == 256);
      set_config(1'b1, kl);
      load_key(key);
      cmd_init("ecb4 key expansion");

      load_block(p0);
      cmd_next("ecb4 block 1");
      read_result(got);
      chk(got === c0, "ecb4 block 1 result");

      load_block(p1);
      cmd_next("ecb4 block 2");
      read_result(got);
      chk(got === c1, "ecb4 block 2 result");

      load_block(p2);
      cmd_next("ecb4 block 3");
      read_result(got);
      chk(got === c2, "ecb4 block 3 result");

      load_block(p3);
      cmd_next("ecb4 block 4");
      read_result(got);
      chk(got === c3, "ecb4 block 4 result");
    end
  endtask

                                                                        
                    
                                                                        
  task boundary_contract;
    begin : boundary_case
      integer saved_ops, saved_cycles, attempt, elapsed;
      integer saved_init_ops, saved_init_cycles, saved_next_ops, saved_next_cycles;
      reg status_ok;
      reg [127:0] result_value;
      saved_ops = op_count;
      saved_cycles = total_op_cycles;
      saved_init_ops = init_op_count;
      saved_init_cycles = init_total_cycles;
      saved_next_ops = next_op_count;
      saved_next_cycles = next_total_cycles;
      set_config(1'b1, 1'b0);
      load_key(256'h0);
      cmd_init("boundary key expansion");
      load_block(128'h0);
      for (attempt = 0; attempt < 2; attempt = attempt + 1) begin
        bus_write(ADDR_CTRL, CMD_NEXT);
        repeat (2) @(negedge clk);
        elapsed = 2;
        cs = 1'b1; we = 1'b0; address = ADDR_STATUS;
        #1; rdata = read_data;
        status_ok = (rdata === 32'h0);
        while (rdata[0] !== 1'b1 && elapsed < LAT_MAX) begin
          status_ok = status_ok && (rdata === 32'h0);
          @(negedge clk);
          #1; rdata = read_data;
          elapsed = elapsed + 1;
        end
        chk(status_ok && rdata === 32'h3 && elapsed >= LAT_MIN && elapsed <= LAT_MAX,
            "earliest NEXT acceptance and busy STATUS");
      end
      @(negedge clk);
      cs = 1'b0;
      read_result(result_value);
      chk(result_value === 128'h66e94bd4ef8a2c3b884cfa59ca342b2e, "earliest NEXT result");
      bus_write(ADDR_CTRL, CMD_NEXT);
      repeat (2) @(negedge clk);
      do_reset;
      bus_read(ADDR_STATUS);
      chk(rdata === 32'h1, "cycle-2 abort reset STATUS");
      bus_read(ADDR_RESULT0);
      chk(rdata === 32'h0, "cycle-2 abort reset RESULT");
      set_config(1'b1, 1'b0);
      load_key(256'h0);
      cmd_init("early-abort key recovery");
      load_block(128'h0);
      cmd_next("early-abort block recovery");
      read_result(result_value);
      chk(result_value === 128'h66e94bd4ef8a2c3b884cfa59ca342b2e, "early-abort recovery result");
      op_count = saved_ops;
      total_op_cycles = saved_cycles;
      init_op_count = saved_init_ops;
      init_total_cycles = saved_init_cycles;
      next_op_count = saved_next_ops;
      next_total_cycles = saved_next_cycles;
    end
  endtask

  task emit_metrics;
    begin
      $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
      $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
      $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
      $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
      $display("IC_ATLAS_METRIC=init_total_cycles=%0d", init_total_cycles);
      $display("IC_ATLAS_METRIC=init_op_count=%0d", init_op_count);
      $display("IC_ATLAS_METRIC=next_total_cycles=%0d", next_total_cycles);
      $display("IC_ATLAS_METRIC=next_op_count=%0d", next_op_count);
      $display("GOLDEN_DIGEST=%016x", digest);
      if (pass_count == total_count)
        $display("PASS %0d/%0d checks", pass_count, total_count);
      else
        $display("FAIL %0d/%0d checks", pass_count, total_count);
    end
  endtask

  initial begin : watchdog
    #WATCHDOG_NS;
    $display("FAIL [watchdog] simulation did not finish within %0d ns",
             WATCHDOG_NS);
    emit_metrics;
    $finish;
  end

                                                                        
             
                                                                        
  integer     lat;
  integer     i;
  reg         busy;
  reg         vld;
  reg [127:0] got;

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
    bus_read(ADDR_RESULT0 + 8'h2);
    chk(rdata === 32'h00000000, "RESULT2 after reset");
    bus_read(ADDR_RESULT0 + 8'h3);
    chk(rdata === 32'h00000000, "RESULT3 after reset");

                                                                          
    address = ADDR_NAME0;
    cs      = 1'b0;
    we      = 1'b0;
    #1;
    chk(read_data === 32'h00000000, "read_data with cs low");
    @(negedge clk);

                                             
    bus_read(ADDR_CONFIG);
    chk(rdata === 32'h00000000, "CONFIG reads zero");
    bus_read(ADDR_KEY0 + 8'h0);
    chk(rdata === 32'h00000000, "KEY0 reads zero");
    bus_read(ADDR_KEY0 + 8'h7);
    chk(rdata === 32'h00000000, "KEY7 reads zero");
    bus_read(ADDR_BLOCK0 + 8'h0);
    chk(rdata === 32'h00000000, "BLOCK0 reads zero");
    bus_read(ADDR_BLOCK0 + 8'h3);
    chk(rdata === 32'h00000000, "BLOCK3 reads zero");

                                                                            
                     
    bus_read(8'h03);
    chk(rdata === 32'h00000000, "unmapped 0x03");
    bus_read(8'h07);
    chk(rdata === 32'h00000000, "unmapped 0x07");
    bus_read(8'h0b);
    chk(rdata === 32'h00000000, "unmapped 0x0b");
    bus_read(8'h0f);
    chk(rdata === 32'h00000000, "unmapped 0x0f");
    bus_read(8'h18);
    chk(rdata === 32'h00000000, "unmapped 0x18");
    bus_read(8'h1f);
    chk(rdata === 32'h00000000, "unmapped 0x1f");
    bus_read(8'h24);
    chk(rdata === 32'h00000000, "unmapped 0x24");
    bus_read(8'h2f);
    chk(rdata === 32'h00000000, "unmapped 0x2f");
    bus_read(8'h34);
    chk(rdata === 32'h00000000, "unmapped 0x34");
    bus_read(8'h80);
    chk(rdata === 32'h00000000, "unmapped 0x80");
    bus_read(8'hff);
    chk(rdata === 32'h00000000, "unmapped 0xff");

                                                                      
                                                
    functional_section_end;
    functional_section_begin("F02_reset_datapath");
                                              
                                                                             
                                                                              
                                                                            
                                                                         
                                                     
                                                                      
    cmd_init("post-reset key expansion");
    cmd_next("post-reset block");
    read_result(got);
    chk(got === 128'h140f0f1011b5223d79587717ffd9ec3a,
        "reset clears KEY, BLOCK and CONFIG");

                                                                      
                                                
    functional_section_end;
    functional_section_begin("F03_published_vectors");
                                              
                                  
                                                                      
    vec(128, 256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000, 128'h3243f6a8885a308d313198a2e0370734, 128'h3925841d02dc09fbdc118597196a0b32);                    
    vec(128, 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000, 128'h00112233445566778899aabbccddeeff, 128'h69c4e0d86a7b0430d8cdb78070b4c55a);                      
    vec(128, 256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000, 128'h6bc1bee22e409f96e93d7e117393172a, 128'h3ad77bb40d7a3660a89ecaf32466ef97);                          
    vec(128, 256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000, 128'hae2d8a571e03ac9c9eb76fac45af8e51, 128'hf5d3d58503b9699de785895a96fdbaaf);                          
    vec(128, 256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000, 128'h30c81c46a35ce411e5fbc1191a0a52ef, 128'h43b1cd7f598ece23881b00e3ed030688);                          
    vec(128, 256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000, 128'hf69f2445df4f9b17ad2b417be66c3710, 128'h7b0c785e27e8ad3f8223207104725dd4);                          
    vec(256, 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f, 128'h00112233445566778899aabbccddeeff, 128'h8ea2b7ca516745bfeafc49904b496089);                      
    vec(256, 256'h603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4, 128'h6bc1bee22e409f96e93d7e117393172a, 128'hf3eed1bdb5d2a03c064b5a7e3db181f8);                          
    vec(256, 256'h603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4, 128'hae2d8a571e03ac9c9eb76fac45af8e51, 128'h591ccb10d410ed26dc5ba74a31362870);                          
    vec(256, 256'h603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4, 128'h30c81c46a35ce411e5fbc1191a0a52ef, 128'hb6ed21b99ca6f4f9f153e7b1beafed1d);                          
    vec(256, 256'h603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4, 128'hf69f2445df4f9b17ad2b417be66c3710, 128'h23304b7a39f9f3ff067d8d8f9e24ecc7);                          

                                                                      
                                                
    functional_section_end;
    functional_section_begin("F04_ecb_sequences");
                                              
                                                                              
                                                                               
                                                                      
    ecb4(128, 256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000,
         128'h6bc1bee22e409f96e93d7e117393172a, 128'h3ad77bb40d7a3660a89ecaf32466ef97,
         128'hae2d8a571e03ac9c9eb76fac45af8e51, 128'hf5d3d58503b9699de785895a96fdbaaf,
         128'h30c81c46a35ce411e5fbc1191a0a52ef, 128'h43b1cd7f598ece23881b00e3ed030688,
         128'hf69f2445df4f9b17ad2b417be66c3710, 128'h7b0c785e27e8ad3f8223207104725dd4);

    ecb4(256, 256'h603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4,
         128'h6bc1bee22e409f96e93d7e117393172a, 128'hf3eed1bdb5d2a03c064b5a7e3db181f8,
         128'hae2d8a571e03ac9c9eb76fac45af8e51, 128'h591ccb10d410ed26dc5ba74a31362870,
         128'h30c81c46a35ce411e5fbc1191a0a52ef, 128'hb6ed21b99ca6f4f9f153e7b1beafed1d,
         128'hf69f2445df4f9b17ad2b417be66c3710, 128'h23304b7a39f9f3ff067d8d8f9e24ecc7);

                                                                      
                                                
    functional_section_end;
    functional_section_begin("F05_structural_vectors");
                                              
                                   
                                                                      
    vec(128, 256'h0000000000000000000000000000000000000000000000000000000000000000, 128'h00000000000000000000000000000000, 128'h66e94bd4ef8a2c3b884cfa59ca342b2e);
    vec(128, 256'hffffffffffffffffffffffffffffffff00000000000000000000000000000000, 128'hffffffffffffffffffffffffffffffff, 128'hbcbf217cb280cf30b2517052193ab979);
    vec(128, 256'h8000000000000000000000000000000000000000000000000000000000000000, 128'h00000000000000000000000000000000, 128'h0edd33d3c621e546455bd8ba1418bec8);
    vec(128, 256'h0000000000000000000000000000000100000000000000000000000000000000, 128'h00000000000000000000000000000000, 128'h0545aad56da2a97c3663d1432a3d1c84);
    vec(128, 256'h0000000000000000000000000000000000000000000000000000000000000000, 128'h80000000000000000000000000000000, 128'h3ad78e726c1ec02b7ebfe92b23d9ec34);
    vec(128, 256'h0000000000000000000000000000000000000000000000000000000000000000, 128'h00000000000000000000000000000001, 128'h58e2fccefa7e3061367f1d57a4e7455a);
    vec(128, 256'h0f0e0d0c0b0a0908070605040302010000000000000000000000000000000000, 128'h0f0e0d0c0b0a09080706050403020100, 128'hc5cc8fc2ef345d92ab897bf2ff9de0f9);
    vec(128, 256'haaaaaaaaaaaaaaaa555555555555555500000000000000000000000000000000, 128'h5a5a5a5a5a5a5a5aa5a5a5a5a5a5a5a5, 128'h0042a1757a350a02fbe7338f7d70a3e2);
    vec(256, 256'h0000000000000000000000000000000000000000000000000000000000000000, 128'h00000000000000000000000000000000, 128'hdc95c078a2408989ad48a21492842087);
    vec(256, 256'hffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff, 128'hffffffffffffffffffffffffffffffff, 128'hd5f93d6d3311cb309f23621b02fbd5e2);
    vec(256, 256'h8000000000000000000000000000000000000000000000000000000000000000, 128'h00000000000000000000000000000000, 128'he35a6dcb19b201a01ebcfa8aa22b5759);
    vec(256, 256'h0000000000000000000000000000000000000000000000000000000000000001, 128'h00000000000000000000000000000000, 128'h6b6cfe160a6263631b292f879eeff926);
    vec(256, 256'h0000000000000000000000000000000000000000000000000000000000000000, 128'h00000000000000000000000000000001, 128'h530f8afbc74536b9a963b4f1c4cb738b);
    vec(256, 256'h000102030405060708090a0b0c0d0e0f00112233445566778899aabbccddeeff, 128'h0123456789abcdeffedcba9876543210, 128'h28523051ceff791eb26970ffd301eb7f);
    vec(256, 256'h2b7e151628aed2a6abf7158809cf4f3c2b7e151628aed2a6abf7158809cf4f3c, 128'h3243f6a8885a308d313198a2e0370734, 128'h300b8c50403aea205e3d8bbb2a0182b5);

                                                                      
                                                
    functional_section_end;
    functional_section_begin("F06_seeded_vectors");
                                              
                                                                   
                                                                      
    vec(128, 256'h105e814846e6fc4ae9d782634950773c00000000000000000000000000000000, 128'h9c900856eec79c763b2fd75b728f8072, 128'hb136b15c69ab067eed55c425f7a92bb1);
    vec(128, 256'h4afa60b3722af3ab94a7f9ae35846e7c00000000000000000000000000000000, 128'hfb90f6b7ab6bc835fd52918f7f4e3b82, 128'h190c3f849990ebc5f14921019beea274);
    vec(128, 256'h8b21629f9ae81cb44d50c01e2c61091400000000000000000000000000000000, 128'h62ee3eb3a62a3abbb6024d6085f98107, 128'h356d37a26caca4b6aaa857ecb085ff86);
    vec(128, 256'h825355e70f1fc17086c5b852d618eb6b00000000000000000000000000000000, 128'h0e402a733155023eb382d886fa46d45c, 128'h5cb3b2edd2822fbbbe10d1f688e441aa);
    vec(128, 256'h46ff847ee0b8e1c91b44a5613e489aa100000000000000000000000000000000, 128'h403e1d29f721159b118aa41aae9ce263, 128'hc7cb4f8069090ee6df936ad49f88d79a);
    vec(128, 256'h1f956ea7fc9d8da7901960448d85ba3d00000000000000000000000000000000, 128'h923162882af8b0c163dacbf05b6adaf4, 128'h8f6d8f9e6c2ab18f92961d6b8a5dc6ff);
    vec(128, 256'h2c6bea5c4e5aefccdc127244ddfc5fc300000000000000000000000000000000, 128'hb3393180efa8bfbec3fc126df6762aa5, 128'haffaf5b90eac92cb3e57f544675708a4);
    vec(128, 256'h579d50faaa6fbc5525a3b9dde9232f4c00000000000000000000000000000000, 128'ha58f0694b786fe660e7a8ed6df6bb525, 128'h068ccb735e8f68b9f1fbe674c691dd9c);
    vec(128, 256'h8346dc1b5ef4af143ab2791a3df375c600000000000000000000000000000000, 128'hfefd5be2fae1565bfa69fe9b024c24e6, 128'h745c27cff5715c23485fd2aa153a27c4);
    vec(128, 256'ha2afe3ce528f07264521063bae17fb4100000000000000000000000000000000, 128'h1715c2fedde9f61de0cd91382c84eb5b, 128'hf906b36555a87083cd004fb868bd5b60);
    vec(128, 256'hfd722ffc0f9ed8d008d09555e30d08de00000000000000000000000000000000, 128'h8bbf6bf0e8e49630576d8471421535af, 128'h8dedd797302027b10cdf68e63a4e9b53);
    vec(128, 256'h44ec97c7118816763c00dbd231921ab000000000000000000000000000000000, 128'h6e4284b13aec2a3bf59d823091de29a0, 128'h7a7f26af37645cf163d54398ac2f7392);
    vec(256, 256'h0626092949a1b1f9da0ef97aa7749adf39e8e07597ddb596a1befc496a4bcd42, 128'h9f206d4bde60d542edbac95fb36ab95b, 128'h5ace73dc6bd77370946a16732a00508c);
    vec(256, 256'hff38bfb48cb58377989d789098685393bf020db324a79042f3029cc82fd57a2e, 128'h000eca681acf26ff361e0518ea69eaa8, 128'hb11996854235059bf0a492aaa031641b);
    vec(256, 256'h0f43f75aa143bcd9528fe86e2c4a8d77bcc77d5e066a4bed31ce0c43292963f6, 128'h9762f58790b838e136e8f312978ba907, 128'hce58c2cd4f73d95272876c44cc1eb185);
    vec(256, 256'hcc8a3967fefb3ce5aa1eb1ea0085e5769c1b264ba68eaad8ac924a8245a83c23, 128'hb447a733582f9eb4f9956e4d9c48517e, 128'h8f5f21d481ce320a4bdf106dabaf3e5f);
    vec(256, 256'h5abe8236547ec39682d2f4c08c9899a87d87a70b9250c7b0cd33a4a0b08b9030, 128'h61d1e9c28004501a5ccb44c88ef8fe2e, 128'h2013016b93b8f2f9ed93c3da51274644);
    vec(256, 256'h3633bc759d6db18e3156efa7669721a6d014750139f326c494d9f32265228998, 128'h26e4fd07a15accaa5cc68bf92f30d7fe, 128'h66e59fd4916c61876aa81f1ed6d965f3);
    vec(256, 256'h54ea33b466c2ac4639b58d08b3d1e722bd6e4a04b5b2092b833671010809a509, 128'h5ab017bb4fb1792219e3e607a2a2c4c5, 128'heda8543f7c957d0953f2746e84bea26a);
    vec(256, 256'h3d8df54c7dc08600751b09bcbbaa7b3e7725eae86c7f3d24a1de934c06bfe65a, 128'hd36061c46bc3c241c6e1598e8d0619b7, 128'h4793b40c7a961e574ee856f5a0188073);
    vec(256, 256'h8c77e6b4b2ad1c3da7a619a8136934f66fffab46db1dd778e45a0a86911ef68a, 128'h0733bd6c394834ac6f8b99693091fc21, 128'hec91ac362eeb3f970822a64f35fcda82);
    vec(256, 256'h706d15a3912f35f9688b60e806f6dc0479973923f8597a7713bbed53aadc662c, 128'hc25f7ff9a414a7d102a73b67ccedd648, 128'h29484de0b2f15afceec37b0bb789e1d6);
    vec(256, 256'ha6257bdab99a31d188be2e59c464f29adbabad3ece5ea920ce768b85e76227f8, 128'hdbf03e4daad56bd94f217fc2b6890e67, 128'ha349044e5a959d9c0cae1520fb662e06);
    vec(256, 256'h2fdebe535166cb3f663e8f5dec2fc8ce29b8af00bb4b3581db9d042a23435217, 128'hb1d34b1cd80e839e806a34d833d73268, 128'ha8cdaf7395cbbd4021414fc33f3e7629);

                                                                      
                         
                                                                      
    do_reset;

                                                
    functional_section_end;
    functional_section_begin("F07_fresh_key");
                                              
                                                                             
                                                                  
    set_config(1'b1, 1'b0);
    load_key(256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000);
    cmd_init("E1 key expansion");
    load_block(128'h3243f6a8885a308d313198a2e0370734);
    cmd_next("E1 block");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32, "E1 result");

                                                
    functional_section_end;
    functional_section_begin("F08_command_mask");
                                              
                                                                              
                                                   
    no_command(32'h00000000, "CTRL=0 starts nothing");
    no_command(32'hfffffffc, "CTRL bits 31:2 are ignored");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32,
        "result held across non-command CTRL writes");

                                                
    functional_section_end;
    functional_section_begin("F09_readonly_registers");
                                              
                                                            
    bus_write(ADDR_STATUS,  32'hffffffff);
    bus_write(ADDR_NAME0,   32'hffffffff);
    bus_write(ADDR_NAME1,   32'hffffffff);
    bus_write(ADDR_VERSION, 32'hffffffff);
    bus_write(ADDR_RESULT0 + 8'h0, 32'hffffffff);
    bus_write(ADDR_RESULT0 + 8'h3, 32'hffffffff);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000003, "write to STATUS ignored");
    bus_read(ADDR_NAME0);
    chk(rdata === EXP_NAME0, "write to NAME0 ignored");
    bus_read(ADDR_NAME1);
    chk(rdata === EXP_NAME1, "write to NAME1 ignored");
    bus_read(ADDR_VERSION);
    chk(rdata === EXP_VERSION, "write to VERSION ignored");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32, "write to RESULT ignored");

                                                
    functional_section_end;
    functional_section_begin("F10_write_decode");
                                              
                                                                               
                                                                          
                                
    bus_write(8'h0f, 32'hffffffff);
    bus_write(8'h18, 32'hffffffff);
    bus_write(8'h1f, 32'hffffffff);
    bus_write(8'h24, 32'hffffffff);
    bus_write(8'h2f, 32'hffffffff);
    bus_write(8'h55, 32'hffffffff);
    bus_write(8'hff, 32'hffffffff);
    cmd_next("E4 block after stray writes");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32,
        "stray writes touch no register");

                                                
    functional_section_end;
    functional_section_begin("F11_key_width");
                                              
                                                                              
    bus_write(ADDR_KEY0 + 8'h4, 32'hdeadbeef);
    bus_write(ADDR_KEY0 + 8'h5, 32'hcafebabe);
    bus_write(ADDR_KEY0 + 8'h6, 32'h55555555);
    bus_write(ADDR_KEY0 + 8'h7, 32'hffffffff);
    cmd_init("E5 key expansion");
    cmd_next("E5 block");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32,
        "KEY4..KEY7 ignored when a 128-bit key is selected");

                                                
    functional_section_end;
    functional_section_begin("F12_back_to_back");
                                              
                                                                             
                                                                       
                 
    cmd_next("E6 back-to-back block");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32, "back-to-back result");

                                                
    functional_section_end;
    functional_section_begin("F13_busy_traffic");
                                              
                                                                       
                                                                              
                                              
    load_block(128'h6bc1bee22e409f96e93d7e117393172a);
    bus_write(ADDR_CTRL, CMD_NEXT);
    for (i = 0; i < 20; i = i + 1) bus_read(ADDR_NAME0);
    bus_read(ADDR_STATUS);
    while (rdata[0] !== 1'b1) bus_read(ADDR_STATUS);
    read_result(got);
    chk(got === 128'h3ad77bb40d7a3660a89ecaf32466ef97,
        "unrelated reads during an operation are harmless");

                                                
    functional_section_end;
    functional_section_begin("F14_reset_abort");
                                              
                                                                            
                                                                       
    load_block(128'hae2d8a571e03ac9c9eb76fac45af8e51);
    bus_write(ADDR_CTRL, CMD_NEXT);
    repeat (4) @(negedge clk);
    reset_n = 1'b0;
    repeat (4) @(negedge clk);
    reset_n = 1'b1;
    @(negedge clk);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000001, "STATUS after reset during an operation");
    bus_read(ADDR_RESULT0 + 8'h0);
    chk(rdata === 32'h00000000, "RESULT0 cleared by reset during an operation");
    bus_read(ADDR_RESULT0 + 8'h3);
    chk(rdata === 32'h00000000, "RESULT3 cleared by reset during an operation");

    set_config(1'b1, 1'b1);
    load_key(256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f);
    cmd_init("E8 key expansion after abort");
    load_block(128'h00112233445566778899aabbccddeeff);
    cmd_next("E8 block after abort");
    read_result(got);
    chk(got === 128'h8ea2b7ca516745bfeafc49904b496089,
        "operation after an aborted operation");

                                                
    functional_section_end;
    functional_section_begin("F15_idle_hold");
                                              
                                                                       
    repeat (8) bus_idle;
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000003, "STATUS stable while idle");
    read_result(got);
    chk(got === 128'h8ea2b7ca516745bfeafc49904b496089, "result stable while idle");

                                                
    functional_section_end;
    functional_section_begin("F16_key_length_switch");
                                              
                                                                           
                                                                               
                                              
    set_config(1'b1, 1'b0);
    cmd_init("E10 128-bit key expansion");
    cmd_next("E10 128-bit block");
    read_result(got);
    chk(got === 128'h69c4e0d86a7b0430d8cdb78070b4c55a,
        "key length selects which key words are used");
    set_config(1'b1, 1'b1);
    cmd_init("E10 256-bit key expansion");
    cmd_next("E10 256-bit block");
    read_result(got);
    chk(got === 128'h8ea2b7ca516745bfeafc49904b496089,
        "key length reselected restores the 256-bit answer");

                                                
    functional_section_end;
    functional_section_begin("F17_boundary_contract");
    boundary_contract;
    functional_section_end;
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", functional_sections, functional_passed);
                                              
    emit_metrics;
    $finish;
  end

endmodule

`default_nettype wire
                                                                        
                     
                                                                        
