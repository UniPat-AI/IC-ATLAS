`timescale 1ns/1ps
module pin_replay;
reg clk;
reg rst;
reg input0;
reg [1023:0] input1;
reg [1:0] input2;
reg [105:0] input3;
reg [1:0] input4;
reg input5;
reg [31:0] input6;
reg [11:0] input7;
reg input8;
reg [31:0] sram0_rdata;
reg [31:0] sram1_rdata;
reg [31:0] sram2_rdata;
reg [31:0] sram3_rdata;
reg [31:0] sram4_rdata;
reg [31:0] sram5_rdata;
reg [31:0] sram6_rdata;
reg [31:0] sram7_rdata;
reg [31:0] sram8_rdata;
reg [31:0] sram9_rdata;
reg [31:0] sram10_rdata;
reg [31:0] sram11_rdata;
reg [31:0] sram12_rdata;
reg [31:0] sram13_rdata;
reg [31:0] sram14_rdata;
reg [31:0] sram15_rdata;
reg [31:0] sram16_rdata;
reg [31:0] sram17_rdata;
reg [31:0] sram18_rdata;
reg [31:0] sram19_rdata;
wire [31:0] output0;
wire [1:0] output1;
wire [1:0] output2;
wire [1023:0] output3;
wire [105:0] output4;
wire output5;
wire [51:0] output6;
wire output7;
wire [1:0] output8;
wire [127:0] output9;
wire sram0_we;
wire sram0_re;
wire [5:0] sram0_addr;
wire [31:0] sram0_wdata;
wire sram1_we;
wire sram1_re;
wire [5:0] sram1_addr;
wire [31:0] sram1_wdata;
wire sram2_we;
wire sram2_re;
wire [5:0] sram2_addr;
wire [31:0] sram2_wdata;
wire sram3_we;
wire sram3_re;
wire [5:0] sram3_addr;
wire [31:0] sram3_wdata;
wire sram4_we;
wire sram4_re;
wire [5:0] sram4_addr;
wire [31:0] sram4_wdata;
wire sram5_we;
wire sram5_re;
wire [5:0] sram5_addr;
wire [31:0] sram5_wdata;
wire sram6_we;
wire sram6_re;
wire [5:0] sram6_addr;
wire [31:0] sram6_wdata;
wire sram7_we;
wire sram7_re;
wire [5:0] sram7_addr;
wire [31:0] sram7_wdata;
wire sram8_we;
wire sram8_re;
wire [5:0] sram8_addr;
wire [31:0] sram8_wdata;
wire sram9_we;
wire sram9_re;
wire [5:0] sram9_addr;
wire [31:0] sram9_wdata;
wire sram10_we;
wire sram10_re;
wire [5:0] sram10_addr;
wire [31:0] sram10_wdata;
wire sram11_we;
wire sram11_re;
wire [5:0] sram11_addr;
wire [31:0] sram11_wdata;
wire sram12_we;
wire sram12_re;
wire [5:0] sram12_addr;
wire [31:0] sram12_wdata;
wire sram13_we;
wire sram13_re;
wire [5:0] sram13_addr;
wire [31:0] sram13_wdata;
wire sram14_we;
wire sram14_re;
wire [5:0] sram14_addr;
wire [31:0] sram14_wdata;
wire sram15_we;
wire sram15_re;
wire [5:0] sram15_addr;
wire [31:0] sram15_wdata;
wire sram16_we;
wire sram16_re;
wire [9:0] sram16_addr;
wire [31:0] sram16_wdata;
wire [3:0] sram16_wmask;
wire sram17_we;
wire sram17_re;
wire [9:0] sram17_addr;
wire [31:0] sram17_wdata;
wire [3:0] sram17_wmask;
wire sram18_we;
wire sram18_re;
wire [9:0] sram18_addr;
wire [31:0] sram18_wdata;
wire [3:0] sram18_wmask;
wire sram19_we;
wire sram19_re;
wire [9:0] sram19_addr;
wire [31:0] sram19_wdata;
wire [3:0] sram19_wmask;
dut model (
.clk(clk),
.rst(rst),
.input0(input0),
.input1(input1),
.input2(input2),
.input3(input3),
.input4(input4),
.input5(input5),
.input6(input6),
.input7(input7),
.input8(input8),
.output0(output0),
.output1(output1),
.output2(output2),
.output3(output3),
.output4(output4),
.output5(output5),
.output6(output6),
.output7(output7),
.output8(output8),
.output9(output9),
.sram0_we(sram0_we),
.sram0_re(sram0_re),
.sram0_addr(sram0_addr),
.sram0_wdata(sram0_wdata),
.sram0_rdata(sram0_rdata),
.sram1_we(sram1_we),
.sram1_re(sram1_re),
.sram1_addr(sram1_addr),
.sram1_wdata(sram1_wdata),
.sram1_rdata(sram1_rdata),
.sram2_we(sram2_we),
.sram2_re(sram2_re),
.sram2_addr(sram2_addr),
.sram2_wdata(sram2_wdata),
.sram2_rdata(sram2_rdata),
.sram3_we(sram3_we),
.sram3_re(sram3_re),
.sram3_addr(sram3_addr),
.sram3_wdata(sram3_wdata),
.sram3_rdata(sram3_rdata),
.sram4_we(sram4_we),
.sram4_re(sram4_re),
.sram4_addr(sram4_addr),
.sram4_wdata(sram4_wdata),
.sram4_rdata(sram4_rdata),
.sram5_we(sram5_we),
.sram5_re(sram5_re),
.sram5_addr(sram5_addr),
.sram5_wdata(sram5_wdata),
.sram5_rdata(sram5_rdata),
.sram6_we(sram6_we),
.sram6_re(sram6_re),
.sram6_addr(sram6_addr),
.sram6_wdata(sram6_wdata),
.sram6_rdata(sram6_rdata),
.sram7_we(sram7_we),
.sram7_re(sram7_re),
.sram7_addr(sram7_addr),
.sram7_wdata(sram7_wdata),
.sram7_rdata(sram7_rdata),
.sram8_we(sram8_we),
.sram8_re(sram8_re),
.sram8_addr(sram8_addr),
.sram8_wdata(sram8_wdata),
.sram8_rdata(sram8_rdata),
.sram9_we(sram9_we),
.sram9_re(sram9_re),
.sram9_addr(sram9_addr),
.sram9_wdata(sram9_wdata),
.sram9_rdata(sram9_rdata),
.sram10_we(sram10_we),
.sram10_re(sram10_re),
.sram10_addr(sram10_addr),
.sram10_wdata(sram10_wdata),
.sram10_rdata(sram10_rdata),
.sram11_we(sram11_we),
.sram11_re(sram11_re),
.sram11_addr(sram11_addr),
.sram11_wdata(sram11_wdata),
.sram11_rdata(sram11_rdata),
.sram12_we(sram12_we),
.sram12_re(sram12_re),
.sram12_addr(sram12_addr),
.sram12_wdata(sram12_wdata),
.sram12_rdata(sram12_rdata),
.sram13_we(sram13_we),
.sram13_re(sram13_re),
.sram13_addr(sram13_addr),
.sram13_wdata(sram13_wdata),
.sram13_rdata(sram13_rdata),
.sram14_we(sram14_we),
.sram14_re(sram14_re),
.sram14_addr(sram14_addr),
.sram14_wdata(sram14_wdata),
.sram14_rdata(sram14_rdata),
.sram15_we(sram15_we),
.sram15_re(sram15_re),
.sram15_addr(sram15_addr),
.sram15_wdata(sram15_wdata),
.sram15_rdata(sram15_rdata),
.sram16_we(sram16_we),
.sram16_re(sram16_re),
.sram16_addr(sram16_addr),
.sram16_wdata(sram16_wdata),
.sram16_wmask(sram16_wmask),
.sram16_rdata(sram16_rdata),
.sram17_we(sram17_we),
.sram17_re(sram17_re),
.sram17_addr(sram17_addr),
.sram17_wdata(sram17_wdata),
.sram17_wmask(sram17_wmask),
.sram17_rdata(sram17_rdata),
.sram18_we(sram18_we),
.sram18_re(sram18_re),
.sram18_addr(sram18_addr),
.sram18_wdata(sram18_wdata),
.sram18_wmask(sram18_wmask),
.sram18_rdata(sram18_rdata),
.sram19_we(sram19_we),
.sram19_re(sram19_re),
.sram19_addr(sram19_addr),
.sram19_wdata(sram19_wdata),
.sram19_wmask(sram19_wmask),
.sram19_rdata(sram19_rdata)
);
integer fi,fo,n,rows;
reg [1822:0] bits;
reg [4095:0] input_path, output_path, wave_path;
integer capture_start,capture_end;
initial begin
clk=0;
rst=0;
input0=0;
input1=0;
input2=0;
input3=0;
input4=0;
input5=0;
input6=0;
input7=0;
input8=0;
sram0_rdata=0;
sram1_rdata=0;
sram2_rdata=0;
sram3_rdata=0;
sram4_rdata=0;
sram5_rdata=0;
sram6_rdata=0;
sram7_rdata=0;
sram8_rdata=0;
sram9_rdata=0;
sram10_rdata=0;
sram11_rdata=0;
sram12_rdata=0;
sram13_rdata=0;
sram14_rdata=0;
sram15_rdata=0;
sram16_rdata=0;
sram17_rdata=0;
sram18_rdata=0;
sram19_rdata=0;
if(!$value$plusargs("INPUT=%s",input_path)) $fatal(1,"missing input");
if(!$value$plusargs("OUTPUT=%s",output_path)) $fatal(1,"missing output");
fi=$fopen(input_path,"r"); fo=$fopen(output_path,"w");
if(fi==0 || fo==0) $fatal(1,"file open failure");
rows=0; #1;
while(!$feof(fi)) begin
n=$fscanf(fi,"%b\n",bits);
if(n!=1) $fatal(1,"invalid input row");
{clk,rst,input0,input1,input2,input3,input4,input5,input6,input7,input8}=bits[1822:640];
 #1;
{sram0_rdata,sram1_rdata,sram2_rdata,sram3_rdata,sram4_rdata,sram5_rdata,sram6_rdata,sram7_rdata,sram8_rdata,sram9_rdata,sram10_rdata,sram11_rdata,sram12_rdata,sram13_rdata,sram14_rdata,sram15_rdata,sram16_rdata,sram17_rdata,sram18_rdata,sram19_rdata}=bits[639:0];
 #24;
$fdisplay(fo,"%b",{output0,output1,output2,output3,output4,output5,output6,output7,output8,output9,sram0_we,sram0_re,sram0_addr,sram0_wdata,sram1_we,sram1_re,sram1_addr,sram1_wdata,sram2_we,sram2_re,sram2_addr,sram2_wdata,sram3_we,sram3_re,sram3_addr,sram3_wdata,sram4_we,sram4_re,sram4_addr,sram4_wdata,sram5_we,sram5_re,sram5_addr,sram5_wdata,sram6_we,sram6_re,sram6_addr,sram6_wdata,sram7_we,sram7_re,sram7_addr,sram7_wdata,sram8_we,sram8_re,sram8_addr,sram8_wdata,sram9_we,sram9_re,sram9_addr,sram9_wdata,sram10_we,sram10_re,sram10_addr,sram10_wdata,sram11_we,sram11_re,sram11_addr,sram11_wdata,sram12_we,sram12_re,sram12_addr,sram12_wdata,sram13_we,sram13_re,sram13_addr,sram13_wdata,sram14_we,sram14_re,sram14_addr,sram14_wdata,sram15_we,sram15_re,sram15_addr,sram15_wdata,sram16_we,sram16_re,sram16_addr,sram16_wdata,sram16_wmask,sram17_we,sram17_re,sram17_addr,sram17_wdata,sram17_wmask,sram18_we,sram18_re,sram18_addr,sram18_wdata,sram18_wmask,sram19_we,sram19_re,sram19_addr,sram19_wdata,sram19_wmask});
rows=rows+1;
end
$fclose(fi); $fclose(fo); $finish;
end
initial begin
if($value$plusargs("WAVE=%s",wave_path)) begin
if(!$value$plusargs("CAPTURE_START=%d",capture_start) || !$value$plusargs("CAPTURE_END=%d",capture_end)) $fatal(1,"missing capture window");
if(capture_start<0 || capture_end<=capture_start) $fatal(1,"invalid capture window");
 #(capture_start); $dumpfile(wave_path); $dumpvars(0,model);
 #(capture_end-capture_start); $dumpoff;
end
end
endmodule
