                                                                        
                                                                     
                           
  
                                                                         
                                                                            
                                                                       
                                                                              
                                                                              
                                                                            
                                                                    
                        
  
                              
                                                                                  
  
                                                                          
                                                   
                                                                            
                                                                            
                                                         
  
                                                                             
                                                                         
                                                                            
                                                                              
                                                                           
                                                                        
  
                                                                        
                    
                                                                        
                                                                              
                                                          
  
                                   
                                                                           
                                                      
  
                                                                 
  
                                                                   
                                                                
                                                                    
                                                                    
                                                                     
  
                                                                             
                                                                           
                                                                             
                                                                   
  
                                                                        
                                                        
                                                                        
                                           
  
                                                                               
                                        
  
                                                                            
                                            
                                                                            
                                                                           
                                         
                                                 
  
                                                                            
                                                                               
                                                                             
                                                                             
  
                                                       
                                            
  
                                                                           
                                                                
                                                        
  
                                                                           
                                                                          
                                                                        

`timescale 1ns/1ps
                                                             
`default_nettype wire

module smoke_tb;

  localparam integer NCASE          = 5;
  localparam integer MAXL           = 3;
  localparam integer VW             = 96;               
  localparam integer OP_CYCLE_CAP   = 1800000;
  localparam integer WATCHDOG_NS    = 10 * (NCASE * (OP_CYCLE_CAP + 16) + 64);
  localparam [31:0]  RESULT_SENTINEL = 32'hdeadbeef;

                                                                        
                 
                                                                        
  reg          clk       = 1'b0;
  reg          reset_n   = 1'b1;
  reg          calculate = 1'b0;
  reg  [7:0]   length    = 8'h01;
  wire         ready;
  wire [7:0]   opa_addr;
  reg  [31:0]  opa_data  = 32'h0;
  wire [7:0]   opb_addr;
  reg  [31:0]  opb_data  = 32'h0;
  wire [7:0]   opm_addr;
  reg  [31:0]  opm_data  = 32'h0;
  wire [7:0]   result_addr;
  wire [31:0]  result_data;
  wire         result_we;

  montprod dut (
    .clk         (clk),
    .reset_n     (reset_n),
    .calculate   (calculate),
    .ready       (ready),
    .length      (length),
    .opa_addr    (opa_addr),
    .opa_data    (opa_data),
    .opb_addr    (opb_addr),
    .opb_data    (opb_data),
    .opm_addr    (opm_addr),
    .opm_data    (opm_data),
    .result_addr (result_addr),
    .result_data (result_data),
    .result_we   (result_we)
  );

                                                                        
                                     
                                                                        
  integer cyc             = 0;
  integer pass_count      = 0;
  integer total_count     = 0;
  integer total_op_cycles = 0;
  integer op_count        = 0;
  integer fatal           = 0;

  always #5 clk = ~clk;
  always @(posedge clk) cyc = cyc + 1;

  task chk(input cond, input [511:0] label);
    begin
      total_count = total_count + 1;
      if (cond === 1'b1)
        pass_count = pass_count + 1;
      else
        $display("FAIL [%0s] at cyc=%0d", label, cyc);
    end
  endtask

                                                                        
                                
    
                                                                          
                                                                       
                                                                        
  reg [31:0] ma [0:255];
  reg [31:0] mb [0:255];
  reg [31:0] mm [0:255];
  reg [31:0] mr [0:255];

  reg [7:0] aq = 8'h00;
  reg [7:0] bq = 8'h00;
  reg [7:0] mq = 8'h00;

  always @(negedge clk) begin
    opa_data <= ma[aq];  aq <= opa_addr;
    opb_data <= mb[bq];  bq <= opb_addr;
    opm_data <= mm[mq];  mq <= opm_addr;
  end

  always @(negedge clk)
    if (result_we === 1'b1)
      mr[result_addr] = result_data;

                                                                        
            
                                                                        
  integer      vlen [0:NCASE-1];
  reg [VW-1:0] va   [0:NCASE-1];
  reg [VW-1:0] vb   [0:NCASE-1];
  reg [VW-1:0] vm   [0:NCASE-1];
  reg [VW-1:0] ve   [0:NCASE-1];

  task load_vectors;
    begin
                                                                
      vlen[0] = 1;
      va[0] = 96'h000000000000000000000009;
      vb[0] = 96'h000000000000000000000007;
      vm[0] = 96'h000000000000000000000013;
      ve[0] = 96'h000000000000000000000001;
                                                                  
      vlen[1] = 1;
      va[1] = 96'h00000000000000000000000b;
      vb[1] = 96'h000000000000000000000002;
      vm[1] = 96'h000000000000000000000011;
      ve[1] = 96'h000000000000000000000005;
                                                                
      vlen[2] = 1;
      va[2] = 96'h000000000000000000000007;
      vb[2] = 96'h000000000000000000000009;
      vm[2] = 96'h000000000000000000000013;
      ve[2] = 96'h000000000000000000000001;
                                                                  
      vlen[3] = 1;
      va[3] = 96'h000000000000000000000002;
      vb[3] = 96'h00000000000000000000000a;
      vm[3] = 96'h00000000000000000000000b;
      ve[3] = 96'h000000000000000000000005;
                                                                            
      vlen[4] = 3;
      va[4] = 96'h000000000000000000000001;
      vb[4] = 96'h000000000000000000004000;
      vm[4] = 96'h01ffffffffffffffffffffff;
      ve[4] = 96'h000000000000000000000080;
    end
  endtask

  function [31:0] wordof(input [VW-1:0] v, input integer len, input integer i);
    begin
      wordof = v[32*(len-1-i) +: 32];
    end
  endfunction

                                                                        
              
                                                                        
                                                                           
                                                                               
                                                        
  task run_op(input [7:0] len, output integer lat);
    integer t0, guard;
    begin
      length    = len;
      calculate = 1'b1;
      @(negedge clk);
      t0        = cyc;
      calculate = 1'b0;
      @(negedge clk);
      guard = 0;
      while (ready !== 1'b1 && guard < OP_CYCLE_CAP) begin
        @(negedge clk);
        guard = guard + 1;
      end
      if (ready === 1'b1)
        lat = cyc - t0;
      else
        lat = -1;
    end
  endtask

                                                                        
             
                                                                        
  task run_case(input integer k);
    integer i, len, lat;
    reg     ok;
    begin
      len = vlen[k];
      for (i = 0; i < 256; i = i + 1) begin
        ma[i] = 32'ha5a5a5a5;
        mb[i] = 32'h5a5a5a5a;
        mm[i] = 32'h3c3c3c3d;
        mr[i] = RESULT_SENTINEL;
      end
      for (i = 0; i < len; i = i + 1) begin
        ma[i] = wordof(va[k], len, i);
        mb[i] = wordof(vb[k], len, i);
        mm[i] = wordof(vm[k], len, i);
      end

      run_op(len[7:0], lat);

      if (lat < 0) begin
        chk(1'b0, "op did not complete");
        fatal = 1;
      end else begin
        ok = 1'b1;
        for (i = 0; i < len; i = i + 1)
          if (mr[i] !== wordof(ve[k], len, i)) begin
            ok = 1'b0;
            $display("MISMATCH case %0d len=%0d word %0d expected %08x got %08x",
                     k, len, i, wordof(ve[k], len, i), mr[i]);
          end
        chk(ok, "result words");
        $display("case %0d len=%0d cycles=%0d", k, len, lat);

        total_op_cycles = total_op_cycles + lat;
        op_count        = op_count + 1;
      end
    end
  endtask

                                                                        
         
                                                                        
  integer k;

  initial begin : main
    load_vectors;
    for (k = 0; k < 256; k = k + 1) begin
      ma[k] = 32'h0; mb[k] = 32'h0; mm[k] = 32'h0; mr[k] = RESULT_SENTINEL;
    end

                 
    reset_n = 1'b0;
    @(negedge clk);
    @(negedge clk);
    chk(ready === 1'b0,     "ready low while reset asserted");
    chk(result_we === 1'b0, "result_we low while reset asserted");
    @(negedge clk);
    reset_n = 1'b1;
    @(negedge clk);
    chk(ready === 1'b1, "ready high one rising edge after reset release");

                                      
    for (k = 0; k < NCASE && fatal == 0; k = k + 1)
      run_case(k);

    $display("smoke: %0d of %0d checks passed", pass_count, total_count);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
    $finish;
  end

  initial begin : watchdog
    #WATCHDOG_NS;
    $display("FAIL [watchdog] at cyc=%0d", cyc);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count + 1);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
    $finish;
  end

endmodule
