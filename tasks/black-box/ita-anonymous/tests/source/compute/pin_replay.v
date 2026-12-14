`timescale 1ns/1ps
// Core replay: row k applies the functional inputs at 1+25k ns, the recorded sram0_rdata at 2+25k ns and samples every
// core output at 26+25k ns.
module pin_replay;
reg clk;
reg rst;
reg [383:0] input0;
reg input1;
reg [380:0] input2;
reg [127:0] input3;
reg input4;
reg input5;
reg input6;
reg [127:0] input7;
reg [415:0] sram0_rdata;
wire [127:0] output0;
wire output1;
wire output2;
wire output3;
wire output4;
wire output5;
wire sram0_we;
wire sram0_re;
wire [3:0] sram0_waddr;
wire [3:0] sram0_raddr;
wire [415:0] sram0_wdata;
dut model(.clk(clk),.rst(rst),.input0(input0),.input1(input1),.input2(input2),.input3(input3),.input4(input4),.input5(input5),.input6(input6),.input7(input7),.sram0_rdata(sram0_rdata),.output0(output0),.output1(output1),.output2(output2),.output3(output3),.output4(output4),.output5(output5),.sram0_we(sram0_we),.sram0_re(sram0_re),.sram0_waddr(sram0_waddr),.sram0_raddr(sram0_raddr),.sram0_wdata(sram0_wdata));
reg[1442:0] bits;
reg[415:0] rdata_row;
string input_path,output_path,wave_path;integer fi,fo,n,capture_start,capture_end;
initial begin
clk=0;
rst=0;
input0=0;
input1=0;
input2=0;
input3=0;
input4=0;
input5=0;
input6=0;
input7=0;
sram0_rdata=0;
if(!$value$plusargs("INPUT=%s",input_path))$fatal(1,"missing input");if(!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"missing output");fi=$fopen(input_path,"r");fo=$fopen(output_path,"w");if(!fi||!fo)$fatal(1,"file open");#1;while(!$feof(fi))begin n=$fscanf(fi,"%b\n",bits);if(n!=1)$fatal(1,"invalid row");
{clk,rst,input0,input1,input2,input3,input4,input5,input6,input7,rdata_row}=bits;
#1 sram0_rdata=rdata_row;
#24;$fdisplay(fo,"%b",{output0,output1,output2,output3,output4,output5,sram0_we,sram0_re,sram0_waddr,sram0_raddr,sram0_wdata});end $fclose(fi);$fclose(fo);$finish;end
initial begin if($value$plusargs("WAVE=%s",wave_path))begin if(!$value$plusargs("CAPTURE_START=%d",capture_start))$fatal(1,"window missing");if(!$value$plusargs("CAPTURE_END=%d",capture_end))$fatal(1,"window missing");#(capture_start);$dumpfile(wave_path);$dumpvars(0,model);#(capture_end-capture_start);$dumpoff;end end
endmodule
