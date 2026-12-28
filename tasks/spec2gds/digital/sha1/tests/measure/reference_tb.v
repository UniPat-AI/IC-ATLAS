`timescale 1ns/1ps
                                                                            
                                                                            
                                                                         
                                                                          
                                                                          
                                                                   
                                                                              
                                                       
module reference_tb;
  reg clk = 0;
  reg reset_n = 0;
  reg cs = 0;
  reg we = 0;
  reg [7:0] address = 0;
  reg [31:0] write_data = 0;
  reg status_ok = 1'b1;
  wire [31:0] read_data;
  wire error;
  integer pass_count = 0, total_count = 0;
  integer total_op_cycles = 0, op_count = 0;
  integer cycle_count = 0;
  integer start_cycle;
  reg [159:0] got_digest;

  sha1 dut(.clk(clk), .reset_n(reset_n), .cs(cs), .we(we),
           .address(address), .write_data(write_data),
           .read_data(read_data), .error(error));
  always #5 clk = ~clk;
  always @(posedge clk) cycle_count = cycle_count + 1;

  task write_word;
    input [7:0] a; input [31:0] d;
    begin
      @(negedge clk); cs=1; we=1; address=a; write_data=d;
      @(posedge clk); #1;
      @(negedge clk); cs=0; we=0; address=0; write_data=0;
    end
  endtask

  task load_block;
    input [511:0] b; integer i;
    begin
      for (i=0; i<16; i=i+1)
        write_word(8'h10+i, b[511-i*32 -: 32]);
    end
  endtask

  task run_block;
    input [511:0] b; input first;
    begin
      if (first) status_ok = 1'b1;
      load_block(b);
      @(negedge clk); cs=1; we=1; address=8'h08;
      write_data = first ? 32'h1 : 32'h2;
      @(posedge clk); #1; start_cycle = cycle_count; op_count = op_count + 1;
      @(negedge clk); cs=1; we=0; address=8'h09; write_data=0; #1;
      // R010: the registered ready bit drops two edges after the command.
      if (read_data[1:0] !== {(op_count > 1), 1'b1}) status_ok = 1'b0;
      @(posedge clk); #1;
      if (read_data[1:0] !== {(op_count > 1), 1'b1}) status_ok = 1'b0;
      @(posedge clk); #1;
      if (read_data[1:0] !== 2'b00) status_ok = 1'b0;
      while (read_data[1] === 1'b0) begin
        if (read_data[0] !== 1'b0) status_ok = 1'b0;
        @(posedge clk); #1;
      end
      if (read_data[1:0] !== 2'b11) status_ok = 1'b0;
      total_op_cycles = total_op_cycles + (cycle_count - start_cycle);
      @(negedge clk); cs=0; address=0;
    end
  endtask

  task read_digest;
    integer i;
    begin
      got_digest=0;
      for (i=0; i<5; i=i+1) begin
        @(negedge clk); cs=1; we=0; address=8'h20+i; #1;
        got_digest[159-i*32 -: 32]=read_data;
      end
      cs=0; address=0;
    end
  endtask

  task check_one;
    input [159:0] expected;
    reg [8*32:1] group_id;
    begin
      total_count=total_count+1; read_digest;
      case (total_count)
        1: group_id = "F01_empty_message";
        2: group_id = "F02_abc_message";
        3: group_id = "F03_a_message";
        4: group_id = "F04_openai_message";
        5: group_id = "F05_64byte_message";
        6: group_id = "F06_56byte_message";
        default: group_id = "UNKNOWN";
      endcase
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"completion_digest\",\"passed\":%0s}", group_id, (status_ok && got_digest === expected) ? "true" : "false");
      if (status_ok && got_digest === expected) pass_count=pass_count+1;
      else $display("status or digest mismatch got=%040x expected=%040x", got_digest, expected);
    end
  endtask


  task bus_contract;
    input [159:0] expected_digest;
    integer bus_address;
    integer word_index;
    reg reads_ok, writes_ok, idle_reads_ok, idle_writes_ok;
    reg [31:0] expected_data;
    reg expected_error;
    begin
      reads_ok=1; writes_ok=1; idle_reads_ok=1; idle_writes_ok=1;
      for (bus_address=0; bus_address<16; bus_address=bus_address+1) begin
        @(negedge clk); cs=1; we=1; address=8'h10+bus_address;
        write_data=32'h5a000010+bus_address;
        @(negedge clk); cs=0; we=0;
      end
      for (bus_address=0; bus_address<256; bus_address=bus_address+1) begin
        @(negedge clk); address=bus_address; cs=1; we=0; write_data=0; #1;
        expected_data=0; expected_error=1;
        case (bus_address)
          0: begin expected_data=32'h73686131; expected_error=0; end
          1: begin expected_data=32'h20202020; expected_error=0; end
          2: begin expected_data=32'h302e3630; expected_error=0; end
          8: begin expected_data=0; expected_error=0; end
          9: begin expected_data=3; expected_error=0; end
          default: begin
            if (bus_address>=16 && bus_address<=31)
              expected_data=32'h5a000000+bus_address;
            if (bus_address>=32 && bus_address<=36) begin
              word_index=bus_address-32;
              expected_data=expected_digest[159-32*word_index -: 32];
            end
          end
        endcase
        if ({error,read_data} !== {expected_error,expected_data}) begin
          reads_ok=0;
          $display("BUS_READ_FAIL address=%02h data=%08h error=%b",address,read_data,error);
        end
        cs=0; #1;
        if ({error,read_data} !== 33'b0) idle_reads_ok=0;
        we=1; #1;
        if ({error,read_data} !== 33'b0) idle_writes_ok=0;
        @(negedge clk); cs=1;
        write_data=(bus_address==8) ? 0 : 32'h13570000+bus_address; #1;
        if ({error,read_data} !== 33'b0) writes_ok=0;
        @(negedge clk); cs=0; we=0; write_data=0;
      end
      contract_check("selected_reads", reads_ok);
      contract_check("writes", writes_ok);
      contract_check("unselected_reads", idle_reads_ok);
      contract_check("unselected_writes", idle_writes_ok);
      address=0;
    end
  endtask

  task contract_check;
    input [8*32:1] check_id;
    input passed;
    begin
      total_count=total_count+1;
      if (passed === 1'b1) pass_count=pass_count+1;
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F07_bus_contract\",\"check_id\":\"%0s\",\"passed\":%0s}",check_id,(passed === 1'b1) ? "true" : "false");
    end
  endtask

  initial begin
    repeat (3) @(posedge clk); #1; reset_n=1;
    repeat (2) @(posedge clk);
    run_block(512'h80000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000,1); check_one(160'hda39a3ee5e6b4b0d3255bfef95601890afd80709);
    run_block(512'h61626380000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000018,1); check_one(160'ha9993e364706816aba3e25717850c26c9cd0d89d);
    run_block(512'h61800000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000008,1); check_one(160'h86f7e437faa5a7fce15d1ddcb9eaeaea377667b8);
    run_block(512'h4f70656e414980000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000030,1); check_one(160'ha19ee5a9fdc191092796cd9bfa97c55fe5631695);
    run_block(512'h000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f,1);
    run_block(512'h80000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000200,0); check_one(160'hc6138d514ffa2135bfce0ed0b8fac65669917ec7);
    run_block(512'h6162636462636465636465666465666765666768666768696768696a68696a6b696a6b6c6a6b6c6d6b6c6d6e6c6d6e6f6d6e6f706e6f70718000000000000000,1);
    run_block(512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001c0,0); check_one(160'h84983e441c3bd26ebaae4aa1f95129e5e54670f1);
    bus_contract(160'h84983e441c3bd26ebaae4aa1f95129e5e54670f1);
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}",total_count,pass_count);
    $display("IC_ATLAS_METRIC=pass_count=%0d",pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d",total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d",total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d",op_count);
    $finish;
  end
endmodule
