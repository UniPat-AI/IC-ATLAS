                                                                        
                                                                 
  
                                                                   
                                                                      
                                                                        
                                                                       
                                                                      
                                                                        
                             
  
                                                                   
                                                                   
                                                                   
                                                                   
                                                          
                                                                        
                                                                   
                                                                   
                                                                       
                                            
  
                                                                       
                                                                    
                                                                       
                                                                       
                                                
  
                                                                        
                                                                        
                                                   
  
                                                                      
                                                            
                                                                   
                                                               
                                                                   
                                                               
                                                          
                                                                        
                                                                     
                                                                     
                                                                        
  
         
                                                                                
                                 
                                                                    
                                                           
                                                                        

`timescale 1ns/1ps
`default_nettype wire                                                           

module smoke_tb;

  localparam ADDR_NAME0   = 8'h00;
  localparam ADDR_NAME1   = 8'h01;
  localparam ADDR_VERSION = 8'h02;
  localparam ADDR_CTRL    = 8'h08;
  localparam ADDR_STATUS  = 8'h09;
  localparam ADDR_BLOCK0  = 8'h10;
  localparam ADDR_DIGEST0 = 8'h20;

  localparam CORE_NAME0   = 32'h73686132;           
  localparam CORE_NAME1   = 32'h2d323536;           
  localparam CORE_VERSION = 32'h312e3830;           

  localparam LAT_MIN   = 5;                                             
  localparam LAT_MAX   = 80;                                     
  localparam QUIET_CYC = 4;                                                   

  reg          clk, reset_n, cs, we;
  reg  [7 : 0] address;
  reg [31 : 0] write_data;
  wire [31 : 0] read_data;
  wire         error;

  reg [31 : 0] rdata;
  reg [255 : 0] digest;
  integer total, errors, op_count, total_op_cycles, cyc, i, lat;

                                                                        
                                                                             
  localparam [511 : 0] BLK_ABC =
    {32'h61626380, 32'h00000000, 32'h00000000, 32'h00000000,
     32'h00000000, 32'h00000000, 32'h00000000, 32'h00000000,
     32'h00000000, 32'h00000000, 32'h00000000, 32'h00000000,
     32'h00000000, 32'h00000000, 32'h00000000, 32'h00000018};

                                                                          
                                                                         
                                             
  localparam [511 : 0] BLK_LONG0 =
    {32'h61626364, 32'h62636465, 32'h63646566, 32'h64656667,
     32'h65666768, 32'h66676869, 32'h6768696a, 32'h68696a6b,
     32'h696a6b6c, 32'h6a6b6c6d, 32'h6b6c6d6e, 32'h6c6d6e6f,
     32'h6d6e6f70, 32'h6e6f7071, 32'h80000000, 32'h00000000};
  localparam [511 : 0] BLK_LONG1 =
    {32'h00000000, 32'h00000000, 32'h00000000, 32'h00000000,
     32'h00000000, 32'h00000000, 32'h00000000, 32'h00000000,
     32'h00000000, 32'h00000000, 32'h00000000, 32'h00000000,
     32'h00000000, 32'h00000000, 32'h00000000, 32'h000001c0};

  localparam [255 : 0] EXP_SHA256_ABC =
    256'hba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad;
                                                                                  
  localparam [255 : 0] EXP_SHA224_ABC =
    256'h23097d223405d8228642a477bda255b32aadbce4bda0b3f7e36c9da700000000;
  localparam [255 : 0] EXP_SHA256_LONG =
    256'h248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1;

  sha256 dut (
    .clk        (clk),
    .reset_n    (reset_n),
    .cs         (cs),
    .we         (we),
    .address    (address),
    .write_data (write_data),
    .read_data  (read_data),
    .error      (error)
  );

  always #5 clk = ~clk;

  always @(posedge clk) cyc = cyc + 1;

  task chk(input cond, input [255 : 0] label);
    begin
      total = total + 1;
      if (cond !== 1'b1)
        begin
          errors = errors + 1;
          $display("FAIL [%0d] %0s (t=%0t cyc=%0d)", total, label, $time, cyc);
        end
    end
  endtask

  task bus_write(input [7 : 0] a, input [31 : 0] d);
    begin
      address = a; write_data = d; cs = 1'b1; we = 1'b1;
      @(negedge clk);
      cs = 1'b0; we = 1'b0;
    end
  endtask

  task bus_read(input [7 : 0] a);
    begin
      address = a; cs = 1'b1; we = 1'b0;
      #1;
      rdata = read_data;
      @(negedge clk);
      cs = 1'b0;
    end
  endtask

  task bus_idle(input integer n);
    begin
      cs = 1'b0; we = 1'b0;
      for (i = 0; i < n; i = i + 1) @(negedge clk);
    end
  endtask

  task write_block(input [511 : 0] b);
    begin
      for (i = 0; i < 16; i = i + 1)
        bus_write(ADDR_BLOCK0 + i[7:0], b[(15 - i) * 32 +: 32]);
    end
  endtask

  task read_digest;
    begin
      for (i = 0; i < 8; i = i + 1)
        begin
          bus_read(ADDR_DIGEST0 + i[7:0]);
          digest[(7 - i) * 32 +: 32] = rdata;
        end
    end
  endtask

                                                                           
                                                             
  task command_and_wait(input mode, input is_init, input [255 : 0] label);
    begin
      bus_write(ADDR_CTRL, {29'h0, mode, ~is_init, is_init});
      bus_idle(QUIET_CYC);
      bus_read(ADDR_STATUS);
      chk(rdata === 32'h0, label);
      lat = QUIET_CYC;
      while (rdata !== 32'h3 && lat < LAT_MAX)
        begin
          lat = lat + 1;
          bus_read(ADDR_STATUS);
        end
      chk(rdata === 32'h3 && lat >= LAT_MIN && lat <= LAT_MAX, label);
      op_count        = op_count + 1;
      total_op_cycles = total_op_cycles + lat;
    end
  endtask

  task do_block(input mode, input is_init, input [511 : 0] b,
                input [255 : 0] e, input [255 : 0] label);
    begin
      write_block(b);
      command_and_wait(mode, is_init, label);
      read_digest();
      if (mode === 1'b0)
        digest[31 : 0] = 32'h0;
      chk(digest === e, label);
      if (digest !== e)
        $display("    expected %064x\n    got      %064x", e, digest);
    end
  endtask

  initial
    begin : watchdog
      #2000000;
      $display("FAIL watchdog: simulation did not finish");
      $display("IC_ATLAS_METRIC=pass_count=0");
      $display("IC_ATLAS_METRIC=total_count=1");
      $display("IC_ATLAS_METRIC=errors=1");
      $display("IC_ATLAS_METRIC=total_op_cycles=0");
      $display("IC_ATLAS_METRIC=op_count=1");
      $finish;
    end

  initial
    begin : main
      clk = 1'b0; reset_n = 1'b1; cs = 1'b0; we = 1'b0;
      address = 8'h0; write_data = 32'h0; rdata = 32'h0; digest = 256'h0;
      total = 0; errors = 0; op_count = 0; total_op_cycles = 0; cyc = 0;

                                      
      #2 reset_n = 1'b0;
      #20 reset_n = 1'b1;
      repeat (2) @(negedge clk);

                                                                         
      bus_read(ADDR_STATUS);
      chk(rdata === 32'h1, "reset: STATUS ready=1 valid=0");
      bus_read(ADDR_NAME0);
      chk(rdata === CORE_NAME0, "NAME0");
      bus_read(ADDR_NAME1);
      chk(rdata === CORE_NAME1, "NAME1");
      bus_read(ADDR_VERSION);
      chk(rdata === CORE_VERSION, "VERSION");

                                                                         
      do_block(1'b1, 1'b1, BLK_ABC,   EXP_SHA256_ABC,  "SHA-256(abc)");
      do_block(1'b0, 1'b1, BLK_ABC,   EXP_SHA224_ABC,  "SHA-224(abc)");
                                                                           
                                                                       
      write_block(BLK_LONG0);
      command_and_wait(1'b1, 1'b1, "SHA-256(448-bit) block 0");
      do_block(1'b1, 1'b0, BLK_LONG1, EXP_SHA256_LONG, "SHA-256(448-bit) block 1");

      chk(error === 1'b0, "error stayed deasserted");

      begin : reset_contract
        integer saved_ops, saved_cycles;
        saved_ops = op_count;
        saved_cycles = total_op_cycles;
        write_block(BLK_ABC);
        bus_write(ADDR_CTRL, 32'h5);
        bus_idle(4);
        reset_n = 1'b0;
        cs = 1'b1; we = 1'b0; address = ADDR_BLOCK0;
        #1; chk(read_data === 32'h0, "asynchronous BLOCK reset");
        address = ADDR_DIGEST0;
        #1; chk(read_data === 32'h0, "asynchronous DIGEST reset");
        address = ADDR_STATUS;
        #1; chk(read_data === 32'h0, "asynchronous STATUS reset");
        chk(error === 1'b0, "error during reset");
        @(negedge clk);
        cs = 1'b0; reset_n = 1'b1;
        bus_idle(2);
        bus_read(ADDR_STATUS);
        chk(rdata === 32'h1, "two-cycle reset recovery");
        do_block(1'b1, 1'b1, BLK_ABC, EXP_SHA256_ABC, "early-abort recovery");
        write_block(BLK_ABC);
        bus_write(ADDR_CTRL, 32'h5);
        bus_idle(2);
        bus_write(ADDR_CTRL, 32'h1);
        bus_idle(1);
        bus_read(ADDR_STATUS);
        chk(rdata === 32'h0, "mode update: quiet cycle 4");
        lat = QUIET_CYC;
        while (rdata !== 32'h3 && lat < LAT_MAX) begin
          lat = lat + 1;
          bus_read(ADDR_STATUS);
        end
        chk(rdata === 32'h3 && lat >= LAT_MIN && lat <= LAT_MAX,
            "mode update: completion window");
        read_digest;
        chk(digest === EXP_SHA256_ABC, "result retains command mode");
        op_count = saved_ops;
        total_op_cycles = saved_cycles;
      end

      $display("");
      $display("smoke_tb: %0d/%0d checks passed, %0d ops, avg L = %0d cycles",
               total - errors, total, op_count,
               (op_count == 0) ? 0 : total_op_cycles / op_count);
      $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
      $display("IC_ATLAS_METRIC=total_count=%0d", total);
      $display("IC_ATLAS_METRIC=errors=%0d", errors);
      $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
      $display("IC_ATLAS_METRIC=op_count=%0d", (op_count == 0) ? 1 : op_count);
      $finish;
    end

endmodule

`default_nettype wire
