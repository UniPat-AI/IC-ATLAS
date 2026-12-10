`timescale 1fs/1fs
module cp_netlist_events;
string input_path,output_path,wave_path;
integer input_fd,output_fd,got,op,drives,samples;
time tick,cursor,capture_start_fs;
event settled;
reg [265:0] payload;
reg [0:0] clk;
reg [0:0] rst;
reg [0:0] input4;
reg [0:0] input9;
reg [31:0] input14;
reg [31:0] input5;
reg [31:0] input2;
reg [31:0] input8;
reg [31:0] input0;
reg [0:0] input6;
reg [0:0] input12;
reg [31:0] input13;
reg [0:0] input11;
reg [0:0] input3;
reg [31:0] input7;
reg [31:0] input1;
reg [0:0] input10;
reg [0:0] input15;
wire [0:0] output1;
wire [31:0] output4;
wire [0:0] output12;
wire [0:0] output2;
wire [3:0] output11;
wire [31:0] output5;
wire [31:0] output10;
wire [0:0] output3;
wire [4:0] output7;
wire [0:0] output6;
wire [0:0] output8;
wire [0:0] output0;
wire [0:0] output9;
chip dut_inst(.clk(clk),.rst(rst),.input4(input4),.input9(input9),.input14(input14),.input5(input5),.input2(input2),.input8(input8),.input0(input0),.input6(input6),.input12(input12),.input13(input13),.input11(input11),.input3(input3),.input7(input7),.input1(input1),.input10(input10),.input15(input15),.output1(output1),.output4(output4),.output12(output12),.output2(output2),.output11(output11),.output5(output5),.output10(output10),.output3(output3),.output7(output7),.output6(output6),.output8(output8),.output0(output0),.output9(output9));
initial begin
if($value$plusargs("OWN_VCD=%s",wave_path))begin
if(!$value$plusargs("OWN_START_FS=%d",capture_start_fs))$fatal(1,"capture boundary absent");
$dumpfile(wave_path); #(capture_start_fs); $dumpvars(0,dut_inst); end end
initial begin
if(!$value$plusargs("INPUT=%s",input_path)||!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"case paths absent");
input_fd=$fopen(input_path,"r"); output_fd=$fopen(output_path,"w");
if(!input_fd||!output_fd)$fatal(1,"case open failed");
cursor=0;drives=0;samples=0;
while(!$feof(input_fd))begin
got=$fscanf(input_fd,"%d %d %h\n",op,tick,payload);
if(got!=-1&&got!=3)$fatal(1,"invalid trusted event record");
if(got==3)begin
if(tick<cursor)$fatal(1,"backward physical time");
if(tick>cursor) #(tick-cursor); cursor=tick;
if(op==0)begin
{clk,rst,input4,input9,input14,input5,input2,input8,input0,input6,input12,input13,input11,input3,input7,input1,input10,input15}=payload;
$chip_power_settle(settled); @settled; drives=drives+1;
end else if(op==1)begin
$chip_power_settle(settled); @settled;
$fdisplay(output_fd,"R %0d %b %b %b %b %b %b %b %b %b %b %b %b %b",tick,output1,output4,output12,output2,output11,output5,output10,output3,output7,output6,output8,output0,output9);
samples=samples+1;
end else $fatal(1,"invalid operation");
end end
$fclose(input_fd);$fclose(output_fd);
$display("COMPLETE %0d %0d %0d",drives,samples,cursor);$finish;
end endmodule
