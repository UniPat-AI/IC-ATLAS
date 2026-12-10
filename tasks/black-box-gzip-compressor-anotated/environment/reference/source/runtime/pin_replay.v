`timescale 1ns/1ps
module pin_replay;
reg clk;
reg rst;
reg input1;
reg [7:0] input0;
reg input3;
reg input2;
wire output1;
wire output4;
wire [31:0] output2;
wire output3;
wire [3:0] output0;
chip model (.clk(clk), .rst(rst), .input1(input1), .input0(input0), .input3(input3), .input2(input2), .output1(output1), .output4(output4), .output2(output2), .output3(output3), .output0(output0));
integer fi,fo,n,rows;
reg [12:0] bits;
reg [4095:0] input_path, output_path;
initial begin
clk=0;
rst=0;
input1=0;
input0=0;
input3=0;
input2=0;
if(!$value$plusargs("INPUT=%s",input_path)) $fatal(1,"missing input");
if(!$value$plusargs("OUTPUT=%s",output_path)) $fatal(1,"missing output");
fi=$fopen(input_path,"r"); fo=$fopen(output_path,"w");
if(fi==0 || fo==0) $fatal(1,"file open failure");
rows=0; #1;
while(!$feof(fi)) begin
n=$fscanf(fi,"%b\n",bits);
if(n!=1) $fatal(1,"invalid input row");
{clk,rst,input1,input0,input3,input2}=bits;
 #25;
$fdisplay(fo,"%b",{output1,output4,output2,output3,output0,model.sram0_we,model.sram0_re,model.sram0_addr,model.sram0_wdata,model.sram0_rdata,model.sram1_we,model.sram1_waddr,model.sram1_raddr,model.sram1_wdata,model.sram1_rdata,model.sram2_we,model.sram2_waddr,model.sram2_raddr,model.sram2_wdata,model.sram2_rdata,model.sram3_we,model.sram3_waddr,model.sram3_raddr,model.sram3_wdata,model.sram3_rdata,model.sram4_we,model.sram4_waddr,model.sram4_raddr,model.sram4_wdata,model.sram4_rdata,model.sram5_we,model.sram5_waddr,model.sram5_raddr,model.sram5_wdata,model.sram5_rdata,model.sram6_we,model.sram6_waddr,model.sram6_raddr,model.sram6_wdata,model.sram6_rdata,model.sram7_we,model.sram7_waddr,model.sram7_raddr,model.sram7_wdata,model.sram7_rdata,model.sram8_we,model.sram8_addr,model.sram8_wdata,model.sram8_rdata,model.sram9_we,model.sram9_waddr,model.sram9_raddr,model.sram9_wdata,model.sram9_rdata});
rows=rows+1;
end
$fclose(fi); $fclose(fo); $finish;
end
endmodule
