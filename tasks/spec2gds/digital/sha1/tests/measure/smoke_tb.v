`timescale 1ns/1ps
                                                                            
                                                                         
                                                                                
                                               
                                                                              
                                                       
module smoke_tb;
  reg clk=0, reset_n=0, cs=0, we=0;
  reg [7:0] address=0; reg [31:0] write_data=0;
  reg status_ok = 1'b1;
  wire [31:0] read_data; wire error;
  integer pass_count=0,total_count=0,total_op_cycles=0,op_count=0;
  integer cycle_count=0,start_cycle,i; reg [159:0] got;
  sha1 dut(.clk(clk),.reset_n(reset_n),.cs(cs),.we(we),.address(address),
    .write_data(write_data),.read_data(read_data),.error(error));
  always #5 clk=~clk;
  always @(posedge clk) cycle_count=cycle_count+1;
  task wr; input [7:0] a; input [31:0] d; begin
    @(negedge clk);cs=1;we=1;address=a;write_data=d;
    @(posedge clk);#1;@(negedge clk);cs=0;we=0;address=0;write_data=0;
  end endtask
  task test_block; input [511:0] b; input [159:0] expected; begin
    status_ok = 1'b1;
    for(i=0;i<16;i=i+1) wr(8'h10+i,b[511-i*32 -: 32]);
    @(negedge clk);cs=1;we=1;address=8'h08;write_data=1;
    @(posedge clk);#1;start_cycle=cycle_count;op_count=op_count+1;
    @(negedge clk);cs=1;we=0;address=8'h09;write_data=0;#1;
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
    total_op_cycles=total_op_cycles+(cycle_count-start_cycle);
    got=0;
    for(i=0;i<5;i=i+1) begin @(negedge clk);address=8'h20+i;#1;got[159-i*32 -: 32]=read_data;end
    cs=0;address=0;total_count=total_count+1;
    if(status_ok && got===expected) pass_count=pass_count+1;
    else $display("status or digest mismatch got=%040x expected=%040x",got,expected);
  end endtask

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
    repeat(3) @(posedge clk);#1;reset_n=1;repeat(2) @(posedge clk);
    test_block(512'h80000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000,160'hda39a3ee5e6b4b0d3255bfef95601890afd80709);
    test_block(512'h61626380000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000018,160'ha9993e364706816aba3e25717850c26c9cd0d89d);
    bus_contract(160'ha9993e364706816aba3e25717850c26c9cd0d89d);
    $display("IC_ATLAS_METRIC=pass_count=%0d",pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d",total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d",total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d",op_count);
    $finish;
  end
endmodule
