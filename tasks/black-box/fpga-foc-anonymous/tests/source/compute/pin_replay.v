`timescale 1fs/1fs
module pin_replay;
reg clk=0,rst=1,input0=1,low=0;
tri inout0;pullup(inout0);assign inout0=low?1'b0:1'bz;
wire [8:0] outputs;
dut model(.clk(clk),.rst(rst),.input0(input0),.inout0(inout0),
 .output0(outputs[0]),.output1(outputs[1]),.output2(outputs[2]),
 .output3(outputs[3]),.output4(outputs[4]),.output5(outputs[5]),
 .output6(outputs[6]),.output7(outputs[7]),.output8(outputs[8]));
integer fd,out,rc,c,r,d,l,od,ol;
reg[4095:0] input_path,output_path;reg[63:0] t,last=0;
reg[63:0] capture_start,capture_end;string wave_path;
initial begin
 if(!$value$plusargs("INPUT=%s",input_path))$fatal(1,"input path");
 if(!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"output path");
 fd=$fopen(input_path,"r");out=$fopen(output_path,"w");
 if(!fd||!out)$fatal(1,"files");
 #1;rst=0;#1;
 while(!$feof(fd))begin
  rc=$fscanf(fd,"%d %d %d %d %d %d %d\n",t,c,r,d,l,od,ol);
  if(rc==7)begin
   if(t>last)#(t-last);input0=d;low=l;#1;clk=c;rst=r;#1;
   $fdisplay(out,"%b",{inout0,outputs});
   input0=od;low=ol;#1;last=t+3;
  end else if(rc!=-1)$fatal(1,"malformed event row");
 end
 $fclose(fd);$fclose(out);$finish;
end
initial begin
 if($value$plusargs("WAVE=%s",wave_path))begin
  if(!$value$plusargs("CAPTURE_START=%d",capture_start))$fatal(1,"capture start");
  if(!$value$plusargs("CAPTURE_END=%d",capture_end))$fatal(1,"capture end");
  #(capture_start*64'd1000000);$dumpfile(wave_path);$dumpvars(0,model);
  #((capture_end-capture_start)*64'd1000000);$dumpoff;
 end
end
endmodule
