`timescale 1ns/1ps
module smoke_tb;
  reg clk=0, rst_n=0, ena=1;
  reg [7:0] ui_in=0, uio_in=0;
  wire [7:0] uo_out, uio_out, uio_oe;
  integer pass_count=0, total_count=0, total_op_cycles=0, op_count=0;
  tt_um_rejunity_1_58bit dut(.*);
  always #10 clk=~clk;
  task tick; begin @(posedge clk); #1; end endtask
  task run_case;
    input integer groups;
    input [7:0] w0,w1,w2,a0,a1,a2;
    input [359:0] expected;
    integer g,i;
    begin
      for(g=0;g<groups;g=g+1) begin
        ui_in=w0; uio_in=a0; tick;
        ui_in=w1; uio_in=a1; tick;
        ui_in=w2; uio_in=a2; tick;
      end
      ui_in=0; uio_in=0; repeat(3) tick;
      ena=0; tick; ena=1;
      for(i=0;i<45;i=i+1) begin
        if(i>0) tick;
        total_count=total_count+1;
        if(uo_out===expected[359-i*8 -: 8] && uio_out===0 && uio_oe===0)
          pass_count=pass_count+1;
        else $display("matrix mismatch op=%0d byte=%0d got=%02x expected=%02x",op_count,i,uo_out,expected[359-i*8 -: 8]);
      end
      tick;
      op_count=op_count+1; total_op_cycles=total_op_cycles+groups*3+49;
    end
  endtask
  initial begin
    repeat(4) tick; rst_n=1;
    run_case(8,8'h51,8'h1b,8'h09,8'h64,8'h9c,8'h50,360'h03fc0200000000000000000000000000000003fc0200000000000000000000000000000003fc02000000000000);
    run_case(10,8'h01,8'h03,8'h06,8'hc0,8'h60,8'h70,360'h000000000000000000000000fd0304000000000000000000fd030400000000000000000000000002fcfb000000);
    $display("IC_ATLAS_METRIC=pass_count=%0d",pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d",total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d",total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d",op_count);
    if(pass_count!=total_count) $fatal(1,"matrix output mismatch");
    $finish;
  end
endmodule
