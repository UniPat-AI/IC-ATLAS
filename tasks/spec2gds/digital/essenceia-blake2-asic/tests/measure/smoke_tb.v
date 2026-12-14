`timescale 1ns/1ps

                                                                               
                                                                           
                                                     
module smoke_tb;
  reg clk = 0, rst_n = 0, ena = 1;
  reg [7:0] ui_in = 0, uio_in = 0;
  wire [7:0] uo_out, uio_out, uio_oe;
  integer pass_count = 0, total_count = 0;
  integer total_op_cycles = 0, op_count = 0;
  integer cycle_count = 0, op_start, got, timeout;
  integer transaction_limit;
  reg [255:0] observed, expected;
  tt_um_essen dut(.*);
  always #5 clk = ~clk;
  always @(posedge clk) cycle_count <= cycle_count + 1;

  task put;
    input [1:0] cmd; input [7:0] data;
    begin
      @(negedge clk); uio_in[0]=0;
      if (cmd != 0)
        while ((uio_out[3] !== 1'b1) && (cycle_count-op_start < transaction_limit))
          @(negedge clk);
      ui_in=data; uio_in[2:0]={cmd,1'b1};
    end
  endtask
  task idle;
    begin @(negedge clk); ui_in=0; uio_in[2:0]=0; end
  endtask
  task configure;
    input [5:0] nn; input [63:0] ll; integer j;
    begin
      put(0,0); put(0,{2'b00,nn});
      for(j=0;j<8;j=j+1) put(0,ll[j*8 +: 8]);
    end
  endtask
  task run_message;
    input [5:0] nn; input [23:0] message; input [255:0] exp;
    begin
      transaction_limit=1024+65536+256*nn;
      op_start=cycle_count+1; configure(nn,3);
      put(1,message[23:16]); put(2,message[15:8]); put(3,message[7:0]);
      repeat(61) put(2,0); idle;
      collect(nn,exp);
    end
  endtask
  task collect;
    input integer nn; input [255:0] exp;
    begin
      got=-1; timeout=0; observed=0; expected=exp;
      while((got<nn)&&(cycle_count-op_start < transaction_limit)) begin
        @(posedge clk); #1;
        if(uio_out[7]) begin
          if(got>=0) observed[255-got*8 -: 8]=uo_out;
          got=got+1;
        end
        timeout=timeout+1;
      end
      total_count=total_count+1; op_count=op_count+1;
      total_op_cycles=total_op_cycles+(cycle_count-op_start+1);
      if((got==nn)&&(observed===expected))
        pass_count=pass_count+1;
      else $display("mismatch nn=%0d got=%0d observed=%064h expected=%064h",nn,got,observed,expected);
      idle; repeat(3) @(posedge clk);
    end
  endtask

  initial begin
    repeat(4) @(posedge clk); @(negedge clk); rst_n=1; uio_in[5:4]=0;
    repeat(2) @(posedge clk);
    run_message(32,24'h616263,256'h508c5e8c327c14e2e1a72ba34eeb452f37458b209ed63a294d999b4c86675982);
    run_message(32,24'h636174,256'h8984fa8b82801281a6ca4c3aefea2f6d0efb87f63c51b3fd11445532530df520);
    run_message(16,24'h646f67,256'h45359cfa893bde4446086f814dc1af8700000000000000000000000000000000);
    $display("IC_ATLAS_METRIC=pass_count=%0d",pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d",total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d",total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d",op_count);
    if(pass_count!=total_count) $fatal(1,"BLAKE2s directed mismatch");
    $finish;
  end
endmodule
