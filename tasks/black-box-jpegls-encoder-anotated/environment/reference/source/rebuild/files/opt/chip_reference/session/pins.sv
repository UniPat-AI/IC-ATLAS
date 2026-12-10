`timescale 1fs/1fs
module public_pin_model;
integer got,op; time tick,cursor; event settled;
reg [39:0] payload;
function automatic [39:0] initial_word;
reg [39:0] word;
begin
if(!$value$plusargs("PUBLIC_INITIAL_WORD=%b",word)) $fatal(1,"initial public word absent");
initial_word=word; end endfunction
reg [0:0] clk = (initial_word() >> 39);
reg [0:0] rst = (initial_word() >> 38);
reg [0:0] input4 = (initial_word() >> 37);
reg [13:0] input1 = (initial_word() >> 23);
reg [13:0] input3 = (initial_word() >> 9);
reg [0:0] input0 = (initial_word() >> 8);
reg [7:0] input2 = (initial_word() >> 0);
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
dut model(.clk(clk),.rst(rst),.input4(input4),.input1(input1),.input3(input3),.input0(input0),.input2(input2),.output0(output0),.output1(output1),.output2(output2),.sram0_we(sram0_we),.sram0_waddr(sram0_waddr),.sram0_wdata(sram0_wdata),.sram0_raddr(sram0_raddr),.sram0_rdata(sram0_rdata),.sram1_we(sram1_we),.sram1_waddr(sram1_waddr),.sram1_wdata(sram1_wdata),.sram1_raddr(sram1_raddr),.sram1_rdata(sram1_rdata));
initial begin cursor=0;
$chip_power_settle(settled); @settled;
$display("CPROBE -15 %0d %b %b %b %b %b %b %b %b %b %b %b %b %b",cursor,output0,output1,output2,sram0_we,sram0_waddr,sram0_wdata,sram0_raddr,sram0_rdata,sram1_we,sram1_waddr,sram1_wdata,sram1_raddr,sram1_rdata); $fflush();
forever begin
got=$fscanf(32'h80000000,"%d %d %b",op,tick,payload);
if(got==-1) $finish;
if(got!=3) $fatal(1,"invalid public operation");
if(tick<cursor) $fatal(1,"backward time");
if(tick>cursor) #(tick-cursor); cursor=tick;
if(op==0) begin
{clk,rst,input4,input1,input3,input0,input2}=payload;
end else if(op!=1 && op!=2) $fatal(1,"unknown public operation");
$chip_power_settle(settled); @settled;
$display("CPROBE -15 %0d %b %b %b %b %b %b %b %b %b %b %b %b %b",cursor,output0,output1,output2,sram0_we,sram0_waddr,sram0_wdata,sram0_raddr,sram0_rdata,sram1_we,sram1_waddr,sram1_wdata,sram1_raddr,sram1_rdata); $fflush();
end end endmodule
