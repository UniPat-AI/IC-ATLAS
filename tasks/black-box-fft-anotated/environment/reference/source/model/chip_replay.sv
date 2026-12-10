`timescale 1ns/1ps
module tb;
reg clk=0,rst=0,input0=0,input3=0;
reg [15:0] input1=0,input2=0;
wire output0,output1,output2;
wire [15:0] output3,output4;
wire sram0_we,sram0_re;
wire [8:0] sram0_waddr,sram0_raddr;
wire [33:0] sram0_wdata,sram0_rdata;
wire sram1_we,sram1_re;
wire [7:0] sram1_waddr,sram1_raddr;
wire [35:0] sram1_wdata,sram1_rdata;
wire sram2_we,sram2_re;
wire [6:0] sram2_waddr,sram2_raddr;
wire [33:0] sram2_wdata,sram2_rdata;
reg pre_output2;
reg [8:0] pre_sram0_raddr,pre_sram0_waddr;
reg [33:0] pre_sram0_wdata,pre_sram0_rdata;
reg pre_sram0_we,pre_sram0_re;
reg [7:0] pre_sram1_raddr,pre_sram1_waddr;
reg [35:0] pre_sram1_wdata,pre_sram1_rdata;
reg pre_sram1_we,pre_sram1_re;
reg [6:0] pre_sram2_raddr,pre_sram2_waddr;
reg [33:0] pre_sram2_wdata,pre_sram2_rdata;
reg pre_sram2_we,pre_sram2_re;
chip u(.clk(clk),.rst(rst),.input0(input0),.input1(input1),.input2(input2),.input3(input3),.output0(output0),.output1(output1),.output2(output2),.output3(output3),.output4(output4),.sram0_we(sram0_we),.sram0_waddr(sram0_waddr),.sram0_wdata(sram0_wdata),.sram0_re(sram0_re),.sram0_raddr(sram0_raddr),.sram0_rdata(sram0_rdata),.sram1_we(sram1_we),.sram1_waddr(sram1_waddr),.sram1_wdata(sram1_wdata),.sram1_re(sram1_re),.sram1_raddr(sram1_raddr),.sram1_rdata(sram1_rdata),.sram2_we(sram2_we),.sram2_waddr(sram2_waddr),.sram2_wdata(sram2_wdata),.sram2_re(sram2_re),.sram2_raddr(sram2_raddr),.sram2_rdata(sram2_rdata));
integer fi,fo,n;
reg [4095:0] stim_path,out_path;
initial begin
 if(!$value$plusargs("STIM=%s",stim_path)) $fatal(1,"missing STIM");
 if(!$value$plusargs("OUT=%s",out_path)) $fatal(1,"missing OUT");
 fi=$fopen(stim_path,"r");fo=$fopen(out_path,"w");
 if(!fi||!fo) $fatal(1,"cannot open replay files");
 while(!$feof(fi)) begin
  n=$fscanf(fi,"%b %b %h %h %b",rst,input0,input1,input2,input3);
  if(n==5) begin
   #4;pre_output2=output2;
   pre_sram0_raddr=sram0_raddr;pre_sram0_waddr=sram0_waddr;pre_sram0_wdata=sram0_wdata;pre_sram0_we=sram0_we;pre_sram0_re=sram0_re;pre_sram0_rdata=sram0_rdata;
   pre_sram1_raddr=sram1_raddr;pre_sram1_waddr=sram1_waddr;pre_sram1_wdata=sram1_wdata;pre_sram1_we=sram1_we;pre_sram1_re=sram1_re;pre_sram1_rdata=sram1_rdata;
   pre_sram2_raddr=sram2_raddr;pre_sram2_waddr=sram2_waddr;pre_sram2_wdata=sram2_wdata;pre_sram2_we=sram2_we;pre_sram2_re=sram2_re;pre_sram2_rdata=sram2_rdata;
   #1;clk=1'b1;
   #4;$fwrite(fo,"%b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b %b\n",output0,output1,output2,output3,output4,pre_output2,pre_sram0_raddr,pre_sram0_waddr,pre_sram0_wdata,pre_sram0_we,pre_sram0_re,pre_sram1_raddr,pre_sram1_waddr,pre_sram1_wdata,pre_sram1_we,pre_sram1_re,pre_sram2_raddr,pre_sram2_waddr,pre_sram2_wdata,pre_sram2_we,pre_sram2_re,sram0_raddr,sram0_waddr,sram0_wdata,sram0_we,sram0_re,sram1_raddr,sram1_waddr,sram1_wdata,sram1_we,sram1_re,sram2_raddr,sram2_waddr,sram2_wdata,sram2_we,sram2_re,pre_sram0_rdata,pre_sram1_rdata,pre_sram2_rdata,sram0_rdata,sram1_rdata,sram2_rdata);
   #1;clk=1'b0;$fflush(fo);
  end else if(!((n==0||n==-1)&&$feof(fi))) begin
   $fatal(1,"invalid or truncated replay row: %0d/5 fields",n);
  end
 end
 $fclose(fi);$fclose(fo);$finish;
end
endmodule
