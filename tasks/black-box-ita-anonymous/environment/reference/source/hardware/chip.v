// The circuit observed by the probe: the core (top module dut, the submission) connected to SRAM 0 (sram_1r1w.v).
// The circuit inputs are the functional inputs only; every SRAM 0 pin is also a circuit output. The byte mask of
// SRAM 0 is tied to all ones and its reset pin is the circuit reset rst (active low).
module chip(clk, rst, input0, input1, input2, input3, input4, input5, input6, input7, output0, output1, output2, output3, output4, output5, sram0_we, sram0_re, sram0_waddr, sram0_raddr, sram0_wdata, sram0_rdata);
  input clk, rst;
  input [383:0] input0;
  input input1;
  input [380:0] input2;
  input [127:0] input3;
  input input4, input5, input6;
  input [127:0] input7;
  output [127:0] output0;
  output output1, output2, output3, output4, output5;
  output sram0_we, sram0_re;
  output [3:0] sram0_waddr, sram0_raddr;
  output [415:0] sram0_wdata;
  output [415:0] sram0_rdata;
  dut core (.clk(clk), .rst(rst), .input0(input0), .input1(input1), .input2(input2), .input3(input3), .input4(input4),
    .input5(input5), .input6(input6), .input7(input7), .output0(output0), .output1(output1), .output2(output2),
    .output3(output3), .output4(output4), .output5(output5), .sram0_we(sram0_we), .sram0_re(sram0_re),
    .sram0_waddr(sram0_waddr), .sram0_raddr(sram0_raddr), .sram0_wdata(sram0_wdata), .sram0_rdata(sram0_rdata));
  sram_1r1w #(.WORDS(16), .ABITS(4), .WIDTH(416), .BYTE(8), .INIT_ZERO(0), .RDATA_RST(0)) sram0 (.clk(clk), .rst_n(rst),
    .we(sram0_we), .re(sram0_re), .waddr(sram0_waddr), .raddr(sram0_raddr), .wdata(sram0_wdata), .wmask({52{1'b1}}),
    .rdata(sram0_rdata));
endmodule
