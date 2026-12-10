`timescale 1ns/1ps
module pin_session;
reg clk;
reg rst;
reg [127:0] input1;
reg input2;
reg [255:0] input3;
reg [1:0] input0;
reg input4;
wire [127:0] output1;
wire output0;
dut model (.clk(clk),
.rst(rst),
.input1(input1),
.input2(input2),
.input3(input3),
.input0(input0),
.input4(input4),
.output1(output1),
.output0(output0));
integer n;
reg [389:0] bits;
initial begin
clk=0;
rst=0;
input1=0;
input2=0;
input3=0;
input0=0;
input4=0;
#1;
forever begin
n=$fscanf(32'h80000000,"%b",bits);
if(n!=1) $finish;
{clk,rst,input1,input2,input3,input0,input4}=bits;
#25;
$display("%b",{output1,output0});
$fflush;
end
end
endmodule
