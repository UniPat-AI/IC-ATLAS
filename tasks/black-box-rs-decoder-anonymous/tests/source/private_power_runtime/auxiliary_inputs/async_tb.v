`timescale 1ns/1ps
module tb;
reg clk=0, rst=0, input1=0;
reg [7:0] input0=0;
wire [7:0] output0;
wire output1, output2;
wire [7:0] sram0_rdata;
wire [7:0] sram0_raddr;
wire [7:0] sram0_waddr;
wire [7:0] sram0_wdata;
wire sram0_we;
wire sram0_re;
wire [7:0] sram1_rdata;
wire [7:0] sram1_raddr;
wire [7:0] sram1_waddr;
wire [7:0] sram1_wdata;
wire sram1_we;
wire sram1_re;
wire [7:0] sram2_rdata;
wire [7:0] sram2_raddr;
wire [7:0] sram2_waddr;
wire [7:0] sram2_wdata;
wire sram2_we;
wire sram2_re;
wire [7:0] sram3_rdata;
wire [7:0] sram3_raddr;
wire [7:0] sram3_waddr;
wire [7:0] sram3_wdata;
wire sram3_we;
wire sram3_re;
chip u(.clk(clk),.rst(rst),.input0(input0),.input1(input1),.output0(output0),.output1(output1),.output2(output2),.sram0_we(sram0_we),.sram0_waddr(sram0_waddr),.sram0_wdata(sram0_wdata),.sram0_re(sram0_re),.sram0_raddr(sram0_raddr),.sram0_rdata(sram0_rdata),.sram1_we(sram1_we),.sram1_waddr(sram1_waddr),.sram1_wdata(sram1_wdata),.sram1_re(sram1_re),.sram1_raddr(sram1_raddr),.sram1_rdata(sram1_rdata),.sram2_we(sram2_we),.sram2_waddr(sram2_waddr),.sram2_wdata(sram2_wdata),.sram2_re(sram2_re),.sram2_raddr(sram2_raddr),.sram2_rdata(sram2_rdata),.sram3_we(sram3_we),.sram3_waddr(sram3_waddr),.sram3_wdata(sram3_wdata),.sram3_re(sram3_re),.sram3_raddr(sram3_raddr),.sram3_rdata(sram3_rdata));
reg [7:0] pre_output0;
reg pre_output1, pre_output2;
reg [7:0] pre_sram0_raddr;
reg [7:0] pre_sram0_waddr;
reg [7:0] pre_sram0_wdata;
reg pre_sram0_we;
reg pre_sram0_re;
reg [7:0] pre_sram1_raddr;
reg [7:0] pre_sram1_waddr;
reg [7:0] pre_sram1_wdata;
reg pre_sram1_we;
reg pre_sram1_re;
reg [7:0] pre_sram2_raddr;
reg [7:0] pre_sram2_waddr;
reg [7:0] pre_sram2_wdata;
reg pre_sram2_we;
reg pre_sram2_re;
reg [7:0] pre_sram3_raddr;
reg [7:0] pre_sram3_waddr;
reg [7:0] pre_sram3_wdata;
reg pre_sram3_we;
reg pre_sram3_re;
reg [8191:0] stim_path,out_path,vcd_path;
integer fi,fo,r;
reg [7:0] rv,cv,bv;
initial begin
 if (!$value$plusargs("stim=%s",stim_path) || !$value$plusargs("out=%s",out_path))
  $fatal(1,"REPLAY_ERROR missing files");
 fi=$fopen(stim_path,"r"); fo=$fopen(out_path,"w");
 if (!fi || !fo) $fatal(1,"REPLAY_ERROR file open");
 if ($value$plusargs("vcd=%s",vcd_path)) begin
  $dumpfile(vcd_path); $dumpvars(0,clk,rst,input0,input1,output0,output1,output2,sram0_we,sram0_waddr,sram0_wdata,sram0_re,sram0_raddr,sram0_rdata,sram1_we,sram1_waddr,sram1_wdata,sram1_re,sram1_raddr,sram1_rdata,sram2_we,sram2_waddr,sram2_wdata,sram2_re,sram2_raddr,sram2_rdata,sram3_we,sram3_waddr,sram3_wdata,sram3_re,sram3_raddr,sram3_rdata);
 end
 // Real pin reset and one clock edge precede every sampled row.
 clk=0; rst=1; input1=0; input0=0; #5 clk=1; #5 clk=0;
 r=$fscanf(fi,"%b %b %h",rv,cv,bv);
 while(r==3) begin
  clk=0; rst=rv[0]; input1=cv[0]; input0=bv;
  #4;
  pre_output0=output0; pre_output1=output1; pre_output2=output2;
  pre_sram0_raddr=sram0_raddr;
  pre_sram0_waddr=sram0_waddr;
  pre_sram0_wdata=sram0_wdata;
  pre_sram0_we=sram0_we;
  pre_sram0_re=sram0_re;
  pre_sram1_raddr=sram1_raddr;
  pre_sram1_waddr=sram1_waddr;
  pre_sram1_wdata=sram1_wdata;
  pre_sram1_we=sram1_we;
  pre_sram1_re=sram1_re;
  pre_sram2_raddr=sram2_raddr;
  pre_sram2_waddr=sram2_waddr;
  pre_sram2_wdata=sram2_wdata;
  pre_sram2_we=sram2_we;
  pre_sram2_re=sram2_re;
  pre_sram3_raddr=sram3_raddr;
  pre_sram3_waddr=sram3_waddr;
  pre_sram3_wdata=sram3_wdata;
  pre_sram3_we=sram3_we;
  pre_sram3_re=sram3_re;
  #1 clk=1;
  #4;
  $fwrite(fo,"%b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b\n",pre_output0,pre_output1,pre_output2,pre_sram0_raddr,pre_sram0_waddr,pre_sram0_wdata,pre_sram0_we,pre_sram0_re,pre_sram1_raddr,pre_sram1_waddr,pre_sram1_wdata,pre_sram1_we,pre_sram1_re,pre_sram2_raddr,pre_sram2_waddr,pre_sram2_wdata,pre_sram2_we,pre_sram2_re,pre_sram3_raddr,pre_sram3_waddr,pre_sram3_wdata,pre_sram3_we,pre_sram3_re,sram0_raddr,sram0_waddr,sram0_wdata,sram0_we,sram0_re,sram1_raddr,sram1_waddr,sram1_wdata,sram1_we,sram1_re,sram2_raddr,sram2_waddr,sram2_wdata,sram2_we,sram2_re,sram3_raddr,sram3_waddr,sram3_wdata,sram3_we,sram3_re,sram0_rdata,sram1_rdata,sram2_rdata,sram3_rdata);
  $fflush(fo);
  #1;
 r=$fscanf(fi,"%b %b %h",rv,cv,bv);
 end
 if(r!=-1 && !(r==0 && $feof(fi))) $fatal(1,"REPLAY_ERROR malformed row");
 $fclose(fi); $fclose(fo);
 $display("REPLAY_DONE"); $finish;
end
endmodule
