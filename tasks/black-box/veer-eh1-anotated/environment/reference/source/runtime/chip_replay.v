`timescale 1ns/1ps
// Probe driver: the black box (chip = core + SRAMs) under functional input rows. Row k installs every functional
// input at 1+25k ns; every output and SRAM pin is sampled at 26+25k ns.
module pin_replay;
reg clk0;
reg clk1;
reg rst0;
reg rst1;
reg rst2;
reg input0;
reg [63:0] input1;
reg [3:0] input2;
reg input3;
reg input4;
reg [31:0] input5;
reg input6;
reg input7;
reg input8;
reg input9;
reg [63:0] input10;
reg input11;
reg input12;
reg [63:0] input13;
reg input14;
reg input15;
reg input16;
reg input17;
reg input18;
reg input19;
reg input20;
reg [30:0] input21;
reg [2:0] input22;
reg [7:0] input23;
reg input24;
reg input25;
reg input26;
reg input27;
reg [30:0] input28;
reg [30:0] input29;
reg [63:0] input30;
reg input31;
reg input32;
reg [1:0] input33;
reg input34;
reg [2:0] input35;
reg input36;
reg input37;
wire output0;
wire output1;
wire output2;
wire [4:0] output3;
wire output4;
wire [1:0] output5;
wire [31:0] output6;
wire [63:0] output7;
wire output8;
wire [2:0] output9;
wire output10;
wire [1:0] output11;
wire [3:0] output12;
wire output13;
wire [31:0] output14;
wire [1:0] output15;
wire [2:0] output16;
wire [3:0] output17;
wire [1:0] output18;
wire [2:0] output19;
wire [63:0] output20;
wire output21;
wire [63:0] output22;
wire output23;
wire [63:0] output24;
wire output25;
wire output26;
wire [63:0] output27;
wire [3:0] output28;
wire [2:0] output29;
wire [1:0] output30;
wire [1:0] output31;
wire [2:0] output32;
wire [2:0] output33;
wire [2:0] output34;
wire output35;
wire output36;
wire [1:0] output37;
wire [2:0] output38;
wire output39;
wire output40;
wire [31:0] output41;
wire [2:0] output42;
wire [31:0] output43;
wire output44;
chip model (.clk0(clk0),.clk1(clk1),.rst0(rst0),.rst1(rst1),.rst2(rst2),.input0(input0),.input1(input1),.input2(input2),.input3(input3),.input4(input4),.input5(input5),.input6(input6),.input7(input7),.input8(input8),.input9(input9),.input10(input10),.input11(input11),.input12(input12),.input13(input13),.input14(input14),.input15(input15),.input16(input16),.input17(input17),.input18(input18),.input19(input19),.input20(input20),.input21(input21),.input22(input22),.input23(input23),.input24(input24),.input25(input25),.input26(input26),.input27(input27),.input28(input28),.input29(input29),.input30(input30),.input31(input31),.input32(input32),.input33(input33),.input34(input34),.input35(input35),.input36(input36),.input37(input37),.output0(output0),.output1(output1),.output2(output2),.output3(output3),.output4(output4),.output5(output5),.output6(output6),.output7(output7),.output8(output8),.output9(output9),.output10(output10),.output11(output11),.output12(output12),.output13(output13),.output14(output14),.output15(output15),.output16(output16),.output17(output17),.output18(output18),.output19(output19),.output20(output20),.output21(output21),.output22(output22),.output23(output23),.output24(output24),.output25(output25),.output26(output26),.output27(output27),.output28(output28),.output29(output29),.output30(output30),.output31(output31),.output32(output32),.output33(output33),.output34(output34),.output35(output35),.output36(output36),.output37(output37),.output38(output38),.output39(output39),.output40(output40),.output41(output41),.output42(output42),.output43(output43),.output44(output44));
integer fi,fo,cf,rf,n; reg [63:0] rows,total_rows;
reg [430:0] bits;
reg [4095:0] input_path,output_path,command_path,reply_path;
reg [7:0] cmd;
task replay_file;
input [4095:0] ip,op;
begin
fi=$fopen(ip,"r");fo=$fopen(op,"w");
if(fi==0 || fo==0)$fatal(1,"file open failure");
rows=0;
while(!$feof(fi)) begin
n=$fscanf(fi,"%b\n",bits);
if(n!=1)$fatal(1,"invalid input row");
{clk0,clk1,rst0,rst1,rst2,input0,input1,input2,input3,input4,input5,input6,input7,input8,input9,input10,input11,input12,input13,input14,input15,input16,input17,input18,input19,input20,input21,input22,input23,input24,input25,input26,input27,input28,input29,input30,input31,input32,input33,input34,input35,input36,input37}=bits;
#25;
$fdisplay(fo,"%b",{output0,output1,output2,output3,output4,output5,output6,output7,output8,output9,output10,output11,output12,output13,output14,output15,output16,output17,output18,output19,output20,output21,output22,output23,output24,output25,output26,output27,output28,output29,output30,output31,output32,output33,output34,output35,output36,output37,output38,output39,output40,output41,output42,output43,output44,model.sram0_we,model.sram0_addr,model.sram0_wdata,model.sram1_we,model.sram1_addr,model.sram1_wdata,model.sram2_we,model.sram2_addr,model.sram2_wdata,model.sram3_we,model.sram3_addr,model.sram3_wdata,model.sram4_we,model.sram4_addr,model.sram4_wdata,model.sram5_we,model.sram5_addr,model.sram5_wdata,model.sram6_we,model.sram6_addr,model.sram6_wdata,model.sram7_we,model.sram7_addr,model.sram7_wdata,model.sram8_we,model.sram8_addr,model.sram8_wdata,model.sram9_we,model.sram9_addr,model.sram9_wdata,model.sram10_we,model.sram10_addr,model.sram10_wdata,model.sram11_we,model.sram11_addr,model.sram11_wdata,model.sram12_we,model.sram12_addr,model.sram12_wdata,model.sram13_we,model.sram13_addr,model.sram13_wdata,model.sram14_we,model.sram14_addr,model.sram14_wdata,model.sram15_we,model.sram15_addr,model.sram15_wdata,model.sram16_we,model.sram16_addr,model.sram16_wdata,model.sram17_we,model.sram17_addr,model.sram17_wdata,model.sram18_we,model.sram18_addr,model.sram18_wdata,model.sram19_we,model.sram19_addr,model.sram19_wdata,model.sram20_we,model.sram20_addr,model.sram20_wdata,model.sram21_we,model.sram21_addr,model.sram21_wdata,model.sram22_we,model.sram22_addr,model.sram22_wdata,model.sram23_we,model.sram23_addr,model.sram23_wdata,model.sram24_we,model.sram24_addr,model.sram24_wdata,model.sram25_we,model.sram25_addr,model.sram25_wdata,model.sram26_we,model.sram26_addr,model.sram26_wdata,model.sram27_we,model.sram27_addr,model.sram27_wdata,model.sram28_we,model.sram28_addr,model.sram28_wdata,model.sram29_we,model.sram29_addr,model.sram29_wdata,model.sram30_we,model.sram30_addr,model.sram30_wdata,model.sram31_we,model.sram31_addr,model.sram31_wdata,model.sram32_we,model.sram32_addr,model.sram32_wdata,model.sram33_we,model.sram33_addr,model.sram33_wdata,model.sram34_we,model.sram34_addr,model.sram34_wdata,model.sram35_we,model.sram35_addr,model.sram35_wdata,model.sram0_rdata,model.sram1_rdata,model.sram2_rdata,model.sram3_rdata,model.sram4_rdata,model.sram5_rdata,model.sram6_rdata,model.sram7_rdata,model.sram8_rdata,model.sram9_rdata,model.sram10_rdata,model.sram11_rdata,model.sram12_rdata,model.sram13_rdata,model.sram14_rdata,model.sram15_rdata,model.sram16_rdata,model.sram17_rdata,model.sram18_rdata,model.sram19_rdata,model.sram20_rdata,model.sram21_rdata,model.sram22_rdata,model.sram23_rdata,model.sram24_rdata,model.sram25_rdata,model.sram26_rdata,model.sram27_rdata,model.sram28_rdata,model.sram29_rdata,model.sram30_rdata,model.sram31_rdata,model.sram32_rdata,model.sram33_rdata,model.sram34_rdata,model.sram35_rdata});
$fflush(fo);rows=rows+1;total_rows=total_rows+1;
end
$fclose(fi);$fclose(fo);
end endtask
initial begin
clk0=0;
clk1=0;
rst0=0;
rst1=0;
rst2=0;
input0=0;
input1=0;
input2=0;
input3=0;
input4=0;
input5=0;
input6=0;
input7=0;
input8=0;
input9=0;
input10=0;
input11=0;
input12=0;
input13=0;
input14=0;
input15=0;
input16=0;
input17=0;
input18=0;
input19=0;
input20=0;
input21=0;
input22=0;
input23=0;
input24=0;
input25=0;
input26=0;
input27=0;
input28=0;
input29=0;
input30=0;
input31=0;
input32=0;
input33=0;
input34=0;
input35=0;
input36=0;
input37=0;
total_rows=0;#1;
if($value$plusargs("INPUT=%s",input_path))begin
if(!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"missing output");
replay_file(input_path,output_path);$finish;
end else begin
if(!$value$plusargs("COMMAND=%s",command_path) || !$value$plusargs("REPLY=%s",reply_path))$fatal(1,"missing command channel");
cf=$fopen(command_path,"r");rf=$fopen(reply_path,"w");
if(cf==0 || rf==0)$fatal(1,"command channel open failed");
$fdisplay(rf,"READY %0d",$time);$fflush(rf);
while(1)begin
n=$fscanf(cf," %s",cmd);if(n!=1)$fatal(1,"command channel closed");
case(cmd)
"F":begin n=$fscanf(cf," %s %s",input_path,output_path);if(n!=2)$fatal(1,"bad file command");
replay_file(input_path,output_path);$fdisplay(rf,"DONE %0d %0d %0d",rows,total_rows,$time);$fflush(rf);end
"C":begin $fdisplay(rf,"VALUE %0d %b",$time,{output0,output1,output2,output3,output4,output5,output6,output7,output8,output9,output10,output11,output12,output13,output14,output15,output16,output17,output18,output19,output20,output21,output22,output23,output24,output25,output26,output27,output28,output29,output30,output31,output32,output33,output34,output35,output36,output37,output38,output39,output40,output41,output42,output43,output44,model.sram0_we,model.sram0_addr,model.sram0_wdata,model.sram1_we,model.sram1_addr,model.sram1_wdata,model.sram2_we,model.sram2_addr,model.sram2_wdata,model.sram3_we,model.sram3_addr,model.sram3_wdata,model.sram4_we,model.sram4_addr,model.sram4_wdata,model.sram5_we,model.sram5_addr,model.sram5_wdata,model.sram6_we,model.sram6_addr,model.sram6_wdata,model.sram7_we,model.sram7_addr,model.sram7_wdata,model.sram8_we,model.sram8_addr,model.sram8_wdata,model.sram9_we,model.sram9_addr,model.sram9_wdata,model.sram10_we,model.sram10_addr,model.sram10_wdata,model.sram11_we,model.sram11_addr,model.sram11_wdata,model.sram12_we,model.sram12_addr,model.sram12_wdata,model.sram13_we,model.sram13_addr,model.sram13_wdata,model.sram14_we,model.sram14_addr,model.sram14_wdata,model.sram15_we,model.sram15_addr,model.sram15_wdata,model.sram16_we,model.sram16_addr,model.sram16_wdata,model.sram17_we,model.sram17_addr,model.sram17_wdata,model.sram18_we,model.sram18_addr,model.sram18_wdata,model.sram19_we,model.sram19_addr,model.sram19_wdata,model.sram20_we,model.sram20_addr,model.sram20_wdata,model.sram21_we,model.sram21_addr,model.sram21_wdata,model.sram22_we,model.sram22_addr,model.sram22_wdata,model.sram23_we,model.sram23_addr,model.sram23_wdata,model.sram24_we,model.sram24_addr,model.sram24_wdata,model.sram25_we,model.sram25_addr,model.sram25_wdata,model.sram26_we,model.sram26_addr,model.sram26_wdata,model.sram27_we,model.sram27_addr,model.sram27_wdata,model.sram28_we,model.sram28_addr,model.sram28_wdata,model.sram29_we,model.sram29_addr,model.sram29_wdata,model.sram30_we,model.sram30_addr,model.sram30_wdata,model.sram31_we,model.sram31_addr,model.sram31_wdata,model.sram32_we,model.sram32_addr,model.sram32_wdata,model.sram33_we,model.sram33_addr,model.sram33_wdata,model.sram34_we,model.sram34_addr,model.sram34_wdata,model.sram35_we,model.sram35_addr,model.sram35_wdata,model.sram0_rdata,model.sram1_rdata,model.sram2_rdata,model.sram3_rdata,model.sram4_rdata,model.sram5_rdata,model.sram6_rdata,model.sram7_rdata,model.sram8_rdata,model.sram9_rdata,model.sram10_rdata,model.sram11_rdata,model.sram12_rdata,model.sram13_rdata,model.sram14_rdata,model.sram15_rdata,model.sram16_rdata,model.sram17_rdata,model.sram18_rdata,model.sram19_rdata,model.sram20_rdata,model.sram21_rdata,model.sram22_rdata,model.sram23_rdata,model.sram24_rdata,model.sram25_rdata,model.sram26_rdata,model.sram27_rdata,model.sram28_rdata,model.sram29_rdata,model.sram30_rdata,model.sram31_rdata,model.sram32_rdata,model.sram33_rdata,model.sram34_rdata,model.sram35_rdata});$fflush(rf);end
"Q":begin $fdisplay(rf,"BYE");$fflush(rf);$fclose(cf);$fclose(rf);$finish;end
default:$fatal(1,"invalid command");
endcase end end end
endmodule
