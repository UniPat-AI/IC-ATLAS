`timescale 1ns/1ps
                                                                                
                                                                                   
                                                                                
module reference_tb;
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
  reg interface_ok = 1'b1;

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

  task check_read;
    input [7:0] addr;
    input [31:0] expected;
    begin
      @(negedge clk); address = addr; cs = 1'b1; we = 1'b0; #1;
      if (read_data !== expected) begin
        interface_ok = 1'b0;
        $display("CHECK_FAILED address=%02x expected=%08x got=%08x", addr, expected, read_data);
      end
      cs = 1'b0; address = 8'h00; #1;
    end
  endtask

  task run_operation;
    input mode;
    input [7:0] mode_address;
    input [127:0] key;
    input [63:0] block;
    input [63:0] expected;
    integer cycles;
    reg seen_busy;
    reg case_ok;
                                                
    reg [8*40:1] functional_group;
                                              
    begin
      bus_write(8'h10, key[127:96]);
      bus_write(8'h11, key[95:64]);
      bus_write(8'h12, key[63:32]);
      bus_write(8'h13, key[31:0]);
      bus_write(8'h20, block[63:32]);
      bus_write(8'h21, block[31:0]);
      bus_write(mode_address, {31'h0, mode});
      bus_write(8'h08, 32'h00000002);

      address = 8'h09; cs = 1'b1; we = 1'b0;
      cycles = 0;
      seen_busy = 1'b0;
      while (!(seen_busy && (read_data[0] === 1'b1)) && cycles < 100) begin
        @(posedge clk); cycles = cycles + 1; #1;
        if (read_data[0] === 1'b0) seen_busy = 1'b1;
      end
      case_ok = interface_ok && seen_busy && (cycles == 66);
      @(negedge clk); address = 8'h30; #1;
      if (read_data !== expected[63:32]) case_ok = 1'b0;
      address = 8'h31; #1;
      if (read_data !== expected[31:0]) case_ok = 1'b0;
      cs = 1'b0; address = 8'h00;

      total_count = total_count + 1;
      op_count = op_count + 1;
      total_op_cycles = total_op_cycles + cycles;
      if (case_ok) pass_count = pass_count + 1;
      else $display("CHECK_FAILED mode=%0d key=%032x block=%016x expected=%016x cycles=%0d", mode, key, block, expected, cycles);
                                                  
      case (total_count)
        1, 2: functional_group = "F01_published_vector";
        3, 4: functional_group = "F02_zero_vector";
        5, 6: functional_group = "F03_mode_alias";
        7, 8: functional_group = "F04_pattern_vector";
        default: functional_group = "UNKNOWN";
      endcase
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"operation_%0d\",\"passed\":%0s}", functional_group, total_count, (case_ok === 1'b1) ? "true" : "false");
                                                
    end
  endtask

  initial begin
    repeat (2) @(posedge clk);
    #1;
    if (read_data !== 32'h0) interface_ok = 1'b0;
    reset_n = 1'b1;
    check_read(8'h00, 32'h78746561);
    check_read(8'h01, 32'h2d313238);
    check_read(8'h02, 32'h302e3630);
    check_read(8'h09, 32'h00000001);
    check_read(8'hff, 32'h00000000);

    run_operation(1'b1, 8'h0a, 128'h000102030405060708090a0b0c0d0e0f, 64'h4142434445464748, 64'h497df3d072612cb5);
    run_operation(1'b0, 8'h0a, 128'h000102030405060708090a0b0c0d0e0f, 64'h497df3d072612cb5, 64'h4142434445464748);
    run_operation(1'b1, 8'h0a, 128'h00000000000000000000000000000000, 64'h0000000000000000, 64'hdee9d4d8f7131ed9);
    run_operation(1'b0, 8'h0a, 128'h00000000000000000000000000000000, 64'hdee9d4d8f7131ed9, 64'h0000000000000000);
    run_operation(1'b1, 8'h0c, 128'hffffffffffffffffffffffffffffffff, 64'hffffffffffffffff, 64'h28fc2891e623566a);
    run_operation(1'b0, 8'h0c, 128'hffffffffffffffffffffffffffffffff, 64'h28fc2891e623566a, 64'hffffffffffffffff);
    run_operation(1'b1, 8'h0a, 128'h00112233445566778899aabbccddeeff, 64'h0123456789abcdef, 64'hb8bf2821622b5b30);
    run_operation(1'b0, 8'h0a, 128'h00112233445566778899aabbccddeeff, 64'hb8bf2821622b5b30, 64'h0123456789abcdef);

    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
                                                
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", total_count, pass_count);
                                              
    $finish;
  end
endmodule
