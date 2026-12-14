`timescale 1ns/1ps
                                                                              
                                                                              
                                                  
module smoke_tb;
  reg clk = 1'b0;
  reg reset_n = 1'b0;
  reg cs = 1'b0;
  reg we = 1'b0;
  reg [7:0] address = 8'h00;
  reg [31:0] write_data = 32'h0;
  wire [31:0] read_data;
  integer pass_count = 0;
  integer total_count = 0;
  integer total_op_cycles = 0;
  integer op_count = 0;

  xtea dut(.clk(clk), .reset_n(reset_n), .cs(cs), .we(we),
           .address(address), .write_data(write_data), .read_data(read_data));
  always #5 clk = ~clk;

  task bus_write;
    input [7:0] addr;
    input [31:0] data;
    begin
      @(negedge clk); address = addr; write_data = data; cs = 1'b1; we = 1'b1;
      @(posedge clk); #1;
      @(negedge clk); cs = 1'b0; we = 1'b0; address = 8'h00; write_data = 32'h0;
    end
  endtask

  task run_operation;
    input mode;
    input [63:0] block;
    input [63:0] expected;
    integer cycles;
    reg seen_busy;
    reg case_ok;
    begin
      bus_write(8'h10, 32'h00010203);
      bus_write(8'h11, 32'h04050607);
      bus_write(8'h12, 32'h08090a0b);
      bus_write(8'h13, 32'h0c0d0e0f);
      bus_write(8'h20, block[63:32]);
      bus_write(8'h21, block[31:0]);
      bus_write(8'h0a, {31'h0, mode});
      bus_write(8'h08, 32'h00000002);

      address = 8'h09; cs = 1'b1; we = 1'b0;
      cycles = 0;
      seen_busy = 1'b0;
      while (!(seen_busy && (read_data[0] === 1'b1)) && cycles < 100) begin
        @(posedge clk); cycles = cycles + 1; #1;
        if (read_data[0] === 1'b0) seen_busy = 1'b1;
      end
      case_ok = seen_busy && (cycles == 66);
      @(negedge clk); address = 8'h30; #1;
      if (read_data !== expected[63:32]) case_ok = 1'b0;
      address = 8'h31; #1;
      if (read_data !== expected[31:0]) case_ok = 1'b0;
      cs = 1'b0; address = 8'h00;

      total_count = total_count + 1;
      op_count = op_count + 1;
      total_op_cycles = total_op_cycles + cycles;
      if (case_ok) pass_count = pass_count + 1;
      else $display("CHECK_FAILED mode=%0d block=%016x expected=%016x cycles=%0d", mode, block, expected, cycles);
    end
  endtask

  initial begin
    repeat (2) @(posedge clk);
    #1; reset_n = 1'b1;
    run_operation(1'b1, 64'h4142434445464748, 64'h497df3d072612cb5);
    run_operation(1'b0, 64'h497df3d072612cb5, 64'h4142434445464748);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
    $finish;
  end
endmodule
