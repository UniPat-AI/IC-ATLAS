`timescale 1fs/1fs
module pin_replay;
reg clk,rst,input0,low;
tri inout0;pullup(inout0);assign inout0=low?1'b0:1'bz;
wire output0,output1,output2,output3,output4,output5,output6,output7,output8;
dut d(.clk(clk),.rst(rst),.input0(input0),.inout0(inout0),.output0(output0),.output1(output1),.output2(output2),.output3(output3),.output4(output4),.output5(output5),.output6(output6),.output7(output7),.output8(output8));
wire en=~d.n_15121;wire out=en?d.n_6257:1'b0;wire contention=en & d.n_6257 & low;
reg[8191:0] input_path,reply_path,trace_path,full_path;integer fi,fo,tr,fu,n,rc,cc,rr,di,lo,od,ol,trace_bytes,trace_records,mode;reg[63:0] now_fs,delta,t,last;reg[1023:0] line;string trace_line;reg[7:0] op;integer va,vb,vc,ve;reg[10:0] previous,current;integer evaluations;reg[63:0] cycles;integer capture_start,capture_end;string wave_path;
initial begin
 if($value$plusargs("REPLY=%s",reply_path))begin
  now_fs=0;fo=$fopen(reply_path,"w");if(!fo)$fatal(1,"reply pipe");
  while(!$feof(32'h80000000))begin rc=$fgets(line,32'h80000000);if(rc)begin n=$sscanf(line,"%c",op);if(op=="Q")begin $fclose(fo);$finish;end
  if(op=="D")begin n=$sscanf(line,"D %d %d %d %d",va,vb,vc,ve);if(n!=4)$fatal(1,"drive fields");clk=va[0];rst=vb[0];input0=vc[0];low=ve[0];end
  else if(op=="A")begin n=$sscanf(line,"A %d",delta);if(n!=1)$fatal(1,"advance field");now_fs=now_fs+delta;end else if(op!="R")$fatal(1,"operation");
  #1;$fdisplay(fo,"O %0d %b %b %b %b %b %b %b %b %b %b %b %b %b",now_fs,output0,output1,output2,output3,output4,output5,output6,output7,output8,inout0,en,out,contention);$fflush(fo);end end $fclose(fo);$finish;
 end else begin
  if(!$value$plusargs("INPUT=%s",input_path))$fatal(1,"input");if(!$value$plusargs("TRACE=%s",trace_path))$fatal(1,"trace");if(!$value$plusargs("CYCLES=%d",cycles))$fatal(1,"cycles");fi=$fopen(input_path,"r");tr=$fopen(trace_path,"w");if(!fi||!tr)$fatal(1,"files");fu=0;if($value$plusargs("OUTPUT=%s",full_path))begin fu=$fopen(full_path,"w");if(!fu)$fatal(1,"full output");end
  clk=0;rst=1;input0=1;low=0;#1;rst=0;#1;last=0;trace_bytes=0;trace_records=0;evaluations=0;
  while(!$feof(fi))begin rc=$fscanf(fi,"%d %d %d %d %d %d %d\n",t,cc,rr,di,lo,od,ol);if(rc==7)begin
   if(t>last)#(t-last);input0=di;low=lo;#1;clk=cc;rst=rr;#1;
   current={output0,output1,output2,output3,output4,output5,output6,output7,output8,en,out};
   if(evaluations==0 || current!==previous)begin
    $sformat(trace_line,"%0d %b",t,current);$fdisplay(tr,"%0s",trace_line);trace_bytes=trace_bytes+trace_line.len()+1;trace_records=trace_records+1;previous=current;
   end
   if(fu)$fdisplay(fu,"%b",{inout0,output8,output7,output6,output5,output4,output3,output2,output1,output0});
   evaluations=evaluations+1;input0=od;low=ol;#1;last=t+3;
  end end $fclose(fi);$fclose(tr);if(fu)$fclose(fu);
  $display("{\"cycles\":%0d,\"time_fs\":%0d,\"evals\":%0d,\"trace_io_format\":\"chip-transition-trace-completion-v1\",\"trace_enabled\":true,\"trace_complete\":true,\"trace_records\":%0d,\"trace_bytes\":%0d}",cycles,t,evaluations-1,trace_records,trace_bytes);$finish;
 end end
initial begin if($value$plusargs("WAVE=%s",wave_path))begin if(!$value$plusargs("CAPTURE_START=%d",capture_start))$fatal(1,"start");if(!$value$plusargs("CAPTURE_END=%d",capture_end))$fatal(1,"end");#(capture_start*1000000);$dumpfile(wave_path);$dumpvars(0,d);#((capture_end-capture_start)*1000000);$dumpoff;end end
endmodule
