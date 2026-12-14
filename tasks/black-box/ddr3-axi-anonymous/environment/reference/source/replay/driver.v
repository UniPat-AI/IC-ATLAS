`timescale 1ns/1ps
module tb;
reg clk=0;
reg [0:0] rst=0;
reg [0:0] input13=0;
reg [31:0] input7=0;
reg [3:0] input18=0;
reg [7:0] input6=0;
reg [1:0] input0=0;
reg [0:0] input3=0;
reg [31:0] input10=0;
reg [3:0] input12=0;
reg [0:0] input17=0;
reg [0:0] input11=0;
reg [0:0] input9=0;
reg [31:0] input15=0;
reg [3:0] input14=0;
reg [7:0] input16=0;
reg [1:0] input4=0;
reg [0:0] input2=0;
reg [31:0] input5=0;
reg [0:0] input1=0;
reg [1:0] input8=0;
wire [0:0] output10;
wire [0:0] output19;
wire [0:0] output2;
wire [1:0] output21;
wire [3:0] output0;
wire [0:0] output9;
wire [0:0] output3;
wire [31:0] output7;
wire [1:0] output23;
wire [3:0] output15;
wire [0:0] output13;
wire [14:0] output11;
wire [2:0] output5;
wire [0:0] output8;
wire [0:0] output18;
wire [0:0] output12;
wire [0:0] output20;
wire [0:0] output6;
wire [0:0] output1;
wire [0:0] output16;
wire [31:0] output22;
wire [0:0] output4;
wire [3:0] output17;
wire [0:0] output14;
dut u(
.clk(clk),
.rst(rst),
.input13(input13),
.input7(input7),
.input18(input18),
.input6(input6),
.input0(input0),
.input3(input3),
.input10(input10),
.input12(input12),
.input17(input17),
.input11(input11),
.input9(input9),
.input15(input15),
.input14(input14),
.input16(input16),
.input4(input4),
.input2(input2),
.input5(input5),
.input1(input1),
.input8(input8),
.output10(output10),
.output19(output19),
.output2(output2),
.output21(output21),
.output0(output0),
.output9(output9),
.output3(output3),
.output7(output7),
.output23(output23),
.output15(output15),
.output13(output13),
.output11(output11),
.output5(output5),
.output8(output8),
.output18(output18),
.output12(output12),
.output20(output20),
.output6(output6),
.output1(output1),
.output16(output16),
.output22(output22),
.output4(output4),
.output17(output17),
.output14(output14)
);
integer code; reg [4095:0] input_path,output_path,vcd_path; integer stim,trace;
initial begin
if($value$plusargs("input=%s",input_path))stim=$fopen(input_path,"r");else stim=32'h80000000;
if($value$plusargs("output=%s",output_path))trace=$fopen(output_path,"w");else trace=32'h80000001;
if(stim==0||trace==0)$fatal(1,"file unavailable");
if($value$plusargs("vcd=%s",vcd_path)) begin $dumpfile(vcd_path);$dumpvars(0,u); end
while (!$feof(stim)) begin
code=$fscanf(stim,"%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h",rst, input13, input7, input18, input6, input0, input3, input10, input12, input17, input11, input9, input15, input14, input16, input4, input2, input5, input1, input8);
if(code==-1||(code==0&&$feof(stim))) begin $fclose(stim);$fclose(trace);$finish;end
if(code!=20) $fatal(1,"incomplete row");
#4;
$fwrite(trace,"%b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b\n",output10, output19, output2, output21, output0, output9, output3, output7, output23, output15, output13, output11, output5, output8, output18, output12, output20, output6, output1, output16, output22, output4, output17, output14);
#1 clk=1; #5 clk=0;
end
$fclose(stim);$fclose(trace);$finish;
end
endmodule
