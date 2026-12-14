                                                                        
                                                                           
                                                                  
                                                                         
                                                                       
  
                                                                        
               
                                                                        
                                                                          
                                                                         
  
                                                                   
                                                         
                                          
                                    
                                                                   
                               
                                                                     
                                                                     
  
                                                                     
                                                                      
                                                                      
                                                                         
                                                                    
                                        
  
                                                                        
                                        
                                                                        
                                                                     
                                                                
                                                                        
                                                           
                                                            
                                                                    
                                                                       
                                                                     
                                                                     
                                                                         
                                                                    
                                                                      
                                                                       
                                                                   
                                             
                                                                
                                                            
                                                                   
                                                                       
                                                                    
                                                  
  
                                                                        
                    
                                                                        
                                                                         
                                                                         
                                                                    
                                                 
  
                                                                      
                                                                       
                                                                         
                                                              
                                                                    
                                                                      
                                                                   
          
  
                                                           
                                                                  
                                                                        
                                                                       
                                                                       
             
                                                             
                                                                         
                                                                      
                                                                       
                                                     
  
                                                                   
                                                                        
                                                                         
                                                                       
                                                                        
                                                                 
                                                                  
                                                          
                                                                        

`timescale 1ns/1ps
`default_nettype wire                                                           

module reference_tb;

                                                                        
                                                                       
                                                                        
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
  integer i, j, k, gi, lat, opc, ninit;
  reg [63:0] dg;                                                        
  reg [63:0] xs;                                        
  reg [63:0] d0, d1, d2, qv;
  reg [DW-1:0] pool [0:3];
  reg [DW-1:0] tmpv;
  reg          any_occ;
                                              
  integer grading_count=0;
  integer grading_passed=0;
  integer grading_total_before=0;
  integer grading_errors_before=0;
  reg grading_complete=1'b1;
  reg [8*40-1:0] grading_member;
  task grading_end(input [8*40-1:0] group_id, input [8*40-1:0] member_id, input integer expected_checks);
    reg passed;
    begin
      passed=(total-grading_total_before==expected_checks && errors==grading_errors_before);
      if (total-grading_total_before!=expected_checks) grading_complete=1'b0;
      grading_count=grading_count+1;
      if (passed) grading_passed=grading_passed+1;
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":%0s}",group_id,member_id,passed ? "true" : "false");
      grading_total_before=total;
      grading_errors_before=errors;
    end
  endtask
                                            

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
      e_many = {DEPTH{1'b0}};
      for (gi = 0; gi < DEPTH; gi = gi + 1)
        if (g_occ[gi] === 1'b1 && g_val[gi] === q) e_many[gi] = 1'b1;
      e_match  = |e_many;
      e_addr   = {AW{1'b0}};
      e_single = {DEPTH{1'b0}};
      for (gi = DEPTH-1; gi >= 0; gi = gi - 1)                                  
        if (e_many[gi] === 1'b1) begin
          e_addr             = gi[AW-1:0];
          e_single           = {DEPTH{1'b0}};
          e_single[gi]       = 1'b1;
        end
    end
  endtask

                                                                    
                                                                  
                                              
  function outs_ok;
    begin
      if (e_match === 1'b1)
        outs_ok = (match       === 1'b1)     &&
                  (match_many  === e_many)   &&
                  (match_single === e_single) &&
                  (match_addr  === e_addr);
      else
        outs_ok = (match      === 1'b0) &&
                  (match_many === {DEPTH{1'b0}});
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

                                                                     
                                                        
  task search_quiet(input [DW-1:0] q);
    begin
      expect_from_golden(q);
      compare_data = q;
      @(posedge clk);
      @(negedge clk);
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
    begin wr_op(a, {DW{1'b0}}, 1'b1, what); end
  endtask

                                                                         
                                                
  task do_reset(input integer edges, input [63*8-1:0] what);
    begin
      rst = 1'b1;
      for (i = 0; i < edges; i = i + 1) begin @(posedge clk); @(negedge clk); end
      chk(write_busy === 1'b1, "write_busy reads 1 while rst is asserted");
      rst = 1'b0;
                                                                     
                                                                       
                                                                        
                                                                         
                                                                        
      @(posedge clk);
      @(negedge clk);
      ninit = 0;
      while (write_busy === 1'b1 && ninit < INIT_MAX) begin
        @(posedge clk);
        @(negedge clk);
        ninit = ninit + 1;
      end
      chk(write_busy === 1'b0, what);
      @(posedge clk);
      @(negedge clk);
      for (gi = 0; gi < DEPTH; gi = gi + 1) g_occ[gi] = 1'b0;
    end
  endtask

                                                                        
                                                                   
                                                                        
  function [63:0] xs64(input [63:0] s);
    reg [63:0] x;
    begin
      x    = s;
      x    = x ^ (x << 13);
      x    = x ^ (x >> 7);
      x    = x ^ (x << 17);
      xs64 = x;
    end
  endfunction

  task nxt(output [63:0] v);
    begin xs = xs64(xs); v = xs; end
  endtask

  function [63:0] rotl7(input [63:0] x);
    begin rotl7 = (x << 7) | (x >> 57); end
  endfunction

                                                    
  task dg_step(input [63:0] q);
    begin
      dg = rotl7(dg) ^ q;
      dg = rotl7(dg) ^ {26'd0, e_match, e_addr, e_many};
    end
  endtask

  task search_dg(input [DW-1:0] q, input [63*8-1:0] what);
    begin
      search(q, what);
      dg_step(q);                                                                 
    end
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
    #4000000;
    $display("FAIL: global simulation timeout");
    emit_metrics(1, 1);
    $display("Failed");
    $finish;
  end

                                                                        
         
                                                                        
  initial begin : main
    rst          = 1'b1;
    write_addr   = {AW{1'b0}};
    write_data   = {DW{1'b0}};
    write_delete = 1'b0;
    write_enable = 1'b0;
    compare_data = {DW{1'b1}};                                                
    total = 0; errors = 0; op_count = 0; total_op_cycles = 0;
    dg    = 64'd0;
    for (gi = 0; gi < DEPTH; gi = gi + 1) begin g_occ[gi] = 1'b0; g_val[gi] = {DW{1'b0}}; end
    pool[0] = 64'hA5A5A5A5A5A5A5A5;
    pool[1] = 64'h0000_0000_0000_0001;
    pool[2] = 64'hFFFF_FFFF_0000_0000;
    pool[3] = 64'h0123_4567_89AB_CDEF;

    @(negedge clk);                                                         
    compare_data = {DW{1'b0}};                                              
    @(negedge clk);

                                                                      
                                    
                                                                      
    chk(write_busy === 1'b1, "A1: write_busy reads 1 while rst is asserted");
    chk(match === 1'b0, "A2: match reads 0 while rst is asserted");
    chk(match_many === {DEPTH{1'b0}}, "A2: match_many reads all-zeros while rst is asserted");

    rst = 1'b0;
    @(posedge clk); @(negedge clk);                                      
    ninit = 0;
    while (write_busy === 1'b1 && ninit < INIT_MAX) begin
      @(posedge clk); @(negedge clk); ninit = ninit + 1;
    end
    chk(write_busy === 1'b0, "A3: initialisation finishes within the cycle bound");
    @(posedge clk); @(negedge clk);

                                                                       
                                                               
    search(64'h0, "A4: search 0 on an empty table misses");
    search(64'hFFFF_FFFF_FFFF_FFFF, "A4: search all-ones on an empty table misses");
    search(pool[3], "A4: search an arbitrary value on an empty table misses");

                                                  
    fill_row(5'd0, pool[3], "A5: first post-reset write completes");
    search(pool[3], "A5: first post-reset write is searchable");
                                                
    grading_end("F01_reset_initialization", "initial_state", 13);
                                              

                                                                      
                                                             
                                                                    
                                                                      
    fill_row(5'd1, 64'h1111_1111_1111_1111, "B1: write row 1 completes");
    fill_row(5'd2, 64'h2222_2222_2222_2222, "B1: write row 2 completes");
    search(64'h0123_4567_89AB_CDEF, "B1: row 0 hit, one-hot at 0");
    search(64'h1111_1111_1111_1111, "B1: row 1 hit, one-hot at 1");
    search(64'h2222_2222_2222_2222, "B1: row 2 hit, one-hot at 2");
    search(64'h3333_3333_3333_3333, "B2: absent value misses");

                                                                  
    search(64'h0, "B3: zero still misses while rows 0..2 hold non-zero values");
    fill_row(5'd7, 64'h0, "B4: write value zero to row 7 completes");
    search(64'h0, "B4: zero now hits exactly row 7");
    del_row(5'd7, "B4: delete row 7 completes");
    search(64'h0, "B4: zero misses again once row 7 is empty");

                                                                        
                                                               
    search(64'h1111_1111_1111_1110, "B5: stored value with bit 0 cleared misses");
    search(64'h1111_1111_1111_1113, "B5: stored value with bit 1 set misses");
    search(64'h1111_1111_9111_1111, "B5: stored value with bit 31 flipped misses");
    search(64'h9111_1111_1111_1111, "B5: stored value with bit 63 flipped misses");
    search(64'h1111_1111_1111_1101, "B5: stored value with bit 4 cleared misses");
                                                
    grading_end("F02_exact_equality", "directed_values", 28);
                                              

                                                                      
                  
                                                                      
    del_row(5'd0, "C1: delete row 0 completes");
    search(64'h0123_4567_89AB_CDEF, "C1: deleted value misses");
    search(64'h1111_1111_1111_1111, "C2: delete left row 1 intact");
    search(64'h2222_2222_2222_2222, "C2: delete left row 2 intact");
    del_row(5'd0, "C3: delete of an already-empty row completes");
    search(64'h0123_4567_89AB_CDEF, "C3: delete of an empty row changed nothing");
    search(64'h1111_1111_1111_1111, "C3: delete of an empty row left row 1 intact");

                                                     
    wr_op(5'd1, 64'hDEAD_BEEF_DEAD_BEEF, 1'b1, "C4: delete carrying unrelated write_data completes");
    search(64'h1111_1111_1111_1111, "C4: row 1 was deleted");
    search(64'hDEAD_BEEF_DEAD_BEEF, "C4: the write_data of a delete was not stored anywhere");

                                             
    fill_row(5'd1, 64'h4444_4444_4444_4444, "C5: re-write of a deleted row completes");
    search(64'h4444_4444_4444_4444, "C5: re-written row 1 hits");
                                                
    grading_end("F03_deletion", "delete_semantics", 20);
                                              

                                                                      
                                                  
                                                                      
    fill_row(5'd22, 64'h2222_2222_2222_2222, "D1: duplicate at row 22 completes");
    search(64'h2222_2222_2222_2222, "D1: duplicate set {2,22}, priority row 2");
    fill_row(5'd31, 64'h2222_2222_2222_2222, "D2: duplicate at row 31 completes");
    fill_row(5'd3,  64'h2222_2222_2222_2222, "D2: duplicate at row 3 completes");
    search(64'h2222_2222_2222_2222, "D2: duplicate set {2,3,22,31}, priority row 2");
    del_row(5'd2, "D3: delete the lowest duplicate completes");
    search(64'h2222_2222_2222_2222, "D3: priority moves to row 3");
    del_row(5'd3, "D3: delete the new lowest duplicate completes");
    search(64'h2222_2222_2222_2222, "D3: priority moves to row 22");
    del_row(5'd22, "D3: delete row 22 completes");
    search(64'h2222_2222_2222_2222, "D4: only row 31 left -- the top row is reachable");
    del_row(5'd31, "D4: delete row 31 completes");
    search(64'h2222_2222_2222_2222, "D4: duplicate set now empty");

                                                        
    fill_row(5'd0,  64'h5555_0000_5555_0000, "D5: write row 0 completes");
    fill_row(5'd31, 64'h5555_0000_5555_0000, "D5: write row 31 completes");
    search(64'h5555_0000_5555_0000, "D5: duplicate set {0,31}, priority row 0");
    del_row(5'd0, "D5: delete row 0 completes");
    search(64'h5555_0000_5555_0000, "D5: only row 31 left, match_addr = 31");
    del_row(5'd31, "D5: delete row 31 completes");
                                                
    grading_end("F04_lowest_priority", "duplicate_sets", 27);
                                              

                                                                      
                                                      
                                                                      
    fill_row(5'd12, 64'h6666_6666_6666_6666, "E1: write row 12 completes");
    search(64'h6666_6666_6666_6666, "E1: row 12 hit");
    fill_row(5'd12, 64'h7777_7777_7777_7777, "E1: overwrite row 12 completes");
    search(64'h6666_6666_6666_6666, "E1: the overwritten value is gone");
    search(64'h7777_7777_7777_7777, "E1: the new value hits row 12");
    fill_row(5'd12, 64'h7777_7777_7777_7777, "E2: write the same value again completes");
    search(64'h7777_7777_7777_7777, "E2: row 12 still hits exactly once");
                                                
    grading_end("F05_overwrite", "replacement", 11);
                                              

                                                                      
                                                
                                                                      
    do_reset(3, "F0: reset before the occupancy sweep finishes initialisation");
    for (i = 0; i < DEPTH; i = i + 1)
      fill_row(i[AW-1:0], (64'h5A5A_0000_0000_0000 | i) ^ 64'h0123_4567_89AB_CDEF,
               "F1: occupancy fill completes");
    for (i = 0; i < DEPTH; i = i + 1)
      search((64'h5A5A_0000_0000_0000 | i) ^ 64'h0123_4567_89AB_CDEF,
             "F1: every one of the 32 occupied rows hits alone");
    search(64'h5A5A_0000_0000_0020 ^ 64'h0123_4567_89AB_CDEF,
           "F1: the value one past the last filled row misses");
                                                
    grading_end("F06_full_occupancy", "all_rows", 100);
                                              

                                                                      
                            
                                                                      
    do_reset(2, "G0: reset before the protocol corners finishes initialisation");

                                                                      
                                                                    
                                                 
    fill_row(5'd5, 64'h8888_0000_8888_0000, "G1: row 5 seeded");
    write_addr   = 5'd9;
    write_data   = 64'h9999_0000_9999_0000;
    write_delete = 1'b0;
    write_enable = 1'b1;
    @(posedge clk);                                        
    @(negedge clk);
    write_enable = 1'b1;                                                       
    opc = 0;
    while (write_busy === 1'b1 && opc < OP_MAX) begin
      @(posedge clk); @(negedge clk); opc = opc + 1;
    end
    write_enable = 1'b0;                                                           
    chk(write_busy === 1'b0, "G1: the accepted operation completed within the bound");
    @(posedge clk); @(negedge clk);
    g_occ[9] = 1'b1; g_val[9] = 64'h9999_0000_9999_0000;
    search(64'h9999_0000_9999_0000, "G1: the accepted write landed at row 9");
    search(64'h8888_0000_8888_0000, "G1: row 5 untouched by the in-flight offer");
                                                
    grading_end("F07_write_protocol", "busy_offer", 8);
                                              

                                                                       
                                                            
    expect_from_golden(64'h8888_0000_8888_0000);                           
    compare_data = 64'h8888_0000_8888_0000;
    @(posedge clk); @(negedge clk);
    chk(outs_ok(), "G2: row 5 hits before the in-flight write");
    write_addr   = 5'd18;
    write_data   = 64'hAAAA_0000_AAAA_0000;
    write_delete = 1'b0;
    write_enable = 1'b1;
    @(posedge clk); @(negedge clk);
    write_enable = 1'b0;
    opc = 0; k = 0;
    while (write_busy === 1'b1 && opc < OP_MAX) begin
      if (match !== 1'b1 || match_many[5] !== 1'b1) k = k + 1;
      @(posedge clk); @(negedge clk); opc = opc + 1;
    end
    chk(write_busy === 1'b0, "G2: the in-flight write completed within the bound");
    chk(k == 0, "G2: row 5 answered correctly throughout the in-flight write");
    @(posedge clk); @(negedge clk);
    g_occ[18] = 1'b1; g_val[18] = 64'hAAAA_0000_AAAA_0000;
    search(64'hAAAA_0000_AAAA_0000, "G2: the in-flight write committed at row 18");

    expect_from_golden(64'h8888_0000_8888_0000);
    compare_data = 64'h8888_0000_8888_0000;
    @(posedge clk); @(negedge clk);
    write_addr   = 5'd18;
    write_data   = {DW{1'b0}};
    write_delete = 1'b1;
    write_enable = 1'b1;
    @(posedge clk); @(negedge clk);
    write_enable = 1'b0;
    opc = 0; k = 0;
    while (write_busy === 1'b1 && opc < OP_MAX) begin
      if (match !== 1'b1 || match_many[5] !== 1'b1) k = k + 1;
      @(posedge clk); @(negedge clk); opc = opc + 1;
    end
    chk(write_busy === 1'b0, "G2: the in-flight delete completed within the bound");
    chk(k == 0, "G2: row 5 answered correctly throughout the in-flight delete");
    @(posedge clk); @(negedge clk);
    g_occ[18] = 1'b0;
    search(64'hAAAA_0000_AAAA_0000, "G2: the in-flight delete committed at row 18");
                                                
    grading_end("F07_write_protocol", "untargeted_rows", 9);
                                              

                                                                     
                             
    write_enable = 1'b0;
    write_addr   = 5'd13;
    write_data   = 64'hBBBB_0000_BBBB_0000;
    write_delete = 1'b0;
    repeat (6) begin @(posedge clk); @(negedge clk); end
    chk(write_busy === 1'b0, "G3: write_busy stays 0 while write_enable is low");
    search(64'hBBBB_0000_BBBB_0000, "G3: nothing was stored while write_enable was low");
    write_delete = 1'b1;
    write_addr   = 5'd5;
    repeat (6) begin @(posedge clk); @(negedge clk); end
    search(64'h8888_0000_8888_0000, "G3: row 5 survived write_delete high with enable low");
                                                
    grading_end("F07_write_protocol", "disabled_offer", 5);
                                              

                                                                     
    search(64'h8888_0000_8888_0000, "G4: held compare_data still hits on the next cycle");
    search(64'h8888_0000_8888_0000, "G4: held compare_data still hits a cycle later");
                                                
    grading_end("F07_write_protocol", "held_query", 4);
                                              

                                                         
    write_addr   = 5'd21;
    write_data   = 64'hCCCC_0000_CCCC_0000;
    write_delete = 1'b0;
    write_enable = 1'b1;
    @(posedge clk); @(negedge clk);
    write_enable = 1'b0;
    @(posedge clk); @(negedge clk);
    rst = 1'b1;
    @(posedge clk); @(negedge clk);
    chk(write_busy === 1'b1, "G5: write_busy reads 1 with rst asserted mid-operation");
    @(posedge clk); @(negedge clk);
    rst = 1'b0;
    @(posedge clk); @(negedge clk);                                      
    ninit = 0;
    while (write_busy === 1'b1 && ninit < INIT_MAX) begin
      @(posedge clk); @(negedge clk); ninit = ninit + 1;
    end
    chk(write_busy === 1'b0, "G5: initialisation after a mid-operation reset finishes in bound");
    @(posedge clk); @(negedge clk);
    for (gi = 0; gi < DEPTH; gi = gi + 1) g_occ[gi] = 1'b0;
    search(64'hCCCC_0000_CCCC_0000, "G5: the interrupted write left nothing behind");
    search(64'h8888_0000_8888_0000, "G5: reset cleared the previously written rows");
    search(64'h0, "G5: reset left every entry empty, so zero misses too");
    fill_row(5'd4, 64'hDDDD_0000_DDDD_0000, "G5: first write after a mid-operation reset completes");
    search(64'hDDDD_0000_DDDD_0000, "G5: the module works normally after a mid-operation reset");
                                                
    grading_end("F08_reset_abort", "interrupt_and_recover", 11);
                                              

                                                                      
                             
      
                                                                       
                                                                       
      
                                                                        
                       
                                                                          
                                                                    
                                                                         
                                                              
                                                                 
                                                                       
      
                                                                
                                                                      
    do_reset(2, "H0: reset before the randomised rounds finishes initialisation");
                                                
    grading_end("F01_reset_initialization", "before_random", 2);
                                              
    xs = 64'h2026_0820_0000_CA97;

    for (j = 0; j < 48; j = j + 1) begin
      nxt(d0); nxt(d1); nxt(d2);

      if (d0[1:0] == 2'd2)
        del_row(d0[6:2], "H: randomised delete completes");
      else if (d0[1:0] != 2'd3) begin
        if (d0[7] === 1'b1) tmpv = pool[d2[1:0]];
        else                tmpv = d1;
        fill_row(d0[6:2], tmpv, "H: randomised write completes");
      end

                  
      if (g_occ[d2[12:8]] === 1'b1) qv = g_val[d2[12:8]];
      else                          qv = d1;
      search_dg(qv, "H: randomised search of a table-derived value");

                  
      search_dg(d1 ^ 64'h8000_0000_0000_0001, "H: randomised search of a fresh value");

                  
      if (g_occ[d2[20:16]] === 1'b1) qv = g_val[d2[20:16]];
      else                           qv = d1;
      search_dg(qv ^ (64'd1 << d2[29:24]), "H: randomised single-bit-neighbour search");
                                                  
      $sformat(grading_member,"round_%0d",j);
      grading_end("F09_random_table_updates",grading_member,(d0[1:0]==2'd3) ? 6 : 7);
                                                
    end

                                                                      
                                                                      
                             
    any_occ = 1'b0;
    for (i = 0; i < DEPTH; i = i + 1)
      if (g_occ[i] === 1'b1) any_occ = 1'b1;
    chk(any_occ === 1'b1, "H: the randomised rounds left the table non-empty");
    k = 0;
    for (i = 0; i < DEPTH; i = i + 1)
      if (g_occ[i] === 1'b1) begin
        search_quiet(g_val[i]);
        if (outs_ok() !== 1'b1) k = k + 1;
      end
    chk(k == 0, "H: every row occupied after the randomised rounds reads back correctly");
                                                
    grading_end("F09_random_table_updates","final_table",2);
                                              

    $display("GOLDEN_DIGEST=%h", dg);

    emit_metrics(0, 0);
    if (errors == 0) $display("Passed %0d/%0d", total, total);
    else             $display("Failed %0d/%0d", total - errors, total);
                                                
    if (grading_complete && grading_count==61)
      $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}",grading_count,grading_passed);
                                              
    $finish;
  end

endmodule

`default_nettype wire

                                                                        
                     
                                                                        
