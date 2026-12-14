`timescale 1fs/1fs
module cp_netlist_events;
string input_path,output_path,wave_path;
integer input_fd,output_fd,got,op,drives,samples;
time tick,cursor,capture_start_fs,finish_time_fs; integer has_finish_time;
event settled;
reg [960:0] payload;
reg [0:0] clk;
reg [0:0] rst;
reg [0:0] input1;
reg [0:0] input5;
reg [0:0] input3;
reg [287:0] input21;
reg [0:0] input2;
reg [0:0] input20;
reg [7:0] input22;
reg [0:0] input12;
reg [0:0] input9;
reg [0:0] input18;
reg [0:0] input10;
reg [0:0] input7;
reg [31:0] input13;
reg [0:0] input19;
reg [3:0] input4;
reg [31:0] input6;
reg [3:0] input8;
reg [0:0] input23;
reg [255:0] input11;
reg [31:0] input16;
reg [0:0] input17;
reg [255:0] input14;
reg [31:0] input15;
reg [0:0] input0;
reg [0:0] input24;
wire [0:0] output20;
wire [0:0] output25;
wire [0:0] output15;
wire [0:0] output6;
wire [31:0] output8;
wire [0:0] output21;
wire [287:0] output19;
wire [35:0] output22;
wire [0:0] output23;
wire [7:0] output7;
wire [0:0] output18;
wire [0:0] output3;
wire [0:0] output14;
wire [0:0] output2;
wire [0:0] output0;
wire [31:0] output12;
wire [0:0] output11;
wire [3:0] output13;
wire [0:0] output24;
wire [0:0] output10;
wire [0:0] output17;
wire [255:0] output5;
wire [31:0] output1;
wire [0:0] output9;
wire [255:0] output16;
wire [31:0] output4;
chip dut_inst(.clk(clk),.rst(rst),.input1(input1),.input5(input5),.input3(input3),.input21(input21),.input2(input2),.input20(input20),.input22(input22),.input12(input12),.input9(input9),.input18(input18),.input10(input10),.input7(input7),.input13(input13),.input19(input19),.input4(input4),.input6(input6),.input8(input8),.input23(input23),.input11(input11),.input16(input16),.input17(input17),.input14(input14),.input15(input15),.input0(input0),.input24(input24),.output20(output20),.output25(output25),.output15(output15),.output6(output6),.output8(output8),.output21(output21),.output19(output19),.output22(output22),.output23(output23),.output7(output7),.output18(output18),.output3(output3),.output14(output14),.output2(output2),.output0(output0),.output12(output12),.output11(output11),.output13(output13),.output24(output24),.output10(output10),.output17(output17),.output5(output5),.output1(output1),.output9(output9),.output16(output16),.output4(output4));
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
got=$fscanf(input_fd,"%d %d %h",op,tick,payload);
if(got!=-1&&got!=3)$fatal(1,"invalid trusted event record");
if(got==3)begin
if(tick<cursor)$fatal(1,"backward physical time");
if(tick>cursor) #(tick-cursor); cursor=tick;
if(op==0)begin
{clk,rst,input1,input5,input3,input21,input2,input20,input22,input12,input9,input18,input10,input7,input13,input19,input4,input6,input8,input23,input11,input16,input17,input14,input15,input0,input24}=payload;
$chip_power_settle(settled); @settled; drives=drives+1;
end else if(op==1)begin
$chip_power_settle(settled); @settled;
$fdisplay(output_fd,"R %0d %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b",tick,output20,output25,output15,output6,output8,output21,output19,output22,output23,output7,output18,output3,output14,output2,output0,output12,output11,output13,output24,output10,output17,output5,output1,output9,output16,output4);
$fflush(output_fd);
samples=samples+1;
end else $fatal(1,"invalid operation");
end end
$fclose(input_fd);$fclose(output_fd);
$display("COMPLETE %0d %0d %0d",drives,samples,cursor);
if(has_finish_time && finish_time_fs>cursor) #(finish_time_fs-cursor);
$display("ACTUAL_FINISH_FS %0d",$time);$finish;
end endmodule
