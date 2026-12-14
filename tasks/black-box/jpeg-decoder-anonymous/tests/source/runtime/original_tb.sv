`timescale 1ns/1ps
module jpeg_ext_tb;
reg clk = 0;
reg rst = 0;
reg input0 = 0;
reg [31:0] input1 = 0;
reg input2 = 0;
reg input3 = 0;
reg [3:0] input4 = 0;
reg [7:0] sram0_rdata = 'bx;
reg [31:0] sram1_rdata = 'bx;
reg [31:0] sram2_rdata = 'bx;
reg [31:0] sram3_rdata = 'bx;
wire [7:0] output0;
wire [15:0] output1;
wire [15:0] output2;
wire output3;
wire [15:0] output4;
wire output5;
wire [7:0] output6;
wire [7:0] output7;
wire output8;
wire [15:0] output9;
wire sram0_we;
wire [7:0] sram0_addr;
wire [7:0] sram0_wdata;
wire sram1_we;
wire [8:0] sram1_waddr;
wire [8:0] sram1_raddr;
wire [31:0] sram1_wdata;
wire sram2_we;
wire [7:0] sram2_waddr;
wire [7:0] sram2_raddr;
wire [31:0] sram2_wdata;
wire sram3_we;
wire [7:0] sram3_waddr;
wire [7:0] sram3_raddr;
wire [31:0] sram3_wdata;
dut dut_inst(.clk(clk),.rst(rst),.input0(input0),.input1(input1),.input2(input2),.input3(input3),.input4(input4),.output0(output0),.output1(output1),.output2(output2),.output3(output3),.output4(output4),.output5(output5),.output6(output6),.output7(output7),.output8(output8),.output9(output9),.sram0_we(sram0_we),.sram0_addr(sram0_addr),.sram0_wdata(sram0_wdata),.sram0_rdata(sram0_rdata),.sram1_we(sram1_we),.sram1_waddr(sram1_waddr),.sram1_raddr(sram1_raddr),.sram1_wdata(sram1_wdata),.sram1_rdata(sram1_rdata),.sram2_we(sram2_we),.sram2_waddr(sram2_waddr),.sram2_raddr(sram2_raddr),.sram2_wdata(sram2_wdata),.sram2_rdata(sram2_rdata),.sram3_we(sram3_we),.sram3_waddr(sram3_waddr),.sram3_raddr(sram3_raddr),.sram3_wdata(sram3_wdata),.sram3_rdata(sram3_rdata));
reg [7:0] high_sram0_rdata;
reg [31:0] high_sram1_rdata;
reg [31:0] high_sram2_rdata;
reg [31:0] high_sram3_rdata;
integer fd,got,cycle; reg [8191:0] input_path; reg [39:0] host;
initial begin
if (!$value$plusargs("INPUT=%s",input_path)) $fatal(1,"input path absent");
fd=$fopen(input_path,"r"); if(!fd)$fatal(1,"input open failed");
cycle=0; while(!$feof(fd)) begin
got=$fscanf(fd,"%h %b %b %b %b",host,high_sram0_rdata,high_sram1_rdata,high_sram2_rdata,high_sram3_rdata); if(got==5) begin
{rst,input0,input1,input4,input3,input2}=host;
#4; $write("J %0d L %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b\n",cycle,high_sram0_rdata,high_sram1_rdata,high_sram2_rdata,high_sram3_rdata,output0,output1,output2,output3,output4,output5,output6,output7,output8,output9,sram0_we,sram0_addr,sram0_wdata,sram1_we,sram1_waddr,sram1_raddr,sram1_wdata,sram2_we,sram2_waddr,sram2_raddr,sram2_wdata,sram3_we,sram3_waddr,sram3_raddr,sram3_wdata);
#1; clk=1;
#1;
sram0_rdata=high_sram0_rdata;
sram1_rdata=high_sram1_rdata;
sram2_rdata=high_sram2_rdata;
sram3_rdata=high_sram3_rdata;
#1;
$write("J %0d H %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b\n",cycle,sram0_rdata,sram1_rdata,sram2_rdata,sram3_rdata,output0,output1,output2,output3,output4,output5,output6,output7,output8,output9,sram0_we,sram0_addr,sram0_wdata,sram1_we,sram1_waddr,sram1_raddr,sram1_wdata,sram2_we,sram2_waddr,sram2_raddr,sram2_wdata,sram3_we,sram3_waddr,sram3_raddr,sram3_wdata);
#3; clk=0; cycle=cycle+1;
end else if(!$feof(fd)) $fatal(1,"malformed input row"); end
$fclose(fd); $finish; end
endmodule
