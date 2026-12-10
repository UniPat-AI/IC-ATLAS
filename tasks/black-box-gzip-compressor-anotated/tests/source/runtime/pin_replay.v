`timescale 1ns/1ps
module pin_replay;
reg clk;
reg rst;
reg input1;
reg [7:0] input0;
reg input3;
reg input2;
reg [13:0] sram0_rdata;
reg [7:0] sram1_rdata;
reg [7:0] sram2_rdata;
reg [7:0] sram3_rdata;
reg [7:0] sram4_rdata;
reg [25:0] sram5_rdata;
reg [65:0] sram6_rdata;
reg [17:0] sram7_rdata;
reg [17:0] sram8_rdata;
reg [34:0] sram9_rdata;
wire output1;
wire output4;
wire [31:0] output2;
wire output3;
wire [3:0] output0;
wire sram0_we;
wire sram0_re;
wire [11:0] sram0_addr;
wire [13:0] sram0_wdata;
wire sram1_we;
wire [11:0] sram1_waddr;
wire [11:0] sram1_raddr;
wire [7:0] sram1_wdata;
wire sram2_we;
wire [11:0] sram2_waddr;
wire [11:0] sram2_raddr;
wire [7:0] sram2_wdata;
wire sram3_we;
wire [11:0] sram3_waddr;
wire [11:0] sram3_raddr;
wire [7:0] sram3_wdata;
wire sram4_we;
wire [11:0] sram4_waddr;
wire [11:0] sram4_raddr;
wire [7:0] sram4_wdata;
wire sram5_we;
wire [13:0] sram5_waddr;
wire [13:0] sram5_raddr;
wire [25:0] sram5_wdata;
wire sram6_we;
wire [9:0] sram6_waddr;
wire [9:0] sram6_raddr;
wire [65:0] sram6_wdata;
wire sram7_we;
wire [11:0] sram7_waddr;
wire [11:0] sram7_raddr;
wire [17:0] sram7_wdata;
wire sram8_we;
wire [7:0] sram8_addr;
wire [17:0] sram8_wdata;
wire sram9_we;
wire [9:0] sram9_waddr;
wire [9:0] sram9_raddr;
wire [34:0] sram9_wdata;
dut model (.clk(clk),
.rst(rst),
.input1(input1),
.input0(input0),
.input3(input3),
.input2(input2),
.output1(output1),
.output4(output4),
.output2(output2),
.output3(output3),
.output0(output0),
.sram0_we(sram0_we),
.sram0_re(sram0_re),
.sram0_addr(sram0_addr),
.sram0_wdata(sram0_wdata),
.sram0_rdata(sram0_rdata),
.sram1_we(sram1_we),
.sram1_waddr(sram1_waddr),
.sram1_raddr(sram1_raddr),
.sram1_wdata(sram1_wdata),
.sram1_rdata(sram1_rdata),
.sram2_we(sram2_we),
.sram2_waddr(sram2_waddr),
.sram2_raddr(sram2_raddr),
.sram2_wdata(sram2_wdata),
.sram2_rdata(sram2_rdata),
.sram3_we(sram3_we),
.sram3_waddr(sram3_waddr),
.sram3_raddr(sram3_raddr),
.sram3_wdata(sram3_wdata),
.sram3_rdata(sram3_rdata),
.sram4_we(sram4_we),
.sram4_waddr(sram4_waddr),
.sram4_raddr(sram4_raddr),
.sram4_wdata(sram4_wdata),
.sram4_rdata(sram4_rdata),
.sram5_we(sram5_we),
.sram5_waddr(sram5_waddr),
.sram5_raddr(sram5_raddr),
.sram5_wdata(sram5_wdata),
.sram5_rdata(sram5_rdata),
.sram6_we(sram6_we),
.sram6_waddr(sram6_waddr),
.sram6_raddr(sram6_raddr),
.sram6_wdata(sram6_wdata),
.sram6_rdata(sram6_rdata),
.sram7_we(sram7_we),
.sram7_waddr(sram7_waddr),
.sram7_raddr(sram7_raddr),
.sram7_wdata(sram7_wdata),
.sram7_rdata(sram7_rdata),
.sram8_we(sram8_we),
.sram8_addr(sram8_addr),
.sram8_wdata(sram8_wdata),
.sram8_rdata(sram8_rdata),
.sram9_we(sram9_we),
.sram9_waddr(sram9_waddr),
.sram9_raddr(sram9_raddr),
.sram9_wdata(sram9_wdata),
.sram9_rdata(sram9_rdata));
integer fi,fo,n,rows;
reg [221:0] bits;
reg [4095:0] input_path, output_path, wave_path;
integer capture_start,capture_end;
initial begin
clk=0;
rst=0;
input1=0;
input0=0;
input3=0;
input2=0;
sram0_rdata=0;
sram1_rdata=0;
sram2_rdata=0;
sram3_rdata=0;
sram4_rdata=0;
sram5_rdata=0;
sram6_rdata=0;
sram7_rdata=0;
sram8_rdata=0;
sram9_rdata=0;
if(!$value$plusargs("INPUT=%s",input_path)) $fatal(1,"missing input");
if(!$value$plusargs("OUTPUT=%s",output_path)) $fatal(1,"missing output");
fi=$fopen(input_path,"r"); fo=$fopen(output_path,"w");
if(fi==0 || fo==0) $fatal(1,"file open failure");
rows=0; #1;
while(!$feof(fi)) begin
n=$fscanf(fi,"%b\n",bits);
if(n!=1) $fatal(1,"invalid input row");
{clk,rst,input1,input0,input3,input2}=bits[221:209];
 #1;
{sram0_rdata,sram1_rdata,sram2_rdata,sram3_rdata,sram4_rdata,sram5_rdata,sram6_rdata,sram7_rdata,sram8_rdata,sram9_rdata}=bits[208:0];
 #24;
$fdisplay(fo,"%b",{output1,output4,output2,output3,output0,sram0_we,sram0_re,sram0_addr,sram0_wdata,sram1_we,sram1_waddr,sram1_raddr,sram1_wdata,sram2_we,sram2_waddr,sram2_raddr,sram2_wdata,sram3_we,sram3_waddr,sram3_raddr,sram3_wdata,sram4_we,sram4_waddr,sram4_raddr,sram4_wdata,sram5_we,sram5_waddr,sram5_raddr,sram5_wdata,sram6_we,sram6_waddr,sram6_raddr,sram6_wdata,sram7_we,sram7_waddr,sram7_raddr,sram7_wdata,sram8_we,sram8_addr,sram8_wdata,sram9_we,sram9_waddr,sram9_raddr,sram9_wdata});
rows=rows+1;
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
