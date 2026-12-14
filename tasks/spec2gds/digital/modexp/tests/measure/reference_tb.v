                                                                        
                                                                     
                                       
  
                                                                         
                                                   
                                                                            
                                                                            
                                                         
  
                                                                             
                                                                         
                                                                            
                                                                              
                                                                           
                                                                        
  
                                                                        
                    
                                                                        
                                                                            
                                                                      
  
                                                                   
                                                                
                                                                    
                                                                    
                                                                     
  
                                                                              
                                                                               
                                                                            
                                                                             
                                                                        
                                                                      
                                                                             
                                                                          
  
                                                                             
                                                                
                                                                           
                                                                               
                                                                         
                                                                           
                                                                            
                                                                          
                                                                    
                                                                           
                                                                             
                                                       
  
                                                                         
                                                                           
                       
  
                                                                           
                                                                            
                                                                     
                                                                            
                                    
  
                                                                        
                                                             
                                                                        
                                           
  
                                                                               
                                        
  
                                                                            
                                            
                                                                            
                                                                           
                                         
                                                 
  
                                                                            
                                                                               
                                                                             
                                                                             
  
                                                       
                                            
  
                                                                           
                                                                
                                                                              
                                                       
  
                                                                           
                                                                          
                                                                        

`timescale 1ns/1ps
                                                             
`default_nettype wire

