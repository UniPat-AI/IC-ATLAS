`timescale 1ns/1ps
module pin_replay;
reg clk;
reg rst;
reg input0;
reg [111:0] input1;
reg [127:0] input2;
reg [511:0] input3;
wire [127:0] output0;
wire output1;
wire output2;
wire [39:0] output3;
wire output4;
wire [11:0] output5;
wire output6;
wire [63:0] output7;
wire [63:0] output8;
chip model (.clk(clk), .rst(rst), .input0(input0), .input1(input1), .input2(input2), .input3(input3), .output0(output0), .output1(output1), .output2(output2), .output3(output3), .output4(output4), .output5(output5), .output6(output6), .output7(output7), .output8(output8));
reg [754:0] bits;
string input_path, output_path;
integer fi, fo, n, rows;
initial begin
clk = 0;
rst = 0;
input0 = 0;
input1 = 0;
input2 = 0;
input3 = 0;
if (!$value$plusargs("INPUT=%s", input_path)) $fatal(1, "missing input");
if (!$value$plusargs("OUTPUT=%s", output_path)) $fatal(1, "missing output");
fi = $fopen(input_path, "r"); fo = $fopen(output_path, "w");
if (fi == 0 || fo == 0) $fatal(1, "file open failure");
rows = 0; #1;
while (!$feof(fi)) begin
n = $fscanf(fi, "%b\n", bits);
if (n != 1) $fatal(1, "invalid input row");
{clk, rst, input0, input1, input2, input3} = bits;
#25;
$fdisplay(fo, "%b", {output0, output1, output2, output3, output4, output5, output6, output7, output8, model.sram0_we0, model.sram0_we1, model.sram0_waddr0, model.sram0_waddr1, model.sram0_raddr0, model.sram0_raddr1, model.sram0_wdata0, model.sram0_wdata1, model.sram0_rdata0, model.sram0_rdata1, model.sram1_we, model.sram1_waddr, model.sram1_raddr0, model.sram1_raddr1, model.sram1_wdata, model.sram1_rdata0, model.sram1_rdata1, model.sram2_we, model.sram2_waddr, model.sram2_raddr0, model.sram2_raddr1, model.sram2_wdata, model.sram2_rdata0, model.sram2_rdata1, model.sram3_we, model.sram3_waddr, model.sram3_raddr0, model.sram3_raddr1, model.sram3_wdata, model.sram3_rdata0, model.sram3_rdata1, model.sram4_we, model.sram4_waddr, model.sram4_raddr0, model.sram4_raddr1, model.sram4_wdata, model.sram4_rdata0, model.sram4_rdata1, model.sram5_we, model.sram5_waddr, model.sram5_raddr0, model.sram5_raddr1, model.sram5_wdata, model.sram5_rdata0, model.sram5_rdata1, model.sram6_we, model.sram6_waddr, model.sram6_raddr0, model.sram6_raddr1, model.sram6_wdata, model.sram6_rdata0, model.sram6_rdata1, model.sram7_we, model.sram7_waddr, model.sram7_raddr0, model.sram7_raddr1, model.sram7_wdata, model.sram7_rdata0, model.sram7_rdata1, model.sram8_we, model.sram8_waddr, model.sram8_raddr0, model.sram8_raddr1, model.sram8_wdata, model.sram8_rdata0, model.sram8_rdata1, model.sram9_we, model.sram9_waddr, model.sram9_raddr0, model.sram9_raddr1, model.sram9_wdata, model.sram9_rdata0, model.sram9_rdata1, model.sram10_we, model.sram10_waddr, model.sram10_raddr0, model.sram10_raddr1, model.sram10_wdata, model.sram10_rdata0, model.sram10_rdata1, model.sram11_we, model.sram11_waddr, model.sram11_raddr0, model.sram11_raddr1, model.sram11_wdata, model.sram11_rdata0, model.sram11_rdata1, model.sram12_we, model.sram12_waddr, model.sram12_raddr0, model.sram12_raddr1, model.sram12_wdata, model.sram12_rdata0, model.sram12_rdata1, model.sram13_we, model.sram13_waddr, model.sram13_raddr0, model.sram13_raddr1, model.sram13_wdata, model.sram13_rdata0, model.sram13_rdata1, model.sram14_we, model.sram14_waddr, model.sram14_raddr0, model.sram14_raddr1, model.sram14_wdata, model.sram14_rdata0, model.sram14_rdata1, model.sram15_we, model.sram15_waddr, model.sram15_raddr0, model.sram15_raddr1, model.sram15_wdata, model.sram15_rdata0, model.sram15_rdata1, model.sram16_we, model.sram16_waddr, model.sram16_raddr0, model.sram16_raddr1, model.sram16_wdata, model.sram16_rdata0, model.sram16_rdata1});
rows = rows + 1;
end
$fclose(fi); $fclose(fo); $finish;
end
endmodule
