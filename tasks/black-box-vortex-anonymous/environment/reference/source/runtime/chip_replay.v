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
chip model (.clk(clk),.rst(rst),.input0(input0),.input1(input1),.input2(input2),.input3(input3),.input4(input4),.input5(input5),.input6(input6),.input7(input7),.input8(input8),.output0(output0),.output1(output1),.output2(output2),.output3(output3),.output4(output4),.output5(output5),.output6(output6),.output7(output7),.output8(output8),.output9(output9));
integer fi,fo,n,rows;
reg [1182:0] bits;
reg [4095:0] input_path, output_path;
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
if(!$value$plusargs("INPUT=%s",input_path)) $fatal(1,"missing input");
if(!$value$plusargs("OUTPUT=%s",output_path)) $fatal(1,"missing output");
fi=$fopen(input_path,"r"); fo=$fopen(output_path,"w");
if(fi==0 || fo==0) $fatal(1,"file open failure");
rows=0; #1;
while(!$feof(fi)) begin
n=$fscanf(fi,"%b\n",bits);
if(n!=1) $fatal(1,"invalid input row");
{clk,rst,input0,input1,input2,input3,input4,input5,input6,input7,input8}=bits;
 #25;
$fdisplay(fo,"%b",{output0,output1,output2,output3,output4,output5,output6,output7,output8,output9,model.sram0_we,model.sram0_re,model.sram0_addr,model.sram0_wdata,model.sram0_rdata,model.sram1_we,model.sram1_re,model.sram1_addr,model.sram1_wdata,model.sram1_rdata,model.sram2_we,model.sram2_re,model.sram2_addr,model.sram2_wdata,model.sram2_rdata,model.sram3_we,model.sram3_re,model.sram3_addr,model.sram3_wdata,model.sram3_rdata,model.sram4_we,model.sram4_re,model.sram4_addr,model.sram4_wdata,model.sram4_rdata,model.sram5_we,model.sram5_re,model.sram5_addr,model.sram5_wdata,model.sram5_rdata,model.sram6_we,model.sram6_re,model.sram6_addr,model.sram6_wdata,model.sram6_rdata,model.sram7_we,model.sram7_re,model.sram7_addr,model.sram7_wdata,model.sram7_rdata,model.sram8_we,model.sram8_re,model.sram8_addr,model.sram8_wdata,model.sram8_rdata,model.sram9_we,model.sram9_re,model.sram9_addr,model.sram9_wdata,model.sram9_rdata,model.sram10_we,model.sram10_re,model.sram10_addr,model.sram10_wdata,model.sram10_rdata,model.sram11_we,model.sram11_re,model.sram11_addr,model.sram11_wdata,model.sram11_rdata,model.sram12_we,model.sram12_re,model.sram12_addr,model.sram12_wdata,model.sram12_rdata,model.sram13_we,model.sram13_re,model.sram13_addr,model.sram13_wdata,model.sram13_rdata,model.sram14_we,model.sram14_re,model.sram14_addr,model.sram14_wdata,model.sram14_rdata,model.sram15_we,model.sram15_re,model.sram15_addr,model.sram15_wdata,model.sram15_rdata,model.sram16_we,model.sram16_re,model.sram16_addr,model.sram16_wdata,model.sram16_wmask,model.sram16_rdata,model.sram17_we,model.sram17_re,model.sram17_addr,model.sram17_wdata,model.sram17_wmask,model.sram17_rdata,model.sram18_we,model.sram18_re,model.sram18_addr,model.sram18_wdata,model.sram18_wmask,model.sram18_rdata,model.sram19_we,model.sram19_re,model.sram19_addr,model.sram19_wdata,model.sram19_wmask,model.sram19_rdata});
rows=rows+1;
end
$fclose(fi); $fclose(fo); $finish;
end
endmodule