module reference_tb;

  localparam integer NCASE          = 25;
  localparam integer MAXL           = 16;
  localparam integer VW             = 512;               
  localparam integer OP_CYCLE_CAP   = 1800000;
  localparam integer COMPLETE_OPS   = NCASE + 3;
  localparam integer WATCHDOG_NS    = 10 * (COMPLETE_OPS * (OP_CYCLE_CAP + 16) + 64);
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
  integer width_op_cycles [1:16];
  integer width_op_count [1:16];

  task emit_montgomery_width_metrics;
    integer words;
    begin
      for (words = 1; words <= 16; words = words + 1) begin
        $display("IC_ATLAS_METRIC=montgomery_b%0d_total_op_cycles=%0d", 32 * words, width_op_cycles[words]);
        $display("IC_ATLAS_METRIC=montgomery_b%0d_op_count=%0d", 32 * words, width_op_count[words]);
      end
    end
  endtask
  integer fatal           = 0;

                                                                             
                                                                          
                                            
  reg [63:0] digest = 64'hcbf29ce484222325;

  always #5 clk = ~clk;
  always @(posedge clk) cyc = cyc + 1;

                                              
  integer grading_seen[0:35];
  integer grading_failed[0:35];
  integer grading_init;
  integer grading_member;
  initial begin
    for (grading_init=0; grading_init<36; grading_init=grading_init+1) begin
      grading_seen[grading_init]=0;
      grading_failed[grading_init]=0;
    end
  end
                                            
  task chk(input cond, input [511:0] label);
    begin
                                              
      case (label)
        "ready low while reset asserted": grading_member=0;
        "result_we low while reset asserted": grading_member=1;
        "ready high one rising edge after reset release": grading_member=2;
        "back to back op takes the same number of cycles": grading_member=28;
        "back to back op result": grading_member=29;
        "ready low while reset asserted mid op": grading_member=30;
        "ready high one rising edge after mid op reset": grading_member=31;
        "op accepted after a mid op reset": grading_member=32;
        "result after a mid op reset": grading_member=33;
        "result_we never asserted while ready is high": grading_member=34;
        "result_addr always below the operand length": grading_member=35;
        "op did not complete", "result words", "no result write above the operand length": grading_member=-2;
        default: grading_member=-1;
      endcase
      if (grading_member>=0) begin
        grading_seen[grading_member]=grading_seen[grading_member]+1;
        if (cond !== 1'b1) grading_failed[grading_member]=grading_failed[grading_member]+1;
      end else if (grading_member==-1) begin
        $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"UNKNOWN\",\"check_id\":\"unknown_original_label\",\"passed\":false}");
      end
                                            
      total_count = total_count + 1;
      if (cond === 1'b1)
        pass_count = pass_count + 1;
      else
        $display("FAIL [%0s] at cyc=%0d", label, cyc);
    end
  endtask

                                              
  task emit_functional_suite;
    integer member_index;
    integer members_passed;
    integer members_completed;
    reg member_passed;
    begin
      members_passed=0;
      members_completed=0;
      for (member_index=0; member_index<36; member_index=member_index+1) begin
        member_passed=(grading_seen[member_index]==1 && grading_failed[member_index]==0);
        if (grading_seen[member_index]==1) members_completed=members_completed+1;
        if (member_passed) members_passed=members_passed+1;
        case (member_index)
          0: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset\",\"check_id\":\"ready_asserted\",\"passed\":%0s}", member_passed ? "true" : "false");
          1: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset\",\"check_id\":\"write_enable_asserted\",\"passed\":%0s}", member_passed ? "true" : "false");
          2: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset\",\"check_id\":\"ready_released\",\"passed\":%0s}", member_passed ? "true" : "false");
          3: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_published_vectors\",\"check_id\":\"case_0\",\"passed\":%0s}", member_passed ? "true" : "false");
          4: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_published_vectors\",\"check_id\":\"case_1\",\"passed\":%0s}", member_passed ? "true" : "false");
          5: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_published_vectors\",\"check_id\":\"case_2\",\"passed\":%0s}", member_passed ? "true" : "false");
          6: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_published_vectors\",\"check_id\":\"case_3\",\"passed\":%0s}", member_passed ? "true" : "false");
          7: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_published_vectors\",\"check_id\":\"case_4\",\"passed\":%0s}", member_passed ? "true" : "false");
          8: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_5\",\"passed\":%0s}", member_passed ? "true" : "false");
          9: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_6\",\"passed\":%0s}", member_passed ? "true" : "false");
          10: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_7\",\"passed\":%0s}", member_passed ? "true" : "false");
          11: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_8\",\"passed\":%0s}", member_passed ? "true" : "false");
          12: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_9\",\"passed\":%0s}", member_passed ? "true" : "false");
          13: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_10\",\"passed\":%0s}", member_passed ? "true" : "false");
          14: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_11\",\"passed\":%0s}", member_passed ? "true" : "false");
          15: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_12\",\"passed\":%0s}", member_passed ? "true" : "false");
          16: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_13\",\"passed\":%0s}", member_passed ? "true" : "false");
          17: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_14\",\"passed\":%0s}", member_passed ? "true" : "false");
          18: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_15\",\"passed\":%0s}", member_passed ? "true" : "false");
          19: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_structural_corners\",\"check_id\":\"case_16\",\"passed\":%0s}", member_passed ? "true" : "false");
          20: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_random_vectors\",\"check_id\":\"case_17\",\"passed\":%0s}", member_passed ? "true" : "false");
          21: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_random_vectors\",\"check_id\":\"case_18\",\"passed\":%0s}", member_passed ? "true" : "false");
          22: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_random_vectors\",\"check_id\":\"case_19\",\"passed\":%0s}", member_passed ? "true" : "false");
          23: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_random_vectors\",\"check_id\":\"case_20\",\"passed\":%0s}", member_passed ? "true" : "false");
          24: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_random_vectors\",\"check_id\":\"case_21\",\"passed\":%0s}", member_passed ? "true" : "false");
          25: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_random_vectors\",\"check_id\":\"case_22\",\"passed\":%0s}", member_passed ? "true" : "false");
          26: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_random_vectors\",\"check_id\":\"case_23\",\"passed\":%0s}", member_passed ? "true" : "false");
          27: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_random_vectors\",\"check_id\":\"case_24\",\"passed\":%0s}", member_passed ? "true" : "false");
          28: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F05_back_to_back\",\"check_id\":\"same_latency\",\"passed\":%0s}", member_passed ? "true" : "false");
          29: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F05_back_to_back\",\"check_id\":\"result\",\"passed\":%0s}", member_passed ? "true" : "false");
          30: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F06_reset_abort\",\"check_id\":\"ready_asserted\",\"passed\":%0s}", member_passed ? "true" : "false");
          31: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F06_reset_abort\",\"check_id\":\"ready_released\",\"passed\":%0s}", member_passed ? "true" : "false");
          32: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F06_reset_abort\",\"check_id\":\"accept_next\",\"passed\":%0s}", member_passed ? "true" : "false");
          33: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F06_reset_abort\",\"check_id\":\"result_next\",\"passed\":%0s}", member_passed ? "true" : "false");
          34: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F07_result_protocol\",\"check_id\":\"write_enable\",\"passed\":%0s}", member_passed ? "true" : "false");
          35: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F07_result_protocol\",\"check_id\":\"address_bounds\",\"passed\":%0s}", member_passed ? "true" : "false");
        endcase
      end
      if (members_completed==36)
        $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":36,\"passed_count\":%0d}", members_passed);
    end
  endtask
                                            
  task fold(input [31:0] v);
    begin
      digest = (digest ^ {32'h0, v}) * 64'h00000100000001b3;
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

                                                                                  
                                                                          
  integer bad_we_ready = 0;
  integer bad_we_addr  = 0;

  always @(negedge clk)
    if (result_we === 1'b1) begin
      if (ready === 1'b1)                     bad_we_ready = bad_we_ready + 1;
      if (result_addr >= length)              bad_we_addr  = bad_we_addr  + 1;
      mr[result_addr] = result_data;
    end

                                                                        
                    
                                                                        
  integer        vlen [0:NCASE-1];
  reg [VW-1:0]   va   [0:NCASE-1];
  reg [VW-1:0]   vb   [0:NCASE-1];
  reg [VW-1:0]   vm   [0:NCASE-1];
  reg [VW-1:0]   ve   [0:NCASE-1];

  task load_vectors;
    begin
    vlen[  0] =   1;
    va[  0] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000009;
    vb[  0] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000007;
    vm[  0] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000013;
    ve[  0] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vlen[  1] =   1;
    va[  1] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000b;
    vb[  1] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000002;
    vm[  1] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000011;
    ve[  1] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000005;
    vlen[  2] =   1;
    va[  2] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000007;
    vb[  2] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000009;
    vm[  2] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000013;
    ve[  2] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vlen[  3] =   1;
    va[  3] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000002;
    vb[  3] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000a;
    vm[  3] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000b;
    ve[  3] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000005;
    vlen[  4] =   3;
    va[  4] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vb[  4] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004000;
    vm[  4] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001ffffffffffffffffffffff;
    ve[  4] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000080;
    vlen[  5] =   1;
    va[  5] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
    vb[  5] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
    vm[  5] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    ve[  5] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
    vlen[  6] =   1;
    va[  6] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffff;
    vb[  6] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffff;
    vm[  6] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffff;
    ve[  6] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
    vlen[  7] =   1;
    va[  7] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vb[  7] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vm[  7] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    ve[  7] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vlen[  8] =   1;
    va[  8] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vb[  8] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000080000000;
    vm[  8] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000fffffffb;
    ve[  8] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000007ffffffe;
    vlen[  9] =   1;
    va[  9] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000080000000;
    vb[  9] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vm[  9] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003;
    ve[  9] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000002;
    vlen[ 10] =   1;
    va[ 10] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000012345679;
    vb[ 10] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000009abcdef1;
    vm[ 10] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000fffffffe;
    ve[ 10] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000b00ea4d;
    vlen[ 11] =   2;
    va[ 11] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffffffffffff;
    vb[ 11] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vm[ 11] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffffffffffff;
    ve[ 11] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
    vlen[ 12] =   2;
    va[ 12] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
    vb[ 12] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffffffffffff;
    vm[ 12] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    ve[ 12] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
    vlen[ 13] =   2;
    va[ 13] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vb[ 13] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000008000000000000000;
    vm[ 13] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000008000000000000001;
    ve[ 13] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004000000000000001;
    vlen[ 14] =   2;
    va[ 14] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vb[ 14] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000100000000;
    vm[ 14] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000fffffffffffffffb;
    ve[ 14] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000fffffffc;
    vlen[ 15] =   3;
    va[ 15] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffffffffffffffffffff;
    vb[ 15] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffffffffffffffffffff;
    vm[ 15] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ffffffffffffffffffffffff;
    ve[ 15] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
    vlen[ 16] =   4;
    va[ 16] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vb[ 16] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vm[ 16] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    ve[ 16] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001;
    vlen[ 17] =   1;
    va[ 17] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000922d0e94;
    vb[ 17] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c2618ad4;
    vm[ 17] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000087335165;
    ve[ 17] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000079c8ab2e;
    vlen[ 18] =   2;
    va[ 18] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000bfd31463edf8b3ff;
    vb[ 18] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000009627b8de898a1b31;
    vm[ 18] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000d56da01e723209cf;
    ve[ 18] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000049ea6ae94916a9e;
    vlen[ 19] =   3;
    va[ 19] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000d9918861e905c1f2a712c2cc;
    vb[ 19] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000048ea89e735dfc07b70a1963d;
    vm[ 19] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000002331436747ca9a74ccd3fbc3;
    ve[ 19] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003968ddcb5a0b04f5fa7f3d29;
    vlen[ 20] =   4;
    va[ 20] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001dd9e0e6ad45f5f09ab15e800a2a0536;
    vb[ 20] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000969ab3c6a1e37f878428a0918f2c39dc;
    vm[ 20] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000007c9e2d915a8f371e50cc9a50e849d27d;
    ve[ 20] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000005117990411817052e1aec134ae072d28;
    vlen[ 21] =   5;
    va[ 21] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000d5cbacd28ad980c92219fb50cfecc48db6ee8bb2;
    vb[ 21] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000005f1a0b9285d40d98f98e6284d90af6046f7a0906;
    vm[ 21] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035f0d792bc57b580a1e66316d014134795880d7f;
    ve[ 21] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000039e007f67f01553d26c7be68b8f3aef649cb8fa8;
    vlen[ 22] =   6;
    va[ 22] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000064d1893e2b11bd610cdf36f719c75a5c2692727cf78268c2;
    vb[ 22] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000080332ec2f5550936a07a4c4d657edb8fffeaf46ea081841c;
    vm[ 22] = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000006f37cab5e0f45dbdf6c48e9fcdb914e8aa260b31286cbf63;
    ve[ 22] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000531aa4d93a374d575626d9e47c0206539558fb2201fc2efd;
    vlen[ 23] =   8;
    va[ 23] = 512'h0000000000000000000000000000000000000000000000000000000000000000159b13646833fd374bc17fa77b31b97ccd2cbba7a5805207b1b739a8990391e0;
    vb[ 23] = 512'h00000000000000000000000000000000000000000000000000000000000000006e8c8cbd2b75c7955e09a33d7ffd3bf0ab2d5ac44eaa9c5ec4a5bd3c43a21cbf;
    vm[ 23] = 512'h00000000000000000000000000000000000000000000000000000000000000004822fcc849f6370587ec20f63f174a73eaaf734f6c2505321a6bc5ebe1ce06e1;
    ve[ 23] = 512'h000000000000000000000000000000000000000000000000000000000000000020d81a1b13614b5236f5be117538c66b26a380ec263b6791f7a9d96dd1e79d19;
    vlen[ 24] =  16;
    va[ 24] = 512'h94d295815504eb8bc1b2281e44fdc39ba868395a657735e74a073f0a9268e97a366bd4fc804593235110ad5c528102b65836cebb5a1d074451c71cf9f695a83f;
    vb[ 24] = 512'h37912716cf8506534d6c26d9fd777983c28efaa12cae7b0f6788623eb8799dce394ae11979f7d4ee1acdca4b7d79e85ed58eb57e1b6a8289a4c13b0fdebe9935;
    vm[ 24] = 512'h12b6213a01e35abe2b1e06708b634ec853b6550ef5cf311b4044fad67a3d41412131a3acc39db9d6518163e68cf0067b776c515e6aff27fdccc4644892d714ef;
    ve[ 24] = 512'h0622aa53a55b9b3e6e42ce524521ff8bd7a4cc61fd0f460d3c91f79ff492387124573657627b38ae3a4f582920e20213bc13b6354ccc620e6f59d5e81e12fa83;
    end
  endtask

  function [31:0] wordof(input [VW-1:0] v, input integer len, input integer i);
    begin
      wordof = v[32*(len-1-i) +: 32];
    end
  endfunction

                                                                            
  function [31:0] pad(input integer k, input integer i, input integer tag);
    reg [31:0] t;
    begin
      t   = (k[31:0] * 32'h9e3779b9) ^ (i[31:0] * 32'h85ebca6b)
            ^ (tag[31:0] * 32'hc2b2ae35);
      pad = t ^ (t >> 15) ^ 32'h5bf03635;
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
                                              
    integer grading_total_before;
    integer grading_pass_before;
                                            
    begin
                                              
      grading_total_before=total_count;
      grading_pass_before=pass_count;
                                            
      len = vlen[k];
      for (i = 0; i < 256; i = i + 1) begin
        ma[i] = pad(k, i, 1);
        mb[i] = pad(k, i, 2);
        mm[i] = pad(k, i, 3);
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
        for (i = 0; i < len; i = i + 1) begin
          fold(mr[i]);
          if (mr[i] !== wordof(ve[k], len, i)) begin
            ok = 1'b0;
            if (total_count - pass_count < 12)
              $display("MISMATCH case %0d len=%0d word %0d expected %08x got %08x",
                       k, len, i, wordof(ve[k], len, i), mr[i]);
          end
        end
        chk(ok, "result words");

        ok = 1'b1;
        for (i = len; i < 256; i = i + 1)
          if (mr[i] !== RESULT_SENTINEL) ok = 1'b0;
        chk(ok, "no result write above the operand length");

        total_op_cycles = total_op_cycles + lat;
        op_count        = op_count + 1;
        width_op_cycles[len] = width_op_cycles[len] + lat;
        width_op_count[len] = width_op_count[len] + 1;
      end
                                              
      if (total_count-grading_total_before==2) begin
        grading_seen[3+k]=grading_seen[3+k]+1;
        if (pass_count-grading_pass_before!=2) grading_failed[3+k]=grading_failed[3+k]+1;
      end
                                            
    end
  endtask

                                                                        
         
                                                                        
  integer k, lat, lat2;

  initial begin : main
    for (k = 1; k <= 16; k = k + 1) begin
      width_op_cycles[k] = 0;
      width_op_count[k] = 0;
    end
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

                                                                            
    if (fatal == 0) begin
      for (k = 0; k < 256; k = k + 1) begin
        ma[k] = pad(0, k, 1); mb[k] = pad(0, k, 2); mm[k] = pad(0, k, 3);
        mr[k] = RESULT_SENTINEL;
      end
      ma[0] = wordof(va[0], 1, 0);
      mb[0] = wordof(vb[0], 1, 0);
      mm[0] = wordof(vm[0], 1, 0);
      run_op(8'd1, lat);
      run_op(8'd1, lat2);
      chk(lat === lat2, "back to back op takes the same number of cycles");
      chk(mr[0] === wordof(ve[0], 1, 0), "back to back op result");
      if (lat2 > 0) begin
        total_op_cycles = total_op_cycles + lat + lat2;
        op_count        = op_count + 2;
        width_op_cycles[1] = width_op_cycles[1] + lat + lat2;
        width_op_count[1] = width_op_count[1] + 2;
      end
    end

                                                    
    if (fatal == 0) begin
      for (k = 0; k < 256; k = k + 1) begin
        ma[k] = pad(4, k, 1); mb[k] = pad(4, k, 2); mm[k] = pad(4, k, 3);
        mr[k] = RESULT_SENTINEL;
      end
      for (k = 0; k < 3; k = k + 1) begin
        ma[k] = wordof(va[4], 3, k);
        mb[k] = wordof(vb[4], 3, k);
        mm[k] = wordof(vm[4], 3, k);
      end
      length    = 8'd3;
      calculate = 1'b1;
      @(negedge clk);
      calculate = 1'b0;
      repeat (8) @(negedge clk);
      reset_n = 1'b0;
      @(negedge clk);
      @(negedge clk);
      chk(ready === 1'b0, "ready low while reset asserted mid op");
      reset_n = 1'b1;
      @(negedge clk);
      chk(ready === 1'b1, "ready high one rising edge after mid op reset");
      for (k = 0; k < 256; k = k + 1) mr[k] = RESULT_SENTINEL;
      run_op(8'd3, lat);
      chk(lat > 0, "op accepted after a mid op reset");
      if (lat > 0) begin
        chk(mr[0] === wordof(ve[4], 3, 0) &&
            mr[1] === wordof(ve[4], 3, 1) &&
            mr[2] === wordof(ve[4], 3, 2), "result after a mid op reset");
        total_op_cycles = total_op_cycles + lat;
        op_count        = op_count + 1;
        width_op_cycles[3] = width_op_cycles[3] + lat;
        width_op_count[3] = width_op_count[3] + 1;
      end
    end

                                            
    chk(bad_we_ready == 0, "result_we never asserted while ready is high");
    chk(bad_we_addr  == 0, "result_addr always below the operand length");

    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
    emit_montgomery_width_metrics;
    $display("GOLDEN_DIGEST=%016x", digest);
                                              
    emit_functional_suite;
                                            
    $finish;
  end

  initial begin : watchdog
    #WATCHDOG_NS;
    $display("FAIL [watchdog] at cyc=%0d", cyc);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count + 1);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
    emit_montgomery_width_metrics;
    $display("GOLDEN_DIGEST=%016x", digest);
    $finish;
  end

endmodule
