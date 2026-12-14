//======================================================================
// reference_tb.v -- functional testbench for the `chacha` stream cipher core.
//
// The module is instantiated with NO parameter override (the frozen
// interface declares none), so this same source compiles against a
// gate-level netlist of the delivered layout.
//
// ---------------------------------------------------------------------
// Golden model
// ---------------------------------------------------------------------
// Expected keystream/ciphertext words are NOT taken from any Verilog
// implementation of ChaCha. Every expectation below was computed by an
// independent Python model written from the ChaCha algorithm definition:
//
//   state words 0..3   = 0x61707865 0x3320646e 0x79622d32 0x6b206574
//                        for a 256-bit key, and
//                        0x61707865 0x3120646e 0x79622d36 0x6b206574
//                        for a 128-bit key
//   state words 4..11  = the key words, 128-bit keys repeated twice
//   state words 12,13  = the 64-bit block counter, low word first
//   state words 14,15  = the 64-bit nonce
//   quarterround(a,b,c,d) = the four-operation ARX sequence with rotate
//                        amounts 16, 12, 8, 7
//   one double round   = column rounds on (0,4,8,12) (1,5,9,13)
//                        (2,6,10,14) (3,7,11,15), then diagonal rounds on
//                        (0,5,10,15) (1,6,11,12) (2,7,8,13) (3,4,9,14)
//   keystream block    = little-endian serialisation of the word-wise sum
//                        (initial state + final state) mod 2**32
//   output block       = keystream block XOR the plaintext block
//
// That model reproduces the three published test vectors this design
// family is distributed with, bit for bit, which is what licenses using
// it as the authority for the directed and pseudorandom records here.
//
// ---------------------------------------------------------------------
// Vector provenance
// ---------------------------------------------------------------------
//  * PUBLISHED: records 0..2 are the three published vectors of this
//    design family -- all-zero 128-bit key / 8 rounds, and the
//    increasing/decreasing 256-bit key with nonce 0x0f1e2d3c4b596877 at
//    8 rounds for block 0 and block 1. The Python model above agrees
//    with all three published outputs.
//  * DIRECTED, authored for this suite: records 3..39. The ROUNDS sweep
//    walks every even value 2..30 at a 256-bit key and a subset at a
//    128-bit key; the odd-ROUNDS records check that the low bit of
//    ROUNDS is ignored; the XOR records drive structured plaintext so
//    the plaintext path cannot be optimised away; the key/nonce corner
//    records drive all-zero, all-ones and single-bit operands; and the
//    chain records produce up to four consecutive blocks so the block
//    counter is exercised. Every expectation comes from the model.
//  * PSEUDORANDOM: the remaining records draw key, nonce, plaintext,
//    ROUNDS and block count from the 64-bit xorshift generator xs64()
//    below (shift triple 13/7/17) seeded with 64'h13059afe07c0ffee, so
//    the stream is reproducible from this file alone.
//
// GOLDEN_DIGEST below folds every expected output word in vector order
// with a 64-bit multiply-xor step and is cross-checked against the same
// fold in the Python model.
//
// ---------------------------------------------------------------------
// Timing discipline
// ---------------------------------------------------------------------
// Every task is entered just after a negedge and drives its stimulus
// there. The read bus is combinational, so it is sampled one nanosecond
// before the following posedge -- four nanoseconds after the stimulus
// and a full clock edge away from the next state change. Nothing is
// driven or sampled at a posedge, so zero-delay gate-level simulation
// is race-free.
//
// Cycle numbering matches the functional contract: cycle n is the
// interval between edge n and edge n+1, so cycle n BEGINS at edge n and
// the two carry the same number. For a command transaction the
// accepting edge -- the rising edge that samples the CTRL write -- is
// edge 0. The latency L of that transaction is the number of the FIRST
// CYCLE n >= 1 in which STATUS.READY reads 1. Cycle 0 is never sampled:
// the contract leaves the STATUS value in cycle 0 free.
//
// Metric contract: pass_count / total_count / errors, plus
// total_op_cycles / op_count where one 'op' is one accepted
// block-producing command (a CTRL write with INIT or NEXT that starts an
// operation) and the recorded latency is that transaction's L. Register
// reads and writes that do not start an operation are functional checks
// only and are not counted as ops.
//======================================================================

`timescale 1ns/1ps
`default_nettype wire                                                              

