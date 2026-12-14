                                                                        
                                                                         
                                                                
  
                                                                        
                  
                                                                        
                                                                         
                                                                      
                                                                        
                                                                      
                         
  
                                                                      
                                                                  
                                                                     
                                                                        
                                                                   
                                                                   
                                                                       
                                                                      
                                                                       
                                                                      
                                                              
                                                    
  
                                                                        
                    
                                                                        
                                                           
                                                                        
                                                                         
                                                                       
                                                                       
                                                                         
                                                                    
                
  
                                                                        
                                                                        
                                                        
                        
  
                                                                        
                    
                                                                        
                                                                         
                                                                         
                                                                    
                                                                      
                                                                      
                                                         
  
                                                                      
                                                                       
                                                                         
                                                              
                                                                    
                                                                      
                                                                   
          
  
                                                           
                                                                  
                                                                        
                                                                       
                                                                       
             
                                                             
                                                                         
                                                                      
                                                                       
                                                     
  
                                                                   
                                                                        
                                                                        
                                                                     
                                                                        
                                                                       
  
                                                                        
                              
                                                                        
                                                                     
                  
  
                                                                        
                                                                        
                                                                        
                                   
                                                                        

`timescale 1ns/1ps
`default_nettype wire

module smoke_tb;

                                                                        
                                             
                                                                        
  localparam DW    = 64;
  localparam AW    = 5;
  localparam DEPTH = 1 << AW;               

                                         
  localparam OP_MAX   = 64;                                              
  localparam INIT_MAX = 1024;                                          
  localparam LAT_MAX  = 4;                                                          

                                                                        
                    
                                                                        
  reg              clk;
  reg              rst;
  reg  [AW-1:0]    write_addr;
  reg  [DW-1:0]    write_data;
  reg              write_delete;
  reg              write_enable;
  wire             write_busy;
  reg  [DW-1:0]    compare_data;
  wire [DEPTH-1:0] match_many;
  wire [DEPTH-1:0] match_single;
  wire [AW-1:0]    match_addr;
  wire             match;

  cam dut (
    .clk          (clk),
    .rst          (rst),
    .write_addr   (write_addr),
    .write_data   (write_data),
    .write_delete (write_delete),
    .write_enable (write_enable),
    .write_busy   (write_busy),
    .compare_data (compare_data),
    .match_many   (match_many),
    .match_single (match_single),
    .match_addr   (match_addr),
    .match        (match)
  );

  initial clk = 1'b0;
  always #5 clk = ~clk;                               

                                                                        
                
                                                                        
  integer total, errors, op_count, total_op_cycles;
  integer i, gi, lat, opc, ninit;

  task chk(input cond, input [63*8-1:0] what);
    begin
      total = total + 1;
      if (cond !== 1'b1) begin
        errors = errors + 1;
        $display("FAIL [%0t] %0s", $time, what);
      end
    end
  endtask

                                                                        
                                                             
                                                                        
  reg [DW-1:0]    g_val [0:DEPTH-1];
  reg             g_occ [0:DEPTH-1];

  reg              e_match;
  reg [DEPTH-1:0]  e_many;
  reg [DEPTH-1:0]  e_single;
  reg [AW-1:0]     e_addr;

  task expect_from_golden(input [DW-1:0] q);
    begin
      e_many = {DEPTH {1'b0} };
      for (gi = 0; gi < DEPTH; gi = gi + 1)
        if (g_occ[gi] === 1'b1 && g_val[gi] === q) e_many[gi] = 1'b1;
      e_match  = |e_many;
      e_addr   = {AW {1'b0} };
      e_single = {DEPTH {1'b0} };
      for (gi = DEPTH-1; gi >= 0; gi = gi - 1)                                  
        if (e_many[gi] === 1'b1) begin
          e_addr       = gi[AW-1:0];
          e_single     = {DEPTH {1'b0} };
          e_single[gi] = 1'b1;
        end
    end
  endtask

                                                                       
                                                                    
  function outs_ok;
    begin
      if (e_match === 1'b1)
        outs_ok = (match        === 1'b1)     &&
                  (match_many   === e_many)   &&
                  (match_single === e_single) &&
                  (match_addr   === e_addr);
      else
        outs_ok = (match      === 1'b0) &&
                  (match_many === {DEPTH {1'b0} });
    end
  endfunction

                                                                        
                     
                                                                        
  task search(input [DW-1:0] q, input [63*8-1:0] what);
    reg previous_match, previous_busy, query_held;
    reg [DEPTH-1:0] previous_many, previous_single;
    reg [AW-1:0] previous_addr;
    begin
      expect_from_golden(q);
      previous_match = match;
      previous_many = match_many;
      previous_single = match_single;
      previous_addr = match_addr;
      previous_busy = write_busy;
      compare_data = q;
      #1;
      query_held = (match === previous_match) &&
          (match_many === previous_many) && (write_busy === previous_busy) &&
          ((previous_match !== 1'b1) ||
           ((match_single === previous_single) && (match_addr === previous_addr)));
      @(posedge clk);                                     
      @(negedge clk);                                       
      lat = 1;
      while (lat < LAT_MAX && outs_ok() !== 1'b1) begin
        @(posedge clk);
        @(negedge clk);
        lat = lat + 1;
      end
      chk(outs_ok(), what);
      chk(lat == 1 && query_held, "search latency is exactly one clock");
      op_count        = op_count + 1;
      total_op_cycles = total_op_cycles + lat;
    end
  endtask

                                                                         
                                                                       
                                                                         
                        
  task wr_op(input [AW-1:0] a, input [DW-1:0] d, input del,
             input [63*8-1:0] what);
    begin
      write_addr   = a;
      write_data   = d;
      write_delete = del;
      write_enable = 1'b1;
      @(posedge clk);                                                        
      @(negedge clk);
      write_enable = 1'b0;
      opc = 0;
      while (write_busy === 1'b1 && opc < OP_MAX) begin
        @(posedge clk);
        @(negedge clk);
        opc = opc + 1;
      end
      chk(write_busy === 1'b0, what);
      @(posedge clk);                                                 
      @(negedge clk);
      if (del === 1'b1) g_occ[a] = 1'b0;
      else begin g_occ[a] = 1'b1; g_val[a] = d; end
    end
  endtask

  task fill_row(input [AW-1:0] a, input [DW-1:0] d, input [63*8-1:0] what);
    begin wr_op(a, d, 1'b0, what); end
  endtask

  task del_row(input [AW-1:0] a, input [63*8-1:0] what);
    begin wr_op(a, {DW {1'b0} }, 1'b1, what); end
  endtask

  task emit_metrics(input integer extra_total, input integer extra_err);
    begin
      $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
      $display("IC_ATLAS_METRIC=total_count=%0d", total + extra_total);
      $display("IC_ATLAS_METRIC=errors=%0d", errors + extra_err);
      $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
      $display("IC_ATLAS_METRIC=op_count=%0d", (op_count == 0) ? 1 : op_count);
    end
  endtask

  initial begin : watchdog
    #400000;
    $display("FAIL: simulation timeout -- an operation never released write_busy,");
    $display("      or the clock/reset handshake never completed.");
    emit_metrics(1, 1);
    $display("Failed");
    $finish;
  end

                                                                        
         
                                                                        
  initial begin : main
    rst          = 1'b1;
    write_addr   = {AW {1'b0} };
    write_data   = {DW {1'b0} };
    write_delete = 1'b0;
    write_enable = 1'b0;
    compare_data = {DW {1'b1} };                                                
    total = 0; errors = 0; op_count = 0; total_op_cycles = 0;
    for (gi = 0; gi < DEPTH; gi = gi + 1) begin
      g_occ[gi] = 1'b0; g_val[gi] = {DW {1'b0} };
    end

    @(negedge clk);                                                         
    compare_data = {DW {1'b0} };                                              
    @(negedge clk);

                                                                      
                                  
                                                                      
    chk(write_busy === 1'b1, "1: write_busy reads 1 while rst is asserted");
    chk(match      === 1'b0, "1: match reads 0 while rst is asserted");
    chk(match_many === {DEPTH {1'b0} },
        "1: match_many reads all-zeros while rst is asserted");

    rst = 1'b0;
                                                                         
                                                                          
                                                                       
                                                                        
                                                             
    @(posedge clk); @(negedge clk);
    ninit = 0;
    while (write_busy === 1'b1 && ninit < INIT_MAX) begin
      @(posedge clk); @(negedge clk); ninit = ninit + 1;
    end
    chk(write_busy === 1'b0, "1: initialisation finishes within the cycle bound");
    @(posedge clk); @(negedge clk);
    $display("INFO: initialisation took %0d cycles (bound is %0d)", ninit, INIT_MAX);

                                                                       
                                                              
    search(64'h0, "2: search 0 on an empty table misses");
    search(64'h0123_4567_89AB_CDEF, "2: search a published value on an empty table misses");

                                                                      
                                                
                                                                      
    fill_row(5'd0, 64'h0123_4567_89AB_CDEF, "3: write row 0 completes in bound");
    fill_row(5'd1, 64'h1111_1111_1111_1111, "3: write row 1 completes in bound");
    fill_row(5'd2, 64'h2222_2222_2222_2222, "3: write row 2 completes in bound");
    search(64'h0123_4567_89AB_CDEF, "3: row 0 hit, match_many one-hot at bit 0");
    search(64'h1111_1111_1111_1111, "3: row 1 hit, match_many one-hot at bit 1");
    search(64'h2222_2222_2222_2222, "3: row 2 hit, match_many one-hot at bit 2");

                                                
    search(64'h3333_3333_3333_3333, "4: a value that was never written misses");

                                                                          
                                              
    search(64'h1111_1111_1111_1110, "4: published value with nibble 0 changed misses");
    search(64'h1111_1111_1111_1112, "4: published value with bit 0 changed misses");
    search(64'h9111_1111_1111_1111, "4: published value with bit 63 changed misses");

                                                                      
                                                         
                                                                      
    fill_row(5'd22, 64'h2222_2222_2222_2222, "5: write duplicate at row 22 completes in bound");
    search(64'h2222_2222_2222_2222,
           "5: duplicate set {2,22}: match_many has both bits, priority row 2");
    del_row(5'd2, "5: delete row 2 completes in bound");
    search(64'h2222_2222_2222_2222,
           "5: with row 2 deleted, priority moves to row 22");
    del_row(5'd22, "5: delete row 22 completes in bound");
    search(64'h2222_2222_2222_2222, "5: duplicate set is now empty, so the value misses");

                                                                      
                                               
                                                                      
    del_row(5'd0, "6: delete row 0 completes in bound");
    search(64'h0123_4567_89AB_CDEF, "6: the deleted value misses");
    search(64'h1111_1111_1111_1111, "6: row 1 was not disturbed by the delete");
    del_row(5'd0, "6: delete of an already-empty row completes in bound");
    search(64'h1111_1111_1111_1111, "6: delete of an empty row disturbed nothing");

                                                                          
                                                                        
    wr_op(5'd1, 64'h1111_1111_1111_1112, 1'b1,
          "6: delete carrying unrelated write_data completes in bound");
    search(64'h1111_1111_1111_1111, "6: row 1 was deleted");
    search(64'h1111_1111_1111_1112, "6: the write_data of a delete was not stored");

                                                                      
                                                                     
                                                       
                                                                      
    fill_row(5'd0, 64'd0, "7: write value 0 to row 0 completes in bound");
    fill_row(5'd1, 64'd1, "7: write value 1 to row 1 completes in bound");
    fill_row(5'd2, 64'd2, "7: write value 2 to row 2 completes in bound");
    search(64'd0, "7: value 0 hits row 0 -- a stored zero is not an empty entry");
    search(64'd1, "7: value 1 hits row 1");
    search(64'd2, "7: value 2 hits row 2");
    del_row(5'd1, "7: delete row 1 completes in bound");
    search(64'd0, "7: row 0 survived the delete of row 1");
    search(64'd1, "7: row 1 is empty, so value 1 misses");
    search(64'd2, "7: row 2 survived the delete of row 1");

                                                                      
                                                    
                                                                      
    fill_row(5'd2, 64'd3, "8: overwrite row 2 completes in bound");
    search(64'd2, "8: the overwritten value is gone");
    search(64'd3, "8: the new value hits row 2");

                                                                      
                                                
                                                                      
    write_enable = 1'b0;
    write_addr   = 5'd9;
    write_data   = 64'h1111_1111_1111_1113;                              
    write_delete = 1'b0;
    repeat (6) begin @(posedge clk); @(negedge clk); end
    chk(write_busy === 1'b0, "9: write_busy stays 0 while write_enable is low");
    search(64'h1111_1111_1111_1113, "9: nothing was stored while write_enable was low");
    write_delete = 1'b1;
    write_addr   = 5'd0;
    repeat (6) begin @(posedge clk); @(negedge clk); end
    write_delete = 1'b0;
    search(64'd0, "9: row 0 survived write_delete high while write_enable was low");

                                                                      
                                                                  
                                                                      
    search(64'd0, "10: held compare_data still hits on the next cycle");
    search(64'd0, "10: held compare_data still hits a cycle later");

                                                                      
                                       
                                                                      
    rst = 1'b1;
    repeat (3) begin @(posedge clk); @(negedge clk); end
    chk(write_busy === 1'b1, "11: write_busy reads 1 while rst is asserted");
    rst = 1'b0;
    @(posedge clk); @(negedge clk);                                      
    ninit = 0;
    while (write_busy === 1'b1 && ninit < INIT_MAX) begin
      @(posedge clk); @(negedge clk); ninit = ninit + 1;
    end
    chk(write_busy === 1'b0, "11: re-initialisation finishes within the cycle bound");
    @(posedge clk); @(negedge clk);
    for (gi = 0; gi < DEPTH; gi = gi + 1) g_occ[gi] = 1'b0;
    search(64'd0, "11: reset emptied every entry, so value 0 misses");
    search(64'd3, "11: reset emptied every entry, so the last written value misses");
    fill_row(5'd31, 64'h0123_4567_89AB_CDEF, "11: first write after reset completes in bound");
    search(64'h0123_4567_89AB_CDEF, "11: row 31 hit, match_addr = 31");

                                                                      
    emit_metrics(0, 0);
    if (errors == 0) $display("Passed %0d/%0d", total, total);
    else             $display("Failed %0d/%0d", total - errors, total);
    $finish;
  end

endmodule

`default_nettype wire

                                                                        
                 
                                                                        
