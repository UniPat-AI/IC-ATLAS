`timescale 1ns/1ps
module pin_replay;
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
integer fi,fo,n,rows;
reg [389:0] bits;
reg [4095:0] input_path, output_path, wave_path;
integer capture_start,capture_end;
initial begin
clk=0;
rst=0;
input1=0;
input2=0;
input3=0;
input0=0;
input4=0;
if(!$value$plusargs("INPUT=%s",input_path)) $fatal(1,"missing input");
if(!$value$plusargs("OUTPUT=%s",output_path)) $fatal(1,"missing output");
fi=$fopen(input_path,"r"); fo=$fopen(output_path,"w");
if(fi==0 || fo==0) $fatal(1,"file open failure");
rows=0; #1;
while(!$feof(fi)) begin
n=$fscanf(fi,"%b\n",bits);
if(n!=1) $fatal(1,"invalid input row");
{clk,rst,input1,input2,input3,input0,input4}=bits;
 #25;
$fdisplay(fo,"%b",{output1,output0});
rows=rows+1; if(rows>200000) $fatal(1,"row bound exceeded");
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
