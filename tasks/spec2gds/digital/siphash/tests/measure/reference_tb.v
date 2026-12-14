                                                                        
                                                                               
                                                                               
                                                                               
                                                                      
`timescale 1ns/1ps
`default_nettype none
module reference_tb;
  reg clk = 0;
  reg reset_n = 1;
  reg cs = 0;
  reg we = 0;
  reg [7:0] addr = 0;
  reg [31:0] write_data = 0;
  wire [31:0] read_data;
  integer cycle_count = 0;
  integer pass_count = 0;
  integer total_count = 0;
  integer total_op_cycles = 0;
  integer op_count = 0;
  integer start_cycle;
  reg measure_operation=1;
  reg [31:0] rd;

  siphash dut(.clk(clk), .reset_n(reset_n), .cs(cs), .we(we),
              .addr(addr), .write_data(write_data), .read_data(read_data));
                                                                          
  always #12.95 clk = ~clk;
  always @(posedge clk) cycle_count <= cycle_count + 1;

  task bus_write(input [7:0] a, input [31:0] d);
    begin
      @(negedge clk); addr=a; write_data=d; cs=1; we=1;
      @(posedge clk); #1;
      @(negedge clk); cs=0; we=0; addr=0; write_data=0;
    end
  endtask

  task bus_read(input [7:0] a, output [31:0] d);
    begin
      @(negedge clk); addr=a; cs=1; we=0;
      @(negedge clk); d=read_data; cs=0; addr=0;
    end
  endtask

  task wait_ready;
    begin
      @(negedge clk); addr=8'h09; cs=1; we=0;
      @(negedge clk);
      while (!read_data[0]) @(negedge clk);
      cs=0; addr=0;
    end
  endtask

  task wait_result;
    begin
      @(negedge clk); addr=8'h09; cs=1; we=0;
      @(negedge clk);
      while (!(read_data[0] && read_data[1])) @(negedge clk);
      if (measure_operation) begin
        total_op_cycles = total_op_cycles + (cycle_count - start_cycle);
        op_count = op_count + 1;
      end
      @(posedge clk); #1;
      @(negedge clk); cs=0; addr=0;
    end
  endtask

  task compress_block(input [63:0] block);
    begin
      bus_write(8'h18, block[31:0]);
      bus_write(8'h19, block[63:32]);
      bus_write(8'h08, 32'h2);
      wait_ready;
    end
  endtask

  task run_vector(input integer len, input [63:0] expected);
    integer i, j, full;
    reg [63:0] block;
    reg [63:0] result;
                                                
    reg [8*40:1] functional_group;
                                              
    begin
      total_count = total_count + 1;
      bus_write(8'h0a, 0);
      bus_write(8'h0b, 32'h42);
      bus_write(8'h10, 32'h03020100);
      bus_write(8'h11, 32'h07060504);
      bus_write(8'h12, 32'h0b0a0908);
      bus_write(8'h13, 32'h0f0e0d0c);
      start_cycle = cycle_count;
      bus_write(8'h08, 32'h1);
      full = len / 8;
      for (i=0; i<full; i=i+1) begin
        block = 0;
        for (j=0; j<8; j=j+1) block[8*j +: 8] = i*8+j;
        compress_block(block);
      end
      block = 0;
      block[63:56] = len;
      for (j=0; j<(len-full*8); j=j+1)
        block[8*j +: 8] = full*8+j;
      compress_block(block);
      bus_write(8'h08, 32'h4);
      wait_result;
      bus_read(8'h20, result[31:0]);
      bus_read(8'h21, result[63:32]);
      if (result === expected) pass_count = pass_count + 1;
      else $display("VECTOR_FAIL len=%0d got=%016x expected=%016x", len, result, expected);
                                                  
      case (len)
        0: functional_group = "F01_empty_message";
        7: functional_group = "F02_short_partial_block";
        8, 16: functional_group = "F03_exact_block_boundaries";
        14, 15: functional_group = "F04_tail_padding";
        default: functional_group = "UNKNOWN";
      endcase
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"length_%0d\",\"passed\":%0s}", functional_group, len, (result === expected) ? "true" : "false");
                                                
    end
  endtask


  task contract_check;
    input [8*32:1] check_id;
    input passed;
    begin
      total_count=total_count+1;
      if (passed === 1'b1) pass_count=pass_count+1;
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F05_protocol_modes_rounds\",\"check_id\":\"%0s\",\"passed\":%0s}",check_id,(passed === 1'b1) ? "true" : "false");
    end
  endtask

  task contract_vector;
    input integer length;
    input long_mode;
    input [7:0] rounds;
    input write_param;
    input [127:0] expected;
    input [8*32:1] check_id;
    integer block_index, byte_index, full_blocks;
    reg [63:0] block_value;
    reg [127:0] result_value;
    begin
      measure_operation=0;
      bus_write(8'h0a, long_mode);
      if (write_param) bus_write(8'h0b, rounds);
      bus_write(8'h10, 32'h03020100); bus_write(8'h11, 32'h07060504);
      bus_write(8'h12, 32'h0b0a0908); bus_write(8'h13, 32'h0f0e0d0c);
      bus_write(8'h08, 1);
      full_blocks=length/8;
      for (block_index=0; block_index<full_blocks; block_index=block_index+1) begin
        block_value=0;
        for (byte_index=0; byte_index<8; byte_index=byte_index+1)
          block_value[8*byte_index +: 8]=block_index*8+byte_index;
        compress_block(block_value);
      end
      block_value=0; block_value[63:56]=length;
      for (byte_index=0; byte_index<length%8; byte_index=byte_index+1)
        block_value[8*byte_index +: 8]=full_blocks*8+byte_index;
      compress_block(block_value);
      bus_write(8'h08,4); wait_result;
      result_value=0;
      bus_read(8'h20,result_value[31:0]); bus_read(8'h21,result_value[63:32]);
      if (long_mode) begin
        bus_read(8'h22,result_value[95:64]); bus_read(8'h23,result_value[127:96]);
      end
      if (result_value !== expected)
        $display("CONTRACT_VECTOR_FAIL id=%0s got=%032h expected=%032h",check_id,result_value,expected);
      contract_check(check_id,result_value === expected);
      measure_operation=1;
    end
  endtask

  task extended_vectors;
    begin
      contract_vector(7,0,8'h11,1,128'h6bccb687fd9ed774,"short_c1_d1");
      contract_vector(8,0,8'hff,1,128'h760949da0d3f26f6,"short_c15_d15");
      contract_vector(15,0,8'hf1,1,128'h3610a26c6f902490,"short_c1_d15");
      contract_vector(16,0,8'h1f,1,128'hf22419bef71b18e8,"short_c15_d1");
      contract_vector(0,1,8'h42,1,128'h930255c71472f66de6a825ba047f81a3,"long_empty");
      contract_vector(15,1,8'h42,1,128'hd9c3cf970fec087e11a8b03399e99354,"long_tail");
      contract_vector(8,1,8'hf1,1,128'hacdadeeaa5149dc42e6a1a98feb8c7c7,"long_c1_d15");
      contract_vector(16,1,8'h1f,1,128'h40d26da4d41c1376cda733c85028ef01,"long_c15_d1");
    end
  endtask

  initial begin
    repeat (2) @(posedge clk);
    @(negedge clk); reset_n=0;
    repeat (3) @(posedge clk);
    @(negedge clk);
    contract_check("idle_read", read_data === 0);
    @(negedge clk); reset_n=1;
    bus_read(8'h09, rd);
    contract_check("reset_status", rd === 32'h1);
    bus_read(8'h0b, rd);
    contract_check("reset_param", rd === 32'h42);
    if (rd === 32'h42)
      contract_vector(0,0,8'h42,0,128'h726fdb47dd0e0e31,"default_rounds");
    else contract_check("default_rounds",1'b0);
    run_vector(0,  64'h726fdb47dd0e0e31);
    run_vector(7,  64'hab0200f58b01d137);
    run_vector(8,  64'h93f5f5799a932462);
    run_vector(14, 64'hf723ca908e7af2ee);
    run_vector(15, 64'ha129ca6149be45e5);
    run_vector(16, 64'h3f2acc7f57c29bdb);
    extended_vectors;
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
                                                
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", total_count, pass_count);
                                              
    $finish;
  end
endmodule
`default_nettype wire
