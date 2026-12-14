                                                                        
                                                                        
                
  
                                                                           
                                                                         
                                                                           
                                                                             
// synthesised gate-level netlist of the submitted design rather than on its
                                                             
  
                                                              
                                                                        
                
  
                                                                        
                    
                                                                        
                                                                             
                                                                              
  
                                                                  
                                                                            
                                                                     
                                                                     
                                                                                
                                                   
                                                   
  
                                                                              
                                                                             
                                    
  
                                                                        
                                                                     
                                                                        
                                           
  
                                                                             
                                                                               
                        
  
                                                                        
                                       
                                                                          
                                                                       
                                                                 
                                                 
  
                                                                             
                                                                              
                                                                            
                                                                         
  
                                                    
                                            
  
                                                                           
                                                                         
                                                                               
                                  
  
                                                                              
                                                                          
                                    
  
                                                                        
         
                                                                        
                                                                   
  
                                                    
                                                   
                                                                
                                                     
                                                        
  
                                                                            
                                                                            
                                                                   
                                                                        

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

  always #5 clk = ~clk;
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

                                                                        
             
                                                                        
  reg [127:0] got;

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
    bus_read(ADDR_BLOCK0 + 8'h0);
    chk(rdata === 32'h00000000, "BLOCK0 reads zero");

                                                                           
               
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
    bus_read(8'hff);
    chk(rdata === 32'h00000000, "unmapped 0xff");

                                                                      
                                         
                                                                      
                      
    vec(128, 256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000,
        128'h3243f6a8885a308d313198a2e0370734, 128'h3925841d02dc09fbdc118597196a0b32);
                        
    vec(128, 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000,
        128'h00112233445566778899aabbccddeeff, 128'h69c4e0d86a7b0430d8cdb78070b4c55a);
                        
    vec(256, 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f,
        128'h00112233445566778899aabbccddeeff, 128'h8ea2b7ca516745bfeafc49904b496089);

                                                                           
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

                                                                      
               
                                                                      
    do_reset;

                                                                               
                                                      
    set_config(1'b1, 1'b0);
    load_key(256'h2b7e151628aed2a6abf7158809cf4f3c00000000000000000000000000000000);
    cmd_init("protocol key expansion");
    load_block(128'h3243f6a8885a308d313198a2e0370734);
    cmd_next("protocol block");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32, "protocol result");

                                                                               
                                              
    no_command(32'h00000000, "CTRL=0 starts nothing");
    no_command(32'hfffffffc, "CTRL bits 31:2 are ignored");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32,
        "result held across non-command CTRL writes");

                                                        
    bus_write(ADDR_STATUS,  32'hffffffff);
    bus_write(ADDR_NAME0,   32'hffffffff);
    bus_write(ADDR_VERSION, 32'hffffffff);
    bus_write(ADDR_RESULT0 + 8'h0, 32'hffffffff);
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000003, "write to STATUS ignored");
    bus_read(ADDR_NAME0);
    chk(rdata === EXP_NAME0, "write to NAME0 ignored");
    bus_read(ADDR_VERSION);
    chk(rdata === EXP_VERSION, "write to VERSION ignored");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32, "write to RESULT ignored");

                                                                           
                                                              
    bus_write(8'h0f, 32'hffffffff);
    bus_write(8'h18, 32'hffffffff);
    bus_write(8'h1f, 32'hffffffff);
    bus_write(8'h24, 32'hffffffff);
    bus_write(8'h2f, 32'hffffffff);
    bus_write(8'h55, 32'hffffffff);
    cmd_next("block after stray writes");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32,
        "stray writes touch no register");

                                                                            
                                                                              
    cmd_next("back-to-back block");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32, "back-to-back result");

                                                                   
    repeat (8) bus_idle;
    bus_read(ADDR_STATUS);
    chk(rdata === 32'h00000003, "STATUS stable while idle");
    read_result(got);
    chk(got === 128'h3925841d02dc09fbdc118597196a0b32, "result stable while idle");

    boundary_contract;
    emit_metrics;
    $finish;
  end

endmodule

`default_nettype wire
                                                                        
                 
                                                                        