module reference_tb;

  localparam integer HALF   = 5;                            
  localparam integer SAMPLE = 4;                                                 

                
  localparam [7:0] A_NAME0 = 8'h00, A_NAME1 = 8'h01, A_VERSION = 8'h02;
  localparam [7:0] A_CTRL  = 8'h08, A_STATUS = 8'h09;
  localparam [7:0] A_KEYLEN = 8'h0a, A_ROUNDS = 8'h0b;
  localparam [7:0] A_KEY0 = 8'h10, A_IV0 = 8'h20;
  localparam [7:0] A_DATA_IN0 = 8'h40, A_DATA_OUT0 = 8'h80;
  localparam [31:0] C_NAME0 = 32'h63686163, C_NAME1 = 32'h68612020;
  localparam [31:0] C_VERSION = 32'h302e3830;

                                                                  
                                                                   
  localparam [511:0] Z128_B0 = 512'he28a5fa4a67f8c5defed3e6fb7303486aa8427d31419a729572d777953491120b64ab8e72b8deb85cd6aea7cb6089a101824beeb08814a428aab1fa2c816081b;
  localparam [511:0] Z128_B1 = 512'h8a26af448a1ba906368fd8c83831c18cec8ced811a028e675b8d2be8fce081165ceae9f1d1b7a975497749480569ceb83de6a0a587d4984f19925f5d338e430d;

  localparam integer NREC = 54;
  localparam integer NBLK = 73;

  reg          clk, reset_n, cs, we;
  reg  [7:0]   addr;
  reg  [31:0]  write_data;
  wire [31:0]  read_data;

  integer pass_count, total_count, errors, op_count, total_op_cycles;
  integer r, b, i, n, lat, lbound, lref, wk;
  reg [31:0]  rdata;
  reg [31:0]  st;
  reg [63:0]  digest;
  reg [63:0]  xs;

  reg [255:0] V_KEY  [0:NREC-1];
  reg [63:0]  V_IV   [0:NREC-1];
  reg [4:0]   V_RND  [0:NREC-1];
  reg         V_KL   [0:NREC-1];
  reg [511:0] V_PT   [0:NREC-1];
  integer     V_NB   [0:NREC-1];
  integer     V_BASE [0:NREC-1];
  reg [511:0] EXP    [0:NBLK-1];

  chacha dut (.clk(clk), .reset_n(reset_n), .cs(cs), .we(we),
              .addr(addr), .write_data(write_data), .read_data(read_data));

  always #HALF clk = ~clk;

  function [63:0] xs64;
    input [63:0] s;
    reg   [63:0] v;
    begin
      v = s ^ (s << 13);
      v = v ^ (v >> 7);
      v = v ^ (v << 17);
      xs64 = v;
    end
  endfunction

                                              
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

                              
  task bus_read_idle;
    input [7:0] ad;
    begin
      cs = 1'b0; we = 1'b0; addr = ad; write_data = 32'h0;
      #SAMPLE rdata = read_data;
      @(posedge clk);
      @(negedge clk);
      addr = 8'h0;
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

                                                                     
                                                                           
  task wait_ready_from;
    input integer first_n;
    input integer bound;
    begin
      lat = 0; st = 32'h0;
      contract_status_ok = 1'b1;
      for (n = first_n; n <= bound; n = n + 1) begin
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

                                                                         
                                              
  task wait_ready;
    input integer bound;
    begin
      wait_ready_from(1, bound);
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

  task program_record;
    input integer rec;
    begin
      bus_write(A_KEYLEN, {31'h0, V_KL[rec]});
      bus_write(A_ROUNDS, {27'h0, V_RND[rec]});
      for (i = 0; i < 8; i = i + 1)
        bus_write(A_KEY0 + i[7:0], V_KEY[rec][255 - 32*i -: 32]);
      for (i = 0; i < 2; i = i + 1)
        bus_write(A_IV0 + i[7:0], V_IV[rec][63 - 32*i -: 32]);
      for (i = 0; i < 16; i = i + 1)
        bus_write(A_DATA_IN0 + i[7:0], V_PT[rec][511 - 32*i -: 32]);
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
      $display("GOLDEN_DIGEST=%h", digest);
      $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
      $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
      $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
      $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
      $display("Passed/Failed %0d/%0d", pass_count, errors);
    end
  endtask

                                                                          
  initial begin : vector_table
                                              
    V_KL[0] = 1'b0; V_RND[0] = 5'd8; V_NB[0] = 1; V_BASE[0] = 0;
    V_KEY[0] = 256'h0000000000000000000000000000000000000000000000000000000000000000;
    V_IV[0]  = 64'h0000000000000000;
    V_PT[0]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                         
    V_KL[1] = 1'b1; V_RND[1] = 5'd8; V_NB[1] = 1; V_BASE[1] = 1;
    V_KEY[1] = 256'h00112233445566778899aabbccddeeffffeeddccbbaa99887766554433221100;
    V_IV[1]  = 64'h0f1e2d3c4b596877;
    V_PT[1]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                                     
    V_KL[2] = 1'b1; V_RND[2] = 5'd8; V_NB[2] = 2; V_BASE[2] = 2;
    V_KEY[2] = 256'h00112233445566778899aabbccddeeffffeeddccbbaa99887766554433221100;
    V_IV[2]  = 64'h0f1e2d3c4b596877;
    V_PT[2]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                        
    V_KL[3] = 1'b1; V_RND[3] = 5'd2; V_NB[3] = 1; V_BASE[3] = 4;
    V_KEY[3] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[3]  = 64'h0f1e2d3c4b596877;
    V_PT[3]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                        
    V_KL[4] = 1'b1; V_RND[4] = 5'd4; V_NB[4] = 1; V_BASE[4] = 5;
    V_KEY[4] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[4]  = 64'h0f1e2d3c4b596877;
    V_PT[4]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                        
    V_KL[5] = 1'b1; V_RND[5] = 5'd6; V_NB[5] = 1; V_BASE[5] = 6;
    V_KEY[5] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[5]  = 64'h0f1e2d3c4b596877;
    V_PT[5]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                        
    V_KL[6] = 1'b1; V_RND[6] = 5'd8; V_NB[6] = 1; V_BASE[6] = 7;
    V_KEY[6] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[6]  = 64'h0f1e2d3c4b596877;
    V_PT[6]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                         
    V_KL[7] = 1'b1; V_RND[7] = 5'd10; V_NB[7] = 1; V_BASE[7] = 8;
    V_KEY[7] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[7]  = 64'h0f1e2d3c4b596877;
    V_PT[7]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                         
    V_KL[8] = 1'b1; V_RND[8] = 5'd12; V_NB[8] = 1; V_BASE[8] = 9;
    V_KEY[8] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[8]  = 64'h0f1e2d3c4b596877;
    V_PT[8]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                         
    V_KL[9] = 1'b1; V_RND[9] = 5'd14; V_NB[9] = 1; V_BASE[9] = 10;
    V_KEY[9] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[9]  = 64'h0f1e2d3c4b596877;
    V_PT[9]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                          
    V_KL[10] = 1'b1; V_RND[10] = 5'd16; V_NB[10] = 1; V_BASE[10] = 11;
    V_KEY[10] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[10]  = 64'h0f1e2d3c4b596877;
    V_PT[10]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                          
    V_KL[11] = 1'b1; V_RND[11] = 5'd18; V_NB[11] = 1; V_BASE[11] = 12;
    V_KEY[11] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[11]  = 64'h0f1e2d3c4b596877;
    V_PT[11]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                          
    V_KL[12] = 1'b1; V_RND[12] = 5'd20; V_NB[12] = 1; V_BASE[12] = 13;
    V_KEY[12] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[12]  = 64'h0f1e2d3c4b596877;
    V_PT[12]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                          
    V_KL[13] = 1'b1; V_RND[13] = 5'd22; V_NB[13] = 1; V_BASE[13] = 14;
    V_KEY[13] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[13]  = 64'h0f1e2d3c4b596877;
    V_PT[13]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                          
    V_KL[14] = 1'b1; V_RND[14] = 5'd24; V_NB[14] = 1; V_BASE[14] = 15;
    V_KEY[14] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[14]  = 64'h0f1e2d3c4b596877;
    V_PT[14]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                          
    V_KL[15] = 1'b1; V_RND[15] = 5'd26; V_NB[15] = 1; V_BASE[15] = 16;
    V_KEY[15] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[15]  = 64'h0f1e2d3c4b596877;
    V_PT[15]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                          
    V_KL[16] = 1'b1; V_RND[16] = 5'd28; V_NB[16] = 1; V_BASE[16] = 17;
    V_KEY[16] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[16]  = 64'h0f1e2d3c4b596877;
    V_PT[16]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                          
    V_KL[17] = 1'b1; V_RND[17] = 5'd30; V_NB[17] = 1; V_BASE[17] = 18;
    V_KEY[17] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[17]  = 64'h0f1e2d3c4b596877;
    V_PT[17]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                      
    V_KL[18] = 1'b0; V_RND[18] = 5'd2; V_NB[18] = 1; V_BASE[18] = 19;
    V_KEY[18] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[18]  = 64'h0f1e2d3c4b596877;
    V_PT[18]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                      
    V_KL[19] = 1'b0; V_RND[19] = 5'd8; V_NB[19] = 1; V_BASE[19] = 20;
    V_KEY[19] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[19]  = 64'h0f1e2d3c4b596877;
    V_PT[19]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                       
    V_KL[20] = 1'b0; V_RND[20] = 5'd12; V_NB[20] = 1; V_BASE[20] = 21;
    V_KEY[20] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[20]  = 64'h0f1e2d3c4b596877;
    V_PT[20]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                       
    V_KL[21] = 1'b0; V_RND[21] = 5'd16; V_NB[21] = 1; V_BASE[21] = 22;
    V_KEY[21] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[21]  = 64'h0f1e2d3c4b596877;
    V_PT[21]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                       
    V_KL[22] = 1'b0; V_RND[22] = 5'd20; V_NB[22] = 1; V_BASE[22] = 23;
    V_KEY[22] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[22]  = 64'h0f1e2d3c4b596877;
    V_PT[22]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                       
    V_KL[23] = 1'b0; V_RND[23] = 5'd30; V_NB[23] = 1; V_BASE[23] = 24;
    V_KEY[23] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[23]  = 64'h0f1e2d3c4b596877;
    V_PT[23]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                    
    V_KL[24] = 1'b1; V_RND[24] = 5'd3; V_NB[24] = 1; V_BASE[24] = 25;
    V_KEY[24] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[24]  = 64'h0f1e2d3c4b596877;
    V_PT[24]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                    
    V_KL[25] = 1'b1; V_RND[25] = 5'd9; V_NB[25] = 1; V_BASE[25] = 26;
    V_KEY[25] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[25]  = 64'h0f1e2d3c4b596877;
    V_PT[25]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                      
    V_KL[26] = 1'b1; V_RND[26] = 5'd13; V_NB[26] = 1; V_BASE[26] = 27;
    V_KEY[26] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[26]  = 64'h0f1e2d3c4b596877;
    V_PT[26]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                      
    V_KL[27] = 1'b1; V_RND[27] = 5'd21; V_NB[27] = 1; V_BASE[27] = 28;
    V_KEY[27] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[27]  = 64'h0f1e2d3c4b596877;
    V_PT[27]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                      
    V_KL[28] = 1'b1; V_RND[28] = 5'd31; V_NB[28] = 1; V_BASE[28] = 29;
    V_KEY[28] = 256'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f;
    V_IV[28]  = 64'h0f1e2d3c4b596877;
    V_PT[28]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                          
    V_KL[29] = 1'b1; V_RND[29] = 5'd12; V_NB[29] = 1; V_BASE[29] = 30;
    V_KEY[29] = 256'h00112233445566778899aabbccddeeffffeeddccbbaa99887766554433221100;
    V_IV[29]  = 64'h0f1e2d3c4b596877;
    V_PT[29]  = 512'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f;
                                            
    V_KL[30] = 1'b1; V_RND[30] = 5'd20; V_NB[30] = 1; V_BASE[30] = 31;
    V_KEY[30] = 256'h00112233445566778899aabbccddeeffffeeddccbbaa99887766554433221100;
    V_IV[30]  = 64'h0f1e2d3c4b596877;
    V_PT[30]  = 512'hffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff;
                                        
    V_KL[31] = 1'b0; V_RND[31] = 5'd8; V_NB[31] = 1; V_BASE[31] = 32;
    V_KEY[31] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[31]  = 64'h0f1e2d3c4b596877;
    V_PT[31]  = 512'ha55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55aa55a;
                                                      
    V_KL[32] = 1'b0; V_RND[32] = 5'd2; V_NB[32] = 1; V_BASE[32] = 33;
    V_KEY[32] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[32]  = 64'hffffffffffffffff;
    V_PT[32]  = 512'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f;
                                               
    V_KL[33] = 1'b1; V_RND[33] = 5'd20; V_NB[33] = 1; V_BASE[33] = 34;
    V_KEY[33] = 256'hffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff;
    V_IV[33]  = 64'hffffffffffffffff;
    V_PT[33]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                                  
    V_KL[34] = 1'b0; V_RND[34] = 5'd8; V_NB[34] = 1; V_BASE[34] = 35;
    V_KEY[34] = 256'hffffffffffffffffffffffffffffffff00000000000000000000000000000000;
    V_IV[34]  = 64'h0000000000000000;
    V_PT[34]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                               
    V_KL[35] = 1'b1; V_RND[35] = 5'd20; V_NB[35] = 1; V_BASE[35] = 36;
    V_KEY[35] = 256'h0000000000000000000000000000000000000000000000000000000000000000;
    V_IV[35]  = 64'h0000000000000000;
    V_PT[35]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                   
    V_KL[36] = 1'b1; V_RND[36] = 5'd8; V_NB[36] = 1; V_BASE[36] = 37;
    V_KEY[36] = 256'h8000000000000000000000000000000000000000000000000000000000000000;
    V_IV[36]  = 64'h0000000000000000;
    V_PT[36]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                  
    V_KL[37] = 1'b1; V_RND[37] = 5'd8; V_NB[37] = 1; V_BASE[37] = 38;
    V_KEY[37] = 256'h0000000000000000000000000000000000000000000000000000000000000000;
    V_IV[37]  = 64'h0000000000000001;
    V_PT[37]  = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
                                     
    V_KL[38] = 1'b1; V_RND[38] = 5'd8; V_NB[38] = 4; V_BASE[38] = 39;
    V_KEY[38] = 256'h00112233445566778899aabbccddeeffffeeddccbbaa99887766554433221100;
    V_IV[38]  = 64'h0f1e2d3c4b596877;
    V_PT[38]  = 512'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f;
                                                    
    V_KL[39] = 1'b0; V_RND[39] = 5'd20; V_NB[39] = 3; V_BASE[39] = 43;
    V_KEY[39] = 256'h000102030405060708090a0b0c0d0e0f00000000000000000000000000000000;
    V_IV[39]  = 64'h0f1e2d3c4b596877;
    V_PT[39]  = 512'h5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a5a;
                         
    V_KL[40] = 1'b1; V_RND[40] = 5'd20; V_NB[40] = 1; V_BASE[40] = 46;
    V_KEY[40] = 256'ha02d580353c65f5adb05b625e5d545647c0e6f4c1e3f36eef621fd7489153303;
    V_IV[40]  = 64'h2d0174d9f061b9a5;
    V_PT[40]  = 512'h4b7d5cf81c9c7971d68912ff3f133dc344d19cc374ea0b78b4d272668b32016ec7e60b553751feec6f4959debabf661193d2e2373debbc9d9509905887a4eca4;
                         
    V_KL[41] = 1'b1; V_RND[41] = 5'd10; V_NB[41] = 3; V_BASE[41] = 47;
    V_KEY[41] = 256'h665fbb8e60ac3cfbc6e58a8ea4793a421a2036d3b15b18b67431f3aba5e74307;
    V_IV[41]  = 64'h56e2c8203b9eac41;
    V_PT[41]  = 512'h7a96e3cd3ddb265b925ff1ba780c66d7b33d69b8d48b2bdad1a9a2e8f4898b0d4e3d39c6c0d5fb5b3ce8649c0b9be66d145241557c7aeae162cf35ce9b8c8774;
                         
    V_KL[42] = 1'b0; V_RND[42] = 5'd26; V_NB[42] = 2; V_BASE[42] = 50;
    V_KEY[42] = 256'he0e1dcd671d943c4135ce2ed8394804300000000000000000000000000000000;
    V_IV[42]  = 64'h2e6b0b4d9ebdd983;
    V_PT[42]  = 512'hd7dfd2bbe21253b5529b09cc2f903a52a1896031c9c7cea603e2035d730528bb3fc1e51b75ea6c2a9e06a68e90fbf272feb340a97f44d916d0b5ecc2cde6d524;
                         
    V_KL[43] = 1'b1; V_RND[43] = 5'd12; V_NB[43] = 3; V_BASE[43] = 52;
    V_KEY[43] = 256'h94e9a75df65da7ca9a08c1e6322bae055c686d65b156d819f494bbfb535353e9;
    V_IV[43]  = 64'h6f48308a45402f0e;
    V_PT[43]  = 512'ha0974f643d98998937643eaf5500eafade9e1a397d9115af122214d53112bc44d73cd33c982f083ca0b3e10cb982d92c788a6414b45e179ef29473fb50228c31;
                         
    V_KL[44] = 1'b1; V_RND[44] = 5'd24; V_NB[44] = 3; V_BASE[44] = 55;
    V_KEY[44] = 256'hbd2fb146152e36cab19955a5241e9827cf92df2c235a4cd7febc7ddbbf092d8e;
    V_IV[44]  = 64'h79b8db35d7279c55;
    V_PT[44]  = 512'ha75ce850fe3531a18ed0b31b53b51382e43cea92986cd925b0441e71eee0e9d75c386791d3b5bdc4c2d29cd6e5bb27bf31a8547dfe2e5e30738f2f68589b8e8c;
                         
    V_KL[45] = 1'b0; V_RND[45] = 5'd10; V_NB[45] = 3; V_BASE[45] = 58;
    V_KEY[45] = 256'h7a945ea15f99b6331bd36ea21eb3699f00000000000000000000000000000000;
    V_IV[45]  = 64'h30b615e18a7f888c;
    V_PT[45]  = 512'haa5cb86cfd7116743631318c88b0e9585397e0ba1da4de8aea4e94ba701775b7eab3b63442a4d69c3575e79369a5b83183f1a78f2f1cdf0133be99c2606b06ff;
                         
    V_KL[46] = 1'b0; V_RND[46] = 5'd26; V_NB[46] = 2; V_BASE[46] = 61;
    V_KEY[46] = 256'h7f6a9eb0a41c10edcaab73bc2755b38c00000000000000000000000000000000;
    V_IV[46]  = 64'h38e536b4cbd07beb;
    V_PT[46]  = 512'hfa26210c5abc8e5f74655ccc7de780838beff30e72680f423716cbf76adf4fdc027742a4d6a48643d476d200d9fe3f8f477064cae053c0309e1cd87bce056bb0;
                         
    V_KL[47] = 1'b1; V_RND[47] = 5'd8; V_NB[47] = 2; V_BASE[47] = 63;
    V_KEY[47] = 256'h13fe351e75e12d7a545d6988f7aef1a0a7b908005b4fc443656a906f26962b0b;
    V_IV[47]  = 64'h43a08a35d30aa59d;
    V_PT[47]  = 512'haf8e08f5958466f9582ebde27381f0742267045db43c6e9414167085eb0f33495b4d4a867ba2df6f8e0a36e6862da1115e99a338484d9e13c4e067945ba6e1ef;
                         
    V_KL[48] = 1'b1; V_RND[48] = 5'd28; V_NB[48] = 2; V_BASE[48] = 65;
    V_KEY[48] = 256'h45342e33527645ea80996308463c93e19b910cc82ee4328689711acdb7239b63;
    V_IV[48]  = 64'h519fd2ff5eed6495;
    V_PT[48]  = 512'hf663fd5477593a6a4a6abc308b88529ef5e171ab49ae25bbbb3cd0a95e637730704c5d5b01587dde1c052ef61bb47aa50c1f71c9a3e91b10f19dda2bf3c60d26;
                         
    V_KL[49] = 1'b1; V_RND[49] = 5'd16; V_NB[49] = 1; V_BASE[49] = 67;
    V_KEY[49] = 256'h032c75e309ab665ae574a7aa0586e616b8cb3d39b042ae5a789ddfa27d4efd86;
    V_IV[49]  = 64'h44b8285c3641c1fd;
    V_PT[49]  = 512'h8202a0ce8f2e2f8458257f5f39fd12dbfc81b07226ed3e3e1d97571789acabc26c47fcb4dcc7421519321c3bbf4ee9d1580b8c65863420424c60baaa753c1882;
                          
    V_KL[50] = 1'b1; V_RND[50] = 5'd8; V_NB[50] = 1; V_BASE[50] = 68;
    V_KEY[50] = 256'he7573a55c833467270b7b72cff40fc7e9e745e882d02a20636b242ffe434e6c2;
    V_IV[50]  = 64'hb41b713f75037f8f;
    V_PT[50]  = 512'h5ccb3ae93a06984558c4442af2b62435e17004f10426e53d10579e5dbc5e47b7c150a10635b1f6f8da24518f3d522b156a27f8c8e6c6ea03a7a4ae3b15df8717;
                          
    V_KL[51] = 1'b0; V_RND[51] = 5'd22; V_NB[51] = 1; V_BASE[51] = 69;
    V_KEY[51] = 256'h9861a122f1476ea144f565a0d8d2683c00000000000000000000000000000000;
    V_IV[51]  = 64'h111e3dbb672643ec;
    V_PT[51]  = 512'hae0147b11df4a8439275a51df44b31d349dcc108ddb5b37092480f131f200416e2d0db15f2a1819efb5783a58b2d651de27e3b2616efd897bd40f8459feac2e6;
                          
    V_KL[52] = 1'b0; V_RND[52] = 5'd20; V_NB[52] = 1; V_BASE[52] = 70;
    V_KEY[52] = 256'h48b26ea83c6511ef4a80093e577c400c00000000000000000000000000000000;
    V_IV[52]  = 64'h539c75d00bdb3b8c;
    V_PT[52]  = 512'h77ac086987223be602b5cd4057fc4611420abd30953a1addf81605520a9d79a841de714ff455295b4f5dd763b04eb5c9700ba65c47fe7ae259343198329d7e97;
                          
    V_KL[53] = 1'b1; V_RND[53] = 5'd12; V_NB[53] = 2; V_BASE[53] = 71;
    V_KEY[53] = 256'h6bf5c0f34c032bbb2e0fe06c897ea32c38e5c2e3f175156a1ed15d4b02ffe5c0;
    V_IV[53]  = 64'hafcf621803ad6a0b;
    V_PT[53]  = 512'h91b1b15b896daa7b4d385543cf848fef5ecb7d6102a59d30161a274cee759a0ae9b8eeea3ef2b3be314162cef2e6795906f4be869e60c3ebdb2603b3224998ac;
  end

  initial begin : expectations
    EXP[0] = 512'he28a5fa4a67f8c5defed3e6fb7303486aa8427d31419a729572d777953491120b64ab8e72b8deb85cd6aea7cb6089a101824beeb08814a428aab1fa2c816081b;
    EXP[1] = 512'h60fdedbd1a280cb741d0593b6ea0309010acf18e1471f68968f4c9e311dca149b8e027b47c81e0353db013891aa5f68ea3b13dd2f3b8dd0873bf3746e7d6c567;
    EXP[2] = 512'h60fdedbd1a280cb741d0593b6ea0309010acf18e1471f68968f4c9e311dca149b8e027b47c81e0353db013891aa5f68ea3b13dd2f3b8dd0873bf3746e7d6c567;
    EXP[3] = 512'hfe882395601ce8aded444867fe62ed8741420002e5d28bb573113a418c1f4008e954c188f38ec4f26bb8555e2b7c92bf4380e2ea9e553187fdd42821794416de;
    EXP[4] = 512'h71f024e5f16b09cdb5ae2c121589f914788ce7c8013ded25d1adbff130ff25571466676844cdfc0ac557dc7c42a6142492e8da3f52ed421ef5566da7e73c5ab1;
    EXP[5] = 512'h2f67c95142dfc8b49978813cd497721b6f757e56010e6b1c2d3773590c70cecc7c751ac1cf455c07c8b03940100d827720c09f423257eeefb287109ce3baef62;
    EXP[6] = 512'he5fb9c98a888ef1ad74bb7479807351f4a585e024898c31aea608f6450311c49a72bb897ff06f1ff75b887c998742ce235d92f1fef9e1f26c819e5919f297969;
    EXP[7] = 512'h8049fb3bb2b9235de2afc7e240192659e4917412fbbf48052291ae269f34b14431e51df3b8fa4ad6b2760c33e076dcf7803557b7913ee01fa8b7f4afd76116fb;
    EXP[8] = 512'he81a2b652750c1c053588656e73fc00fa76b3b5eb7011d4f0a373b455740e852e0f22311bc36174d1522051a35c20f5fbda9e604da7a346346a6a084d5c1fcbe;
    EXP[9] = 512'h0d8b2aa95617feff0a2ec794f7d4ce685c4cc9faa3018b04f3f6fc624c92ed72cfa797b336106084fde00f1398f9e0b364aea75c393c4c3c6cc112880bcaef74;
    EXP[10] = 512'he2cb76b8054b75258b203549bb91896635b29a04290d1e9dcff7b001309da9a852e27b1c8e0daabb0ed848e13de84906fd8ea355a278fd3dd226de253818598c;
    EXP[11] = 512'h3df5ef4a5dc511e3fce877e5c6d3d3b53ddd95615b56a43aa3bb3ed056d86942da270f71a65ab7caab49cd00f99c5a100d64551361dcc8df24baba834b7a1860;
    EXP[12] = 512'hd3b42e1c4793dc8767000ccfc02464a5d2e62ad5393f4584e7b06d6387b3eb0b29f54574f084288fe72cf4bd4c378c7d2e6ab3690a45d27759556262da512736;
    EXP[13] = 512'heda4bb4e0bd9ad480e32acf023683886672435889628c88027a4cfd557f4c4b15ac4d0b43a55665dfd37d7aa70731c5c2e40bbd1d842fe6a85ba33b629b5c14e;
    EXP[14] = 512'h24192f51ad0c3e9e3e93f25cb0f390883b6e69498ddbc5a0deebeaa1e6de2034de3c7d150784c64ea66da8d3e2bdf8bad3699987b26b0ffa78a05e9a2994f007;
    EXP[15] = 512'h07486b8f854d371ee2df280fd6392c303bf7c3ca51199bda404b005058927295414c888c9778e7650a310638dc6cad5618c655d09649eff6463ef362311c7eab;
    EXP[16] = 512'h4897eb84c3834d245c2693a18ac6b583bf3f55c3cef18a6a6ef143df1ef7bc81c9fffcf7545825c5fe1d6f5cb3756fa160a255bf40e9c71331cd0855f9f4753b;
    EXP[17] = 512'hf247940bc5ae157ca6e8c6b37dc0909d2b251049df199c6c3e327e7def10e5c607093e1f1d2bdb4c0c16c7e163ff69c56242db83031891fe0f5ddc667d6dbbda;
    EXP[18] = 512'h7c6b4b28038c58f97c946438958552dc9afe4b8452dbc86c895801490ba9cdb0ce30b9cbe44eaac60ca5b52cd4b75e10a7b901926be49b31ee1b5034b8502f67;
    EXP[19] = 512'hd2d221e161b1308e86c281f43940639dd126cf29fd87d702f819d4513d348398ec4a185e2ebe8d394369006cc3533e9b0e64608e45220dc3146ae7eabef341d6;
    EXP[20] = 512'h07504b2885b739d5269ec4de4c0adb43ff292202e0135e7dc08d6ca1cfa798ca5e380b027a26db45418ca370a99618c56eb4af33b7a96094ee70dd270e34993a;
    EXP[21] = 512'h5fa1aba3750a4431cffdbd97a709d6a3f5d6d244bbff8d64a1dff1d053cc999bdddfc530150662cff3956ec1422e3f771ed9c2baf2e83ef47945d6cb8da593b0;
    EXP[22] = 512'hdaf6a7187aaeb1ff4c35118788c43b8228b2c5173b6100b60e18cd468ec8eef01f6c33d6a69d979f4a68e28b484ad6c2085a6942478225ce03f0d9e6f51529ae;
    EXP[23] = 512'hce952bdefd6a90aeeedfb322e93b5ab2e9f6071789fe46d23c5936612903f960c4ca6a9ef3694bc4585549b12d26588a23df754a3f3f5a8b92f1d749d3296779;
    EXP[24] = 512'he4c6642b50efb4a456147e9491d14c6798e0bcfff56822954df2e7cecbb9ef291e1584011d946cc0015a0ba07d19a5912ee243aae79606d4a96de2ff8f3fb944;
    EXP[25] = 512'h71f024e5f16b09cdb5ae2c121589f914788ce7c8013ded25d1adbff130ff25571466676844cdfc0ac557dc7c42a6142492e8da3f52ed421ef5566da7e73c5ab1;
    EXP[26] = 512'h8049fb3bb2b9235de2afc7e240192659e4917412fbbf48052291ae269f34b14431e51df3b8fa4ad6b2760c33e076dcf7803557b7913ee01fa8b7f4afd76116fb;
    EXP[27] = 512'h0d8b2aa95617feff0a2ec794f7d4ce685c4cc9faa3018b04f3f6fc624c92ed72cfa797b336106084fde00f1398f9e0b364aea75c393c4c3c6cc112880bcaef74;
    EXP[28] = 512'heda4bb4e0bd9ad480e32acf023683886672435889628c88027a4cfd557f4c4b15ac4d0b43a55665dfd37d7aa70731c5c2e40bbd1d842fe6a85ba33b629b5c14e;
    EXP[29] = 512'h7c6b4b28038c58f97c946438958552dc9afe4b8452dbc86c895801490ba9cdb0ce30b9cbe44eaac60ca5b52cd4b75e10a7b901926be49b31ee1b5034b8502f67;
    EXP[30] = 512'h6e92f05b12e88756d3a266915c005821e3bd2eee0c8c669b0d6da309eb060d0d3168a702549829626bd99d14b30aed4c470700dad69f5513ce87e2418ced0e61;
    EXP[31] = 512'h78056df9efbc35a19ce012277174047b5294dec4211b437f91d89b6ca0476f68de75768485152ef1e4e8097fd4d54226aa6b6fcf7c8ca9ec294cace461f2e498;
    EXP[32] = 512'ha20aee7220ed9c8f83c46184e9507e195a7387584549fb2765d7c9fb6afd3d90fb62ae58df7c7e1fe4d6062a0cccbd9fcbee0a6912f3c5ce4b2a787dab6e3c60;
    EXP[33] = 512'h0457568c2160223ea25aea890008df51619ff8199e9ba1afac07871e0c927e10f2e1ea90634de35543074b7c3da09bee4bf2f27df9919ba58e5148e0ee035bca;
    EXP[34] = 512'hd9bf3f6bce6ed0b54254557767fb57443dd4778911b606055c39cc25e674b8363feabc57fde54f790c52c8ae43240b79d49042b777bfd6cb80e931270b7f50eb;
    EXP[35] = 512'hf6f35d1fee815048e81e02015904816fc7c271881193dbe1c0953c7844088277bd02cf6602e0f4eb46758661680fefbcd68810ff0e4d7154f659aa9b49937bab;
    EXP[36] = 512'h76b8e0ada0f13d90405d6ae55386bd28bdd219b8a08ded1aa836efcc8b770dc7da41597c5157488d7724e03fb8d84a376a43b8f41518a11cc387b669b2ee6586;
    EXP[37] = 512'hc6b5c460b03262045de1c4a3f8b1ed0144e58e37623f6119e9f14b2cd2d68a87a557688402e50060df447773c2fcb94adac6f7dac891c9ee93448492a7e9c9ff;
    EXP[38] = 512'h16f5b07c5361a74186e2e7f031404659ef62bbac04049f01eefb67a84a43be4ee6a367bfa3738ffea76f06b74e43772ac07197ed02489aedadbb6cb9e6432944;
    EXP[39] = 512'h60fcefbe1e2d0ab049d9533062ad3e9f00bde39d0064e09e70edd3f80dc1bf5698c1059758a4c612159939a23688d8a193800fe1c78deb3f4b860d7ddbebfb58;
    EXP[40] = 512'hfe8921966419eeaae54d426cf26fe38851531211f1c79da26b08205a90025e17c975e3abd7abe2d543917f750751bc9073b1d0d9aa6007b0c5ed121a457928e1;
    EXP[41] = 512'hb7d370fa7c82b60db15ea3ec8603c40a1283c2fc79de0c60ed63ead6ef423af38e63544792909e080a2ced693e322c0fe3dfe182e10deb37d3a795d261e92d73;
    EXP[42] = 512'he5e064fd0529a883fcd70f353c51025fcd68407451410679591f71ba54146d1cf732d8c339d6be5b1bac9fb9b4e2f94d0c80874cf466d539c5b498702c612794;
    EXP[43] = 512'h94cf7184a730caf4b485e978b36100e8b3ac5d4dd3a41c8866036c3b7359a33a9e9030c4a933119e020f13eb777c02d079852f10656500d1c8ab8d1389733d23;
    EXP[44] = 512'hbe41a189ec08a6cae8da13b460471a57e8deeeb330b53770d3d07c59d972e113780b7e6c411baf87e8ca74dc86e8a35d96154587b47889ff48b684f8ebb10f3a;
    EXP[45] = 512'h7687b741c7a9043fc8e69361133abd8b68cc7c4df1c0a6946f4f508e27a47c1e8a52ae6e423e282ca36b9fbf124bbfd495046e990dd375295430e591d815f186;
    EXP[46] = 512'h12bc8d36e077cc1a8d6ee83692d3be773458aee1ed6781b4ffde33ebdee1ff6ca5dda12ef62944ddb7125736810e49c3359555cb71fef780b3f9d14903162c6e;
    EXP[47] = 512'h21693cc7f0220ab05ed8ea75325dc79d39c0c8c5df5493dae5cb2f152f32b112e9542adccdbd884af60d164e88f9385e02582bc7356f92989f293b610bdae4ed;
    EXP[48] = 512'h3696d6f883dc53d9690dc572bd8312f54191e1a499e74fca5fd257f88e61d9e64a45411e3b9d4c301abb9e779def867ac9f1168f6ab1fbc9990bfd011612ac65;
    EXP[49] = 512'h45364f79b77d09c7a0abf1217a4994f42302ecd63f4ee30720e9a6c322dd002940650ef21c747ec262e3cca760eb66947ac377787ca017907e9c94e4023cf180;
    EXP[50] = 512'h73d1fa8db83d41ff804fcca6c7c66dbe7146d7a687f4c5a05af04d2788da6d7dda6d5ecf38453a86aa409a081eec288e5273409db58deb7f2c1ae1c4f70f2a0c;
    EXP[51] = 512'h0dfb539ceb0ab28379db6c0dee267ede939b2c5ccd48d63f1f499503e90d4fb674f47968f9d7949a745d6c89649b4dd1487da5d47232d2ff1ff5aee0d5bea89f;
    EXP[52] = 512'h178ddbcc7975e8d9ac742b0f16b34b400ef089a683ca0567e0925cc739ce1d16832408c577a768717c22d3cc1c36d45c2544e4fd70f5e35886aaeed1a02931af;
    EXP[53] = 512'hc50d82bfa29817135c16ac22f6888a3d7ff6d4abf1dab85b1909bcdf806e5fd140a932e05b1f176dec52a0b58590f3170fbf7887f152b9f42fe2e0131de5dbb4;
    EXP[54] = 512'hede08bc3e4188322e5358daafc3fac7ce22da4277ba7c3093147921631154196b5f3ba0a9f775bb1edb622c9c3186a315e2c1a6f403b2124b247ba8041eed089;
    EXP[55] = 512'haf417edfa8d29487bc7e275e1f167d58e8479460ea5e9ef28477150c3c9e4e13404c6d722cc31f09bf10b873249ca956ca0f3f2b07201f91292bb891d3076317;
    EXP[56] = 512'h104577b440cd327e1f0ed031ea0b51aff1dbc1857aeb8694b9eeb927e56a19614a8c2457338808a3bd8837d6dfe1f3161551e6fd2d8ce2561596744d45ed163c;
    EXP[57] = 512'h7ea3a6d94ecce77e3efe48bb48682169ef18ccedf863c3c717731d5dec5456d3c4b6d2b2fb408f1d9393c234f496501bd98ea4880d64f39cb87dfafc5ebd9bf9;
    EXP[58] = 512'h5c447343c44d143ad90d8fc28a493823d9ef2ae24f922eb4650fa4f9e67593c8d61c9fd8beb65d14aab675af250053a9dc2f356879cb5bf0cb3b711b52498952;
    EXP[59] = 512'h35156591fa4dd55d9a2d5ab6de715c07551173f6903c4e71a48d819353b8c634c33fa65eb23a6dc282fa29f32a30b7dbef8e5f9b16f3f3a2737a6dcda4684405;
    EXP[60] = 512'h4eeaf9ebc644282c7323ef036184efdaa4dae6722beae6e9f871e8dfeb472efe38b4b974d8f4e554463e32c3f19f82ae2fa454bd08b721f86d27a3b5909ad01a;
    EXP[61] = 512'he9007f0b92890536bfac0bdca2d4d37dec40e2f6f09e7c8b03d709abffc7a192b7ff6409fc87a8285c4d3e8b6fa829099d52bdf19931de1eec7cfa269b515527;
    EXP[62] = 512'h54bac41ae0ed3ca840cdc17bbf78a1134d4d39c233352368dfae1bc08550f40d5b8e04f6ef33e47e5f43087850925da0e4a4a435f74c079bcb305a71cadbbc11;
    EXP[63] = 512'hb861e3097942b0b9fa760275a43d66040095856a56e4c8a91db536abe742f0b40fbb05e68c44696fa152c8a81de3cc1e9c641d556306c9fceb49b6952ee11dc3;
    EXP[64] = 512'h118ccc5ccd3e5fc9cb0c9cb179b106922a76cefa6269c6e9b8c31e6392424f510ebdb8cca6f93596922176c06e10958df5551700f49f43f372a60a60dd499091;
    EXP[65] = 512'h46cd7e1c10720601938e3f1d24cbadd48bf7336e4249c65537478744d8db807a5e98122b516b8061386835f6bcd0f4339afa16bcb46df8bb6db91ad1b6481ac6;
    EXP[66] = 512'hbeed9d96f41321917f74269de7c67e47f70cdfc31b64dc8249196b25c5d41d0ce13085db5b9f3786fe02ffc566de0951f164785e92cddc0a9f91ea7a62b8a20b;
    EXP[67] = 512'he97d43468981f166e35f46723db966070c48951a951db9a312538c4edfc8aac38456e91cf582d38206f2cf3146cf3fb2c6448aeebf4e57da18bb0df05ae88757;
    EXP[68] = 512'hd04250e5b8900c73bfad3477dfa2076c6b2fb60b0cc3092323cf507403d64b8914e2ff2e4d199317b7e6ca918c4149d7a924a20a8b8f92563a7b37925799ce5c;
    EXP[69] = 512'h39a93daf9c5f2bef587d347785e1148805d27e00ae12f918e82c4047546d8e8e0d0c42401f4854e01dc6f7798584eea5313e8aea3cdefd0bbdf62fbbd427bdd2;
    EXP[70] = 512'h2b5579c4cafa0892ad973fc2dd924c524521ce5e9bd66d4221cb6fd52f9fa0ae7eb3c9beb608b8e112e9b4e900b07a85f833ad6cac32f8b131976d0de98bf5fe;
    EXP[71] = 512'h44b89bc6c910c77e602628057f7585a40be1fd75f12806792d5fb69919ca291eb3e475f0b4857015c335a4129ae1e4ea79467e17ccb46b508124ff924139f38a;
    EXP[72] = 512'hd1a45c942b65ab9155d45bd14a3b01ff7179e1145ad014487000d546c77a68bae189187e7435ca42151f1cb6d098f789a8e4e69754c5a8240d1f8acbdd686a81;
  end

                                                                          
  initial begin
    #20000000;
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
    digest = 64'h0; xs = 64'h13059afe07c0ffee;

    @(negedge clk);

                                                                        
                                                
    functional_section_begin("F01_reset");
                                              
                                                         
                                                                        
    cs = 1'b0; we = 1'b0; reset_n = 1'b0;
    cyc; cyc;                                                           
    bus_read(A_STATUS);  chk32("reset STATUS", rdata, 32'h1);
    bus_read(A_ROUNDS);  chk32("reset ROUNDS", rdata, 32'h0);
    bus_read(A_KEYLEN);  chk32("reset KEYLEN", rdata, 32'h0);
    bus_read(A_KEY0);    chk32("reset KEY0", rdata, 32'h0);
    bus_read(8'h17);     chk32("reset KEY7", rdata, 32'h0);
    bus_read(A_IV0);     chk32("reset IV0", rdata, 32'h0);
    bus_read(8'h21);     chk32("reset IV1", rdata, 32'h0);
    for (i = 0; i < 16; i = i + 1) begin
      bus_read(A_DATA_OUT0 + i[7:0]);
      chk32("reset DATA_OUT", rdata, 32'h0);
    end
    bus_read(A_NAME0);   chk32("reset NAME0", rdata, C_NAME0);
    reset_n = 1'b1;
    cyc;

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F02_identity");
                                              
                                  
                                                                        
    bus_read(A_NAME0);   chk32("NAME0", rdata, C_NAME0);
    bus_read(A_NAME1);   chk32("NAME1", rdata, C_NAME1);
    bus_read(A_VERSION); chk32("VERSION", rdata, C_VERSION);

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F03_read_decode");
                                              
                                                                      
                                                                        
                                                                     
                                                                        
    for (i = 0; i < 256; i = i + 1) begin
      if (!(i <= 2 || (i >= 8 && i <= 11) || (i >= 16 && i <= 23) ||
            i == 32 || i == 33 || (i >= 128 && i <= 143))) begin
        bus_read(i[7:0]);
        chk32("unmapped reads zero", rdata, 32'h0);
      end
    end

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F04_chip_select");
                                              
                                            
                                                                        
    bus_read_idle(A_NAME0);    chk32("cs low NAME0", rdata, 32'h0);
    bus_read_idle(A_NAME1);    chk32("cs low NAME1", rdata, 32'h0);
    bus_read_idle(A_VERSION);  chk32("cs low VERSION", rdata, 32'h0);
    bus_read_idle(A_STATUS);   chk32("cs low STATUS", rdata, 32'h0);
    bus_read_idle(A_ROUNDS);   chk32("cs low ROUNDS", rdata, 32'h0);
    bus_read_idle(A_KEYLEN);   chk32("cs low KEYLEN", rdata, 32'h0);
    bus_read_idle(A_DATA_OUT0);chk32("cs low DATA_OUT0", rdata, 32'h0);
    bus_read_idle(8'h8f);      chk32("cs low DATA_OUT15", rdata, 32'h0);

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F05_register_readback");
                                              
                                                                    
                                             
                                                                        
    bus_write(A_ROUNDS, 32'hffffffff);
    bus_read(A_ROUNDS);  chk32("ROUNDS width", rdata, 32'h0000001f);
    bus_write(A_KEYLEN, 32'hffffffff);
    bus_read(A_KEYLEN);  chk32("KEYLEN width", rdata, 32'h00000001);
    bus_write(A_ROUNDS, 32'h00000014);
    bus_read(A_ROUNDS);  chk32("ROUNDS readback", rdata, 32'h00000014);
    bus_write(A_KEYLEN, 32'h00000000);
    bus_read(A_KEYLEN);  chk32("KEYLEN readback", rdata, 32'h00000000);
                                                                          
    cs = 1'b0; we = 1'b1; addr = A_ROUNDS; write_data = 32'h0000000a; cyc;
    cs = 1'b0; we = 1'b0; addr = 8'h0; write_data = 32'h0;
    bus_read(A_ROUNDS);  chk32("cs low write ignored", rdata, 32'h00000014);
    cs = 1'b1; we = 1'b0; addr = A_ROUNDS; write_data = 32'h0000000a; cyc;
    cs = 1'b0; addr = 8'h0; write_data = 32'h0;
    bus_read(A_ROUNDS);  chk32("we low write ignored", rdata, 32'h00000014);
                                                  
    for (i = 0; i < 8; i = i + 1)
      bus_write(A_KEY0 + i[7:0], 32'h11111111 * (i + 1));
    for (i = 0; i < 8; i = i + 1) begin
      bus_read(A_KEY0 + i[7:0]);
      chk32("KEY readback", rdata, 32'h11111111 * (i + 1));
    end
    bus_write(A_IV0, 32'h0f1e2d3c);
    bus_write(8'h21,  32'h4b596877);
    bus_read(A_IV0);     chk32("IV0 readback", rdata, 32'h0f1e2d3c);
    bus_read(8'h21);     chk32("IV1 readback", rdata, 32'h4b596877);
                                                                    
    for (i = 0; i < 16; i = i + 1)
      bus_write(A_DATA_IN0 + i[7:0], 32'ha5a5a5a5 ^ (32'h00010000 * i));
    for (i = 0; i < 16; i = i + 1) begin
      bus_read(A_DATA_IN0 + i[7:0]);
      chk32("DATA_IN write-only reads zero", rdata, 32'h0);
    end
                                                                          
                                                                           
                                                                     
    for (i = 24; i < 32; i = i + 1) begin
      bus_read(i[7:0]);  chk32("0x18-0x1f reads zero", rdata, 32'h0);
    end
    for (i = 34; i < 64; i = i + 1) begin
      bus_read(i[7:0]);  chk32("0x22-0x3f reads zero", rdata, 32'h0);
    end
    for (i = 80; i < 128; i = i + 1) begin
      bus_read(i[7:0]);  chk32("0x50-0x7f reads zero", rdata, 32'h0);
    end

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F06_reset_plaintext");
                                              
                                                                       
                                                                          
                                                                  
                                                                        
    do_reset;
    bus_write(A_KEYLEN, 32'h0);
    bus_write(A_ROUNDS, 32'd8);
    for (i = 0; i < 8; i = i + 1) bus_write(A_KEY0 + i[7:0], 32'h0);
    for (i = 0; i < 2; i = i + 1) bus_write(A_IV0 + i[7:0], 32'h0);
    issue(32'h1);
    op_count = op_count + 1;
    wait_ready(64);
    total_op_cycles = total_op_cycles + lat;
    chk("INIT without DATA_IN completes", (lat > 0) && (lat <= 64));
    check_block(Z128_B0, "reset clears plaintext registers");

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F07_next_before_init");
                                              
                                                            
                                                                        
    do_reset;
    bus_write(A_KEYLEN, 32'h0);
    bus_write(A_ROUNDS, 32'd8);
    for (i = 0; i < 8; i = i + 1) bus_write(A_KEY0 + i[7:0], 32'h0);
    for (i = 0; i < 2; i = i + 1) bus_write(A_IV0 + i[7:0], 32'h0);
    for (i = 0; i < 16; i = i + 1) bus_write(A_DATA_IN0 + i[7:0], 32'h0);
    issue(32'h2);
    for (n = 1; n <= 24; n = n + 1) begin
      bus_read(A_STATUS);
      chk32("NEXT before first block ignored", rdata, 32'h1);
    end
                                                                 
    issue(32'h1);
    op_count = op_count + 1;
    wait_ready(64);
    total_op_cycles = total_op_cycles + lat;
    chk("INIT after ignored NEXT completes", (lat > 0) && (lat <= 64));
    chk32("STATUS at completion", st, 32'h3);
    check_block(Z128_B0, "block 0 after ignored NEXT");

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F08_busy_command");
                                              
                                                                 
                                                            
                                                                        
    lref = lat;                                                           
                                                                              
    issue(32'h2);                                    
    op_count = op_count + 1;
                                                                            
                                                                         
                                                                          
                                            
    wk = 0;
    if (lref >= 2) begin
      bus_write(A_CTRL, 32'h1);                                                
      wk = 1;
      if (lref >= 3) begin
                                                                        
        wk = (lref >= 4) ? 2 : 1;
        for (n = 1; n < wk; n = n + 1) cyc;
        bus_write(A_CTRL, 32'h1);
        wk = wk + 1;
      end
    end
                                                                            
                                                                     
    wait_ready_from(wk + 1, 64);
    total_op_cycles = total_op_cycles + lat;
    chk("mid-flight CTRL write: op completes", (lat > 0) && (lat <= 64));
    check_block(Z128_B1, "mid-flight INIT ignored, still block 1");

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F09_init_priority");
                                              
                                                               
                                                                        
    issue(32'h3);
    op_count = op_count + 1;
    wait_ready(64);
    total_op_cycles = total_op_cycles + lat;
    check_block(Z128_B0, "INIT has priority over NEXT");

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F10_idle_hold");
                                              
                                                             
                                                                        
    for (n = 0; n < 20; n = n + 1) cyc;
    bus_read(A_STATUS); chk32("STATUS held", rdata, 32'h3);
    check_block(Z128_B0, "DATA_OUT held for 20 idle cycles");
                                                                       
    bus_write(A_ROUNDS, 32'd20);
    for (i = 0; i < 8; i = i + 1) bus_write(A_KEY0 + i[7:0], 32'hdeadbeef);
    for (i = 0; i < 16; i = i + 1) bus_write(A_DATA_IN0 + i[7:0], 32'h5a5a5a5a);
    check_block(Z128_B0, "DATA_OUT unchanged by idle writes");
    bus_read(A_STATUS); chk32("STATUS unchanged by idle writes", rdata, 32'h3);

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F11_reset_abort");
                                              
                                                                           
                                                                        
    do_reset;
    bus_write(A_KEYLEN, 32'h1);
    bus_write(A_ROUNDS, 32'd20);
    for (i = 0; i < 8; i = i + 1) bus_write(A_KEY0 + i[7:0], 32'h01234567);
    for (i = 0; i < 2; i = i + 1) bus_write(A_IV0 + i[7:0], 32'h89abcdef);
    for (i = 0; i < 16; i = i + 1) bus_write(A_DATA_IN0 + i[7:0], 32'h0);
    issue(32'h1);
    cyc; cyc; cyc;
    reset_n = 1'b0;
    cyc; cyc;
    bus_read(A_STATUS); chk32("STATUS after abort", rdata, 32'h1);
    for (i = 0; i < 16; i = i + 1) begin
      bus_read(A_DATA_OUT0 + i[7:0]);
      chk32("DATA_OUT cleared by abort", rdata, 32'h0);
    end
    bus_read(A_ROUNDS); chk32("ROUNDS cleared by abort", rdata, 32'h0);
    bus_read(A_KEYLEN); chk32("KEYLEN cleared by abort", rdata, 32'h0);
    reset_n = 1'b1;
    cyc;
                                                                               
    issue(32'h2);
    for (n = 1; n <= 8; n = n + 1) begin
      bus_read(A_STATUS);
      chk32("NEXT ignored after abort", rdata, 32'h1);
    end

                                                                        
                                                
    functional_section_end;
    functional_section_begin("F12_vector_records");
                                              
                         
                                                                        
    for (r = 0; r < NREC; r = r + 1) begin
      do_reset;
      program_record(r);
      lbound = 64;
      for (b = 0; b < V_NB[r]; b = b + 1) begin
        issue(b == 0 ? 32'h1 : 32'h2);
        op_count = op_count + 1;
        wait_ready(lbound);
        total_op_cycles = total_op_cycles + lat;
        chk("latency within contract bound", (lat > 0) && (lat <= lbound));
        chk32("STATUS at completion", st, 32'h3);
        check_block(EXP[V_BASE[r] + b], "output block");
        for (i = 0; i < 16; i = i + 1)
          digest = (digest * 64'h100000001b3) ^ {32'h0, EXP[V_BASE[r]+b][511 - 32*i -: 32]};
      end
    end

                                                
    functional_section_end;
    functional_section_begin("F13_capture_contract");
    capture_contract;
    functional_section_end;
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", functional_sections, functional_passed);
                                              
    emit_metrics;
    $finish;
  end

endmodule

`default_nettype wire
