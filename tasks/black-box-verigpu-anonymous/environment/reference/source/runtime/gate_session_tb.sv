`timescale 1fs/1fs
module cp_netlist_session;
integer input_fd,output_fd,got,op; time tick,cursor; event settled;
string output_path;
reg [129:0] payload;
function automatic [129:0] first_public_word;
reg [129:0] word; begin
if(!$value$plusargs("INITIAL=%h",word)) $fatal(1,"explicit initial pins absent");
first_public_word=word; end endfunction
reg [0:0] clk = (first_public_word() >> 129);
reg [0:0] rst = (first_public_word() >> 128);
reg [31:0] input0 = (first_public_word() >> 96);
reg [31:0] input1 = (first_public_word() >> 64);
reg [31:0] input2 = (first_public_word() >> 32);
reg [31:0] input3 = (first_public_word() >> 0);
wire [0:0] output0;
wire [31:0] output1;
wire [0:0] output2;
wire [31:0] output3;
wire [31:0] output4;
wire [0:0] output5;
wire [0:0] output6;
wire [31:0] output7;
wire [31:0] output8;
wire [31:0] output9;
wire [0:0] output10;
wire [0:0] output11;
wire [31:0] output12;
wire [31:0] output13;
dut dut_inst(.clk(clk),.rst(rst),.input0(input0),.input1(input1),.input2(input2),.input3(input3),.output0(output0),.output1(output1),.output2(output2),.output3(output3),.output4(output4),.output5(output5),.output6(output6),.output7(output7),.output8(output8),.output9(output9),.output10(output10),.output11(output11),.output12(output12),.output13(output13));
initial begin
input_fd=$fopen("/dev/stdin","r");
if(!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"output path absent");
output_fd=$fopen(output_path,"w");
if(!input_fd||!output_fd)$fatal(1,"transport open failed");
cursor=0;
while(!$feof(input_fd))begin
got=$fscanf(input_fd,"%d %d %h",op,tick,payload);
if(got!=-1&&got!=3)$fatal(1,"invalid event record");
if(got==3)begin
if(tick<cursor)$fatal(1,"backward physical time");
if(tick>cursor)#(tick-cursor);cursor=tick;
if(op==0)begin {clk,rst,input0,input1,input2,input3}=payload; end
else if(op!=1)$fatal(1,"invalid event operation");
$chip_power_settle(settled);@settled;
$fdisplay(output_fd,"O %0d %b %b %b %b %b %b %b %b %b %b %b %b %b %b",$time,output0,output1,output2,output3,output4,output5,output6,output7,output8,output9,output10,output11,output12,output13);
$fflush(output_fd);
end end
$fclose(input_fd);$fclose(output_fd);$finish;end endmodule
