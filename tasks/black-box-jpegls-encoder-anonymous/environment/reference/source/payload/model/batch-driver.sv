`timescale 1fs/1fs
module cp_netlist_tb;
integer inputs_fd,outputs_fd,got; event settled;
reg [8191:0] input_path,output_path,wave_path; reg [63:0] capture_start_fs,capture_end_fs;
integer has_capture_end;
reg [0:0] clk = 0;
reg [0:0] rst = 0;
reg [0:0] input4 = 0;
reg [13:0] input1 = 0;
reg [13:0] input3 = 0;
reg [0:0] input0 = 0;
reg [7:0] input2 = 0;
wire [0:0] output0;
wire [0:0] output1;
wire [15:0] output2;
wire [0:0] sram0_we;
wire [13:0] sram0_waddr;
wire [7:0] sram0_wdata;
wire [13:0] sram0_raddr;
wire [7:0] sram0_rdata;
wire [0:0] sram1_we;
wire [8:0] sram1_waddr;
wire [12:0] sram1_wdata;
wire [8:0] sram1_raddr;
wire [12:0] sram1_rdata;
reg [0:0] output0__pre;
reg [0:0] output1__pre;
reg [15:0] output2__pre;
reg [0:0] sram0_we__pre;
reg [13:0] sram0_waddr__pre;
reg [7:0] sram0_wdata__pre;
reg [13:0] sram0_raddr__pre;
reg [7:0] sram0_rdata__pre;
reg [0:0] sram1_we__pre;
reg [8:0] sram1_waddr__pre;
reg [12:0] sram1_wdata__pre;
reg [8:0] sram1_raddr__pre;
reg [12:0] sram1_rdata__pre;
dut dut_inst(.clk(clk),.rst(rst),.input4(input4),.input1(input1),.input3(input3),.input0(input0),.input2(input2),.output0(output0),.output1(output1),.output2(output2),.sram0_we(sram0_we),.sram0_waddr(sram0_waddr),.sram0_wdata(sram0_wdata),.sram0_raddr(sram0_raddr),.sram0_rdata(sram0_rdata),.sram1_we(sram1_we),.sram1_waddr(sram1_waddr),.sram1_wdata(sram1_wdata),.sram1_raddr(sram1_raddr),.sram1_rdata(sram1_rdata));
initial begin
if($value$plusargs("OWN_VCD=%s",wave_path)) begin
if(!$value$plusargs("OWN_START_FS=%d",capture_start_fs))$fatal(1,"capture start absent");
has_capture_end=$value$plusargs("OWN_END_FS=%d",capture_end_fs);
if(has_capture_end && capture_end_fs<=capture_start_fs)$fatal(1,"capture end must follow start");
$dumpfile(wave_path); #(capture_start_fs); $dumpvars(0,dut_inst);
if(has_capture_end)begin #(capture_end_fs-capture_start_fs); $dumpoff; end end end
initial begin
if(!$value$plusargs("INPUT=%s",input_path)||!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"case paths absent");
inputs_fd=$fopen(input_path,"r"); outputs_fd=$fopen(output_path,"w");
if(!inputs_fd||!outputs_fd)$fatal(1,"case open failed");
while(!$feof(inputs_fd))begin
got=$fscanf(inputs_fd,"%d %d %d %d %d %d",rst,input4,input1,input3,input0,input2);
if(got==6)begin
$chip_power_settle(settled); @settled;
#4000000; $chip_power_settle(settled); @settled;
output0__pre=output0; output1__pre=output1; output2__pre=output2; sram0_we__pre=sram0_we; sram0_waddr__pre=sram0_waddr; sram0_wdata__pre=sram0_wdata; sram0_raddr__pre=sram0_raddr; sram0_rdata__pre=sram0_rdata; sram1_we__pre=sram1_we; sram1_waddr__pre=sram1_waddr; sram1_wdata__pre=sram1_wdata; sram1_raddr__pre=sram1_raddr; sram1_rdata__pre=sram1_rdata;
#1000000; clk=1; $chip_power_settle(settled); @settled;
#4000000; $chip_power_settle(settled); @settled;
$fdisplay(outputs_fd,"%b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b",output0__pre,output1__pre,output2__pre,sram0_we__pre,sram0_waddr__pre,sram0_wdata__pre,sram0_raddr__pre,sram1_we__pre,sram1_waddr__pre,sram1_wdata__pre,sram1_raddr__pre,sram0_we,sram0_waddr,sram0_wdata,sram0_raddr,sram1_we,sram1_waddr,sram1_wdata,sram1_raddr,sram0_rdata__pre,sram1_rdata__pre,sram0_rdata,sram1_rdata);
#1000000; clk=0;
end else if(!$feof(inputs_fd))$fatal(1,"incomplete original input row");
end $fclose(inputs_fd); $fclose(outputs_fd); $finish; end endmodule
