// fft v2 black box: the core plus its three SRAMs. Inputs are the functional inputs only; every SRAM interface signal is
// an observable output.
module chip(clk, rst, input0, input1, input2, input3, output0, output1, output2, output3, output4, sram0_we, sram0_waddr, sram0_wdata, sram0_re, sram0_raddr, sram0_rdata, sram1_we, sram1_waddr, sram1_wdata, sram1_re, sram1_raddr, sram1_rdata, sram2_we, sram2_waddr, sram2_wdata, sram2_re, sram2_raddr, sram2_rdata);
  input clk, rst;
  input input0;
  input [15:0] input1;
  input [15:0] input2;
  input input3;
  output output0;
  output output1;
  output output2;
  output [15:0] output3;
  output [15:0] output4;
  output sram0_we;
  output [8:0] sram0_waddr;
  output [33:0] sram0_wdata;
  output sram0_re;
  output [8:0] sram0_raddr;
  output [33:0] sram0_rdata;
  output sram1_we;
  output [7:0] sram1_waddr;
  output [35:0] sram1_wdata;
  output sram1_re;
  output [7:0] sram1_raddr;
  output [35:0] sram1_rdata;
  output sram2_we;
  output [6:0] sram2_waddr;
  output [33:0] sram2_wdata;
  output sram2_re;
  output [6:0] sram2_raddr;
  output [33:0] sram2_rdata;
  dut core (.clk(clk), .rst(rst), .input0(input0), .input1(input1), .input2(input2), .input3(input3), .output0(output0), .output1(output1), .output2(output2), .output3(output3), .output4(output4),
    .sram0_we(sram0_we), .sram0_waddr(sram0_waddr), .sram0_wdata(sram0_wdata), .sram0_re(sram0_re), .sram0_raddr(sram0_raddr), .sram0_rdata(sram0_rdata),
    .sram1_we(sram1_we), .sram1_waddr(sram1_waddr), .sram1_wdata(sram1_wdata), .sram1_re(sram1_re), .sram1_raddr(sram1_raddr), .sram1_rdata(sram1_rdata),
    .sram2_we(sram2_we), .sram2_waddr(sram2_waddr), .sram2_wdata(sram2_wdata), .sram2_re(sram2_re), .sram2_raddr(sram2_raddr), .sram2_rdata(sram2_rdata));
  sram_dp #(.WORDS(512), .ABITS(9), .WIDTH(34), .INIT_ZERO(0)) ram0 (.clk(clk), .we(sram0_we), .waddr(sram0_waddr), .wdata(sram0_wdata), .re(sram0_re), .raddr(sram0_raddr), .rdata(sram0_rdata));
  sram_dp #(.WORDS(256), .ABITS(8), .WIDTH(36), .INIT_ZERO(0)) ram1 (.clk(clk), .we(sram1_we), .waddr(sram1_waddr), .wdata(sram1_wdata), .re(sram1_re), .raddr(sram1_raddr), .rdata(sram1_rdata));
  sram_dp #(.WORDS(128), .ABITS(7), .WIDTH(34), .INIT_ZERO(0)) ram2 (.clk(clk), .we(sram2_we), .waddr(sram2_waddr), .wdata(sram2_wdata), .re(sram2_re), .raddr(sram2_raddr), .rdata(sram2_rdata));
endmodule
