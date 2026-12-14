                                                                        
                                                                            
  
                                                                        
                                                                  
                                                                         
                                                                       
                                                                        
                                                                    
                                                                          
                                                                       
                                                                        
               
  
                                                                        
          
                                                                        
                                                                         
                                                                    
             
  
                                                                 
                                     
                                                     
                                                     
                                                                         
                                                                        
  
                                                                        
                                                                         
  
                                                                        
                    
                                                                        
                                                                     
                                                              
                                                                      
                                                                        
                                                                          
  
                                                                        
                                                                       
                                                                        
                                                                        
                                                                        
                                           
  
                                                                        
                                                                  
                                                                
                                                   
                                                 
                                                                          
                                                                      
                                                   
                                                                        
                                              
                                               
                                                                        

`timescale 1ns/1ps
`default_nettype wire                                                              

module smoke_tb;

  localparam integer HALF   = 5;                            
  localparam integer SAMPLE = 4;                                                 

  localparam [7:0] A_NAME0 = 8'h00, A_NAME1 = 8'h01, A_VERSION = 8'h02;
  localparam [7:0] A_CTRL  = 8'h08, A_STATUS = 8'h09;
  localparam [7:0] A_KEYLEN = 8'h0a, A_ROUNDS = 8'h0b;
  localparam [7:0] A_KEY0 = 8'h10, A_IV0 = 8'h20;
  localparam [7:0] A_DATA_IN0 = 8'h40, A_DATA_OUT0 = 8'h80;
  localparam [31:0] C_NAME0 = 32'h63686163, C_NAME1 = 32'h68612020;
  localparam [31:0] C_VERSION = 32'h302e3830;

  localparam [255:0] K2 = 256'h00112233445566778899aabbccddeeffffeeddccbbaa99887766554433221100;
  localparam [63:0]  N2 = 64'h0f1e2d3c4b596877;

  localparam [511:0] V1 = 512'he28a5fa4a67f8c5defed3e6fb7303486aa8427d31419a729572d777953491120b64ab8e72b8deb85cd6aea7cb6089a101824beeb08814a428aab1fa2c816081b;
  localparam [511:0] V2 = 512'h60fdedbd1a280cb741d0593b6ea0309010acf18e1471f68968f4c9e311dca149b8e027b47c81e0353db013891aa5f68ea3b13dd2f3b8dd0873bf3746e7d6c567;
  localparam [511:0] V3 = 512'hfe882395601ce8aded444867fe62ed8741420002e5d28bb573113a418c1f4008e954c188f38ec4f26bb8555e2b7c92bf4380e2ea9e553187fdd42821794416de;

  reg          clk, reset_n, cs, we;
  reg  [7:0]   addr;
  reg  [31:0]  write_data;
  wire [31:0]  read_data;

  integer pass_count, total_count, errors, op_count, total_op_cycles;
  integer i, n, lat;
  reg [31:0] rdata, st;

  chacha dut (.clk(clk), .reset_n(reset_n), .cs(cs), .we(we),
              .addr(addr), .write_data(write_data), .read_data(read_data));

  always #HALF clk = ~clk;

  task chk32;
    input [511:0] tag;
    input [31:0] got_v;
    input [31:0] exp_v;
    begin
      total_count = total_count + 1;
      if (got_v === exp_v) pass_count = pass_count + 1;
      else begin
        errors = errors + 1;
        $display("FAIL %0s got %08x exp %08x at t=%0t", tag, got_v, exp_v, $time);
      end
    end
  endtask

  task chk;
    input [511:0] tag;
    input cond;
    begin
      total_count = total_count + 1;
      if (cond === 1'b1) pass_count = pass_count + 1;
      else begin
        errors = errors + 1;
        $display("FAIL %0s at t=%0t", tag, $time);
      end
    end
  endtask

  reg contract_status_ok;
  reg [4:0] programmed_rounds = 0;
  reg [4:0] command_rounds = 0;
  reg [31:0] contract_latency_known = 0;
  integer contract_latency [0:31];

  task cyc;
    begin @(posedge clk); @(negedge clk); end
  endtask

  task bus_write;
    input [7:0] ad;
    input [31:0] dt;
    begin
      if (ad == A_ROUNDS) programmed_rounds = dt[4:0];
      cs = 1'b1; we = 1'b1; addr = ad; write_data = dt;
      cyc;
      cs = 1'b0; we = 1'b0; addr = 8'h0; write_data = 32'h0;
    end
  endtask

                                                                     
                                                              
  task bus_read;
    input [7:0] ad;
    begin
      cs = 1'b1; we = 1'b0; addr = ad; write_data = 32'h0;
      #SAMPLE rdata = read_data;
      @(posedge clk);
      @(negedge clk);
      cs = 1'b0; addr = 8'h0;
    end
  endtask

  task do_reset;
    begin
      cs = 1'b0; we = 1'b0; addr = 8'h0; write_data = 32'h0;
      reset_n = 1'b0;
      cyc; cyc; cyc;
      reset_n = 1'b1;
      cyc;
    end
  endtask

  task issue;
    input [31:0] ctrl;
    begin
      command_rounds = programmed_rounds;
      cs = 1'b1; we = 1'b1; addr = A_CTRL; write_data = ctrl;
      @(posedge clk);
      @(negedge clk);
      cs = 1'b0; we = 1'b0; addr = 8'h0; write_data = 32'h0;
    end
  endtask

                                                                          
                                                                      
  task wait_ready;
    input integer bound;
    begin
      lat = 0; st = 32'h0;
      contract_status_ok = 1'b1;
      for (n = 1; n <= bound; n = n + 1) begin
        if (lat == 0) begin
          cs = 1'b1; we = 1'b0; addr = A_STATUS; write_data = 32'h0;
          @(posedge clk);
          #SAMPLE st = read_data;
          @(negedge clk);
          cs = 1'b0; addr = 8'h0;
          if (st[0] === 1'b1) lat = n;
          else contract_status_ok = contract_status_ok && (st === 32'h0);
        end
      end
      chk("busy STATUS and completion bound", contract_status_ok && lat > 0 && lat <= bound);
      if (!contract_latency_known[command_rounds]) begin
        contract_latency[command_rounds] = lat;
        contract_latency_known[command_rounds] = 1'b1;
      end
      chk("constant latency at fixed ROUNDS", lat == contract_latency[command_rounds]);
    end
  endtask

  task check_block;
    input [511:0] expect_v;
    input [511:0] tag;
    begin
      for (i = 0; i < 16; i = i + 1) begin
        bus_read(A_DATA_OUT0 + i[7:0]);
        chk32(tag, rdata, expect_v[511 - 32*i -: 32]);
      end
    end
  endtask

  task program_regs;
    input [255:0] key;
    input keylen;
    input [63:0] iv;
    input [4:0] rounds;
    begin
      bus_write(A_KEYLEN, {31'h0, keylen});
      bus_write(A_ROUNDS, {27'h0, rounds});
      for (i = 0; i < 8; i = i + 1)
        bus_write(A_KEY0 + i[7:0], key[255 - 32*i -: 32]);
      for (i = 0; i < 2; i = i + 1)
        bus_write(A_IV0 + i[7:0], iv[63 - 32*i -: 32]);
      for (i = 0; i < 16; i = i + 1)
        bus_write(A_DATA_IN0 + i[7:0], 32'h0);
    end
  endtask

  task run_block;
    input [31:0] ctrl;
    input [511:0] expect_v;
    input [511:0] tag;
    begin
      issue(ctrl);
      op_count = op_count + 1;
      wait_ready(64);
      total_op_cycles = total_op_cycles + lat;
      chk(tag, (lat > 0) && (lat <= 64));
      chk32(tag, st, 32'h3);
      check_block(expect_v, tag);
    end
  endtask

  task capture_contract;
    begin : capture_case
      integer saved_ops, saved_cycles, word_index;
      reg capture_status_ok;
      reg [511:0] expected_block;
      saved_ops = op_count;
      saved_cycles = total_op_cycles;
      expected_block = 512'he28a5fa4a67f8c5defed3e6fb7303486aa8427d31419a729572d777953491120b64ab8e72b8deb85cd6aea7cb6089a101824beeb08814a428aab1fa2c816081b;
      do_reset;
      bus_write(A_KEYLEN, 32'h0);
      bus_write(A_ROUNDS, 32'd8);
      for (word_index = 0; word_index < 8; word_index = word_index + 1)
        bus_write(A_KEY0 + word_index, 32'h0);
      for (word_index = 0; word_index < 2; word_index = word_index + 1)
        bus_write(A_IV0 + word_index, 32'h0);
      for (word_index = 0; word_index < 16; word_index = word_index + 1)
        bus_write(A_DATA_IN0 + word_index, 32'h0);
      issue(32'h1);
      bus_write(A_DATA_IN0, 32'h01000000);
      lat = 1;
      capture_status_ok = 1'b1;
      cs = 1'b1; we = 1'b0; addr = A_STATUS;
      #SAMPLE st = read_data;
      while (st[0] !== 1'b1 && lat < 64) begin
        capture_status_ok = capture_status_ok && (st === 32'h0);
        @(negedge clk);
        #SAMPLE st = read_data;
        lat = lat + 1;
      end
      chk("capture: busy STATUS and completion", capture_status_ok && st === 32'h3 && lat <= 64);
      chk("capture: fixed-round latency", lat == contract_latency[8]);
      @(negedge clk);
      cs = 1'b0;
      check_block(expected_block, "accepting-edge plaintext snapshot");
      issue(32'h1);
      wait_ready(64);
      chk32("next INIT completes", st, 32'h3);
      expected_block[511:480] = expected_block[511:480] ^ 32'h01000000;
      check_block(expected_block, "preloaded plaintext used by next operation");
      op_count = saved_ops;
      total_op_cycles = saved_cycles;
    end
  endtask

  task emit_metrics;
    begin
      $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
      $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
      $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
      $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
      $display("Passed/Failed %0d/%0d", pass_count, errors);
    end
  endtask

  initial begin
    #4000000;
    $display("FAIL watchdog: simulation did not complete");
    errors = errors + 1;
    emit_metrics;
    $finish;
  end

  initial begin : main
    clk = 1'b0; reset_n = 1'b1; cs = 1'b0; we = 1'b0;
    addr = 8'h0; write_data = 32'h0;
    pass_count = 0; total_count = 0; errors = 0;
    op_count = 0; total_op_cycles = 0;

    @(negedge clk);

                                                      
    cs = 1'b0; we = 1'b0; reset_n = 1'b0;
    cyc; cyc;
    bus_read(A_STATUS); chk32("reset STATUS", rdata, 32'h1);
    bus_read(A_ROUNDS); chk32("reset ROUNDS", rdata, 32'h0);
    bus_read(A_KEYLEN); chk32("reset KEYLEN", rdata, 32'h0);
    bus_read(A_KEY0);   chk32("reset KEY0", rdata, 32'h0);
    bus_read(A_IV0);    chk32("reset IV0", rdata, 32'h0);
    for (i = 0; i < 16; i = i + 1) begin
      bus_read(A_DATA_OUT0 + i[7:0]);
      chk32("reset DATA_OUT", rdata, 32'h0);
    end
    reset_n = 1'b1;
    cyc;

                               
    bus_read(A_NAME0);   chk32("NAME0", rdata, C_NAME0);
    bus_read(A_NAME1);   chk32("NAME1", rdata, C_NAME1);
    bus_read(A_VERSION); chk32("VERSION", rdata, C_VERSION);

                                                                          
                                                            
    bus_write(A_KEY0, 32'h11111111);
    bus_read(A_KEY0);    chk32("KEY0 readback", rdata, 32'h11111111);
    bus_write(A_IV0, 32'h0f1e2d3c);
    bus_read(A_IV0);     chk32("IV0 readback", rdata, 32'h0f1e2d3c);
    bus_write(A_DATA_IN0, 32'ha5a5a5a5);
    bus_read(A_DATA_IN0);chk32("DATA_IN0 write-only reads zero", rdata, 32'h0);
    bus_read(8'h55);     chk32("unmapped reads zero", rdata, 32'h0);

                                                  
    do_reset;
    program_regs(256'h0, 1'b0, 64'h0, 5'd8);
    run_block(32'h1, V1, "V1 zero 128-bit key 8 rounds");

                                                     
    do_reset;
    program_regs(K2, 1'b1, N2, 5'd8);
    run_block(32'h1, V2, "V2 256-bit key 8 rounds block 0");
    run_block(32'h2, V3, "V3 256-bit key 8 rounds block 1");

    capture_contract;
    emit_metrics;
    $finish;
  end

endmodule

`default_nettype wire
