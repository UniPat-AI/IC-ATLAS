`timescale 1fs/1fs
module cp_netlist_events;
string input_path,output_path,wave_path;
integer input_fd,output_fd,got,op;
longint unsigned drives,samples;
time tick,cursor,capture_start_fs,finish_time_fs; integer has_finish_time;
event settled;
reg [129:0] payload;
function automatic [129:0] first_public_word;
reg [8191:0] first_path; reg [129:0] first_word; integer first_fd,first_got,first_op; time first_tick;
begin if(!$value$plusargs("INPUT=%s",first_path))$fatal(1,"first input absent");
first_fd=$fopen(first_path,"r");if(!first_fd)$fatal(1,"first input open failed");
first_got=$fscanf(first_fd,"%d %d %h",first_op,first_tick,first_word);$fclose(first_fd);
if(first_got!=3||first_op!=0)$fatal(1,"first complete original D absent");
first_public_word=first_word;end endfunction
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
if($value$plusargs("OWN_VCD=%s",wave_path))begin
if(!$value$plusargs("OWN_START_FS=%d",capture_start_fs))$fatal(1,"capture boundary absent");
$dumpfile(wave_path); #(capture_start_fs); $dumpvars(0,dut_inst); end end
initial begin
if(!$value$plusargs("INPUT=%s",input_path)||!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"case paths absent");
input_fd=$fopen(input_path,"r"); output_fd=$fopen(output_path,"w");
if(!input_fd||!output_fd)$fatal(1,"case open failed");
cursor=0;drives=0;samples=0; has_finish_time=$value$plusargs("FINISH_TIME_FS=%d",finish_time_fs);
while(!$feof(input_fd))begin
got=$fscanf(input_fd,"%d %d %h\n",op,tick,payload);
if(got!=-1&&got!=3)$fatal(1,"invalid trusted event record");
if(got==3)begin
if(tick<cursor)$fatal(1,"backward physical time");
if(tick>cursor) #(tick-cursor); cursor=tick;
if(op==0)begin
{clk,rst,input0,input1,input2,input3}=payload;
$chip_power_settle(settled); @settled; drives=drives+1;
end else if(op==1)begin
$chip_power_settle(settled); @settled;
$fdisplay(output_fd,"R %0d %b %h %b %h %h %b %b %h %h %h %b %b %h %h",tick,output0,output1,output2,output3,output4,output5,output6,output7,output8,output9,output10,output11,output12,output13);
samples=samples+1;
end else $fatal(1,"invalid operation");
end end
$fclose(input_fd);$fclose(output_fd);
$display("COMPLETE %0d %0d %0d",drives,samples,cursor);
if(has_finish_time && finish_time_fs>cursor) #(finish_time_fs-cursor);
$display("ACTUAL_FINISH_FS %0d",$time);$finish;
end endmodule
