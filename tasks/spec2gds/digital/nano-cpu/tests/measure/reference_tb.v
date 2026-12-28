`timescale 1ns/1ps
`default_nettype none
                                                                                        
                                                                                      
                                                                                                      
module tb;
  reg clk = 0;
  reg reset = 0;
  reg run = 0;
  reg [7:0] code;
  reg [15:0] din;
  reg [15:0] sin;
  reg [7:0] io_i = 8'h5a;
  reg int0 = 0, int1 = 0, int2 = 0;
  wire [7:0] state, flags;
  wire [11:0] code_add;
  wire [10:0] data_add;
  wire [15:0] dout;
  wire data_we;
  wire [7:0] stk_add;
  wire [15:0] sout;
  wire stk_we;
  wire [7:0] io_add, io_o;
  wire io_we;
  wire [31:0] r_out;

  reg [7:0] rom [0:4095];
  reg [15:0] ram [0:2047];
  reg [15:0] stack [0:255];
  integer pass_count = 0;
  integer total_count = 0;
  integer total_op_cycles = 0;
  integer op_count = 0;
  integer cycle_count;
  integer index;
  reg io_seen;
  reg reset_ok;
  reg [7:0] observed_io_address;
  reg [7:0] observed_io_data;
  integer instruction_budget=6;
  integer program_limit;
  reg measure_operation=1;
  reg [31:0] contract_result;
  reg [7:0] contract_flags;
  reg [8*32:1] contract_id, contract_group;
  reg [7:0] io_values [0:255];
  integer io_writes [0:255];
  integer stack_writes=0;

  Nano_cpu dut (
    .clk(clk), .reset(reset), .run(run), .state(state), .flags(flags),
    .code_add(code_add), .code(code), .data_add(data_add), .din(din),
    .dout(dout), .data_we(data_we), .stk_add(stk_add), .sin(sin),
    .sout(sout), .stk_we(stk_we), .io_add(io_add), .io_i(io_i),
    .io_o(io_o), .io_we(io_we), .int0(int0), .int1(int1),
    .int2(int2), .r_out(r_out)
  );

  always #5 clk = ~clk;
  always @* begin
    code = rom[code_add];
    din = ram[data_add];
    sin = stack[stk_add];
  end

  always @(posedge clk) begin
    if (data_we) ram[data_add] <= dout;
    if (stk_we) begin stack[stk_add] <= sout; stack_writes=stack_writes+1; end
    if (io_we) begin
      io_seen = 1'b1;
      observed_io_address = io_add;
      observed_io_data = io_o;
      io_values[io_add]=io_o;
      io_writes[io_add]=io_writes[io_add]+1;
    end
  end

  task clear_memories;
    begin
      for (index = 0; index < 4096; index = index + 1) rom[index] = 8'hff;
      for (index = 0; index < 2048; index = index + 1) ram[index] = 16'h0000;
      for (index = 0; index < 256; index = index + 1) stack[index] = 16'h0000;
      for (index = 0; index < 256; index = index + 1) begin
        io_values[index]=0; io_writes[index]=0;
      end
      stack_writes=0;
    end
  endtask

  task run_program;
    input [7:0] expected_address;
    input [7:0] expected_data;
    reg [8*32:1] group_id;
    reg [8*32:1] check_id;
    reg architecture_ok;
    reg started;
    begin
      program_limit=256+1024*instruction_budget;
      io_seen = 1'b0;
      reset_ok = 1'b1;
      observed_io_address = 0;
      observed_io_data = 0;
      reset = 1'b1;
      repeat (2) @(posedge clk);
      #1;
      if (state !== 8'h00 || code_add !== 12'h000 || flags !== 8'h00 ||
          r_out !== 32'h00000000 || data_we || stk_we || io_we)
        begin reset_ok = 1'b0; $display("reset observation mismatch"); end
      @(negedge clk); reset = 1'b0;
      @(negedge clk); run = 1'b1;
      @(posedge clk); #1; cycle_count = 1;
      @(negedge clk); run = 1'b0;
      while ((state == 8'h00) && (cycle_count < program_limit)) begin
        @(posedge clk); #1; cycle_count = cycle_count + 1;
      end
      started = (^state !== 1'bx) && state != 8'h00;
      while ((state != 8'h00) && (cycle_count < program_limit)) begin
        @(posedge clk); #1; cycle_count = cycle_count + 1;
      end
      total_count = total_count + 1;
      if (measure_operation) begin
        op_count = op_count + 1;
        total_op_cycles = total_op_cycles + cycle_count;
      end
      architecture_ok=measure_operation || ((r_out === contract_result) && (flags === contract_flags));
      case (op_count)
        1: group_id = "F01_add_program";
        2: group_id = "F02_xor_program";
        3: group_id = "F03_memory_roundtrip";
        4: group_id = "F04_stack_roundtrip";
        default: group_id = "UNKNOWN";
      endcase
      check_id="reset_completion_io";
      if (!measure_operation) begin group_id=contract_group; check_id=contract_id; end
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":%0s}", group_id,check_id,
               ((reset_ok && architecture_ok && started && state === 8'h00 && cycle_count <= program_limit && io_seen && observed_io_address == expected_address &&
                 observed_io_data == expected_data) === 1'b1) ? "true" : "false");
      if (reset_ok && architecture_ok && started && state === 8'h00 && cycle_count <= program_limit && io_seen && observed_io_address == expected_address &&
          observed_io_data == expected_data) pass_count = pass_count + 1;
      else $display("program mismatch id=%0s addr=%02x data=%02x cycles=%0d R=%08h flags=%02h",check_id,observed_io_address,observed_io_data,cycle_count,r_out,flags);
    end
  endtask

  task contract_check;
    input [8*32:1] group_id, check_id;
    input passed;
    begin
      total_count=total_count+1;
      if (passed === 1'b1) pass_count=pass_count+1;
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":%0s}",group_id,check_id,(passed === 1'b1) ? "true" : "false");
    end
  endtask

  task run_contract;
    input [7:0] expected_address, expected_data;
    input [31:0] expected_result;
    input [7:0] expected_flags;
    input [8*32:1] check_id;
    input integer instructions;
    begin
      measure_operation=0; instruction_budget=instructions;
      contract_result=expected_result; contract_flags=expected_flags;
      contract_group="F05_isa_contract"; contract_id=check_id;
      run_program(expected_address,expected_data);
      measure_operation=1; instruction_budget=6;
    end
  endtask

  task arithmetic_program;
    input [15:0] operand_a, operand_b;
    input [7:0] opcode;
    input [31:0] expected_result;
    input [7:0] expected_flags;
    input [8*32:1] check_id;
    begin
      clear_memories;
      rom[0]=8'h3b; rom[1]=operand_a[15:8]; rom[2]=operand_a[7:0];
      rom[3]=8'h3c; rom[4]=operand_b[15:8]; rom[5]=operand_b[7:0];
      rom[6]=opcode; rom[7]=8'h24; rom[8]=8'h74; rom[9]=8'h50; rom[10]=8'hff;
      run_contract(8'h50,expected_result[7:0],expected_result,expected_flags,check_id,6);
    end
  endtask

  task branch_programs;
    integer opcode, flag_bit;
    reg expected_taken;
    begin
      for (opcode=2; opcode<=17; opcode=opcode+1) begin
        clear_memories;
        rom[0]=8'h3b; rom[1]=8'hff; rom[2]=8'hff;
        rom[3]=8'h3c; rom[4]=0; rom[5]=1; rom[6]=8'h5b;
        rom[7]=opcode; rom[8]=0; rom[9]=16;
        rom[10]=8'h76; rom[11]=8'ha0; rom[12]=8'h51;
        rom[13]=8'h01; rom[14]=0; rom[15]=19;
        rom[16]=8'h76; rom[17]=8'hb0; rom[18]=8'h51; rom[19]=8'hff;
        flag_bit=(opcode<10) ? opcode-2 : opcode-10;
        expected_taken=(8'h05 >> flag_bit) & 1;
        if (opcode>=10) expected_taken=!expected_taken;
        measure_operation=0; instruction_budget=8;
        contract_result=32'h00010000; contract_flags=8'h05;
        contract_group="F06_branches";
        $sformat(contract_id,"branch_%0d",opcode);
        run_program(8'h51,expected_taken ? 8'hb0 : 8'ha0);
      end
      measure_operation=1; instruction_budget=6;
    end
  endtask

  task extended_isa;
    begin
      arithmetic_program(16'h7fff,1,8'h5c,32'h00008000,8'h0a,"signed_add_flags");
      arithmetic_program(16'hffff,1,8'h5b,32'h00010000,8'h05,"unsigned_add_flags");
      arithmetic_program(3,7,8'h5e,21,0,"unsigned_multiply");
      arithmetic_program(16'hfffe,3,8'h5f,32'hfffffffa,8'h66,"signed_multiply");
      arithmetic_program(16'hf0f0,16'h0ff0,8'h67,32'hf0,0,"and_flags");
      arithmetic_program(16'hf0f0,16'h0ff0,8'h68,32'hfff0,0,"or_flags");
      arithmetic_program(16'hffff,0,8'h65,0,8'h11,"not_zero_flags");

      clear_memories;
      rom[0]=8'h3b; rom[1]=8'h80; rom[2]=0; rom[3]=8'h2c;
      rom[4]=8'h3b; rom[5]=0; rom[6]=2; rom[7]=8'h2a;
      rom[8]=8'h3b; rom[9]=0; rom[10]=1; rom[11]=8'h63;
      rom[12]=8'h24; rom[13]=8'h74; rom[14]=8'h52; rom[15]=8'hff;
      run_contract(8'h52,1,32'hc0000001,8'h60,"arithmetic_shift",9);
      rom[10]=63; rom[11]=8'h62;
      run_contract(8'h52,0,0,8'h11,"shift_count_63",9);

      clear_memories;
      rom[0]=8'h3b; rom[1]=0; rom[2]=3;
      rom[3]=8'h3c; rom[4]=0; rom[5]=7; rom[6]=8'h5e;
      rom[7]=8'h29; rom[8]=8'h60; rom[9]=8'h2e;
      rom[10]=8'h74; rom[11]=8'h53; rom[12]=8'hff;
      run_contract(8'h53,42,21,0,"multiply_accumulate",8);

      clear_memories;
      rom[0]=8'h3b; rom[1]=0; rom[2]=8'h34;
      rom[3]=8'h12; rom[4]=0; rom[5]=16;
      rom[6]=8'h74; rom[7]=8'h54; rom[8]=8'hff;
      rom[16]=8'h12; rom[17]=0; rom[18]=32; rom[19]=8'h13;
      rom[32]=8'h3b; rom[33]=0; rom[34]=8'h56; rom[35]=8'h13;
      run_contract(8'h54,8'h56,0,0,"nested_call_ret",8);
      contract_check("F05_isa_contract","call_return_words",stack[0]===16'd6 && stack[1]===16'd19 && stack_writes==2);

      clear_memories; ram[32]=16'h07ff;
      rom[0]=8'h3b; rom[1]=8'hbe; rom[2]=8'hef;
      rom[3]=8'h4d; rom[4]=0; rom[5]=32;
      rom[6]=8'h3b; rom[7]=0; rom[8]=0;
      rom[9]=8'h53; rom[10]=0; rom[11]=32;
      rom[12]=8'h74; rom[13]=8'h55; rom[14]=8'hff;
      run_contract(8'h55,8'hef,0,0,"indirect_post_pre_wrap",6);
      contract_check("F05_isa_contract","indirect_memory",ram[32]===16'h07ff && ram[2047]===16'hbeef);

      clear_memories;
      rom[0]=8'h3a; rom[1]=8'hff;
      rom[2]=8'h3b; rom[3]=8'h12; rom[4]=8'hab; rom[5]=8'h55;
      rom[6]=8'h6a; rom[7]=8'h6d; rom[8]=8'h3b; rom[9]=0; rom[10]=0;
      rom[11]=8'h59; rom[12]=8'h74; rom[13]=8'h56; rom[14]=8'hff;
      run_contract(8'h56,8'hab,0,0,"user_stack_wrap",9);
      contract_check("F05_isa_contract","user_stack_memory",stack[255]===16'h12ab && stack_writes==1);

      clear_memories;
      rom[0]=8'h3d; rom[1]=0; rom[2]=5; rom[3]=8'h3f; rom[4]=0; rom[5]=6;
      rom[6]=8'h6b; rom[7]=8'h70; rom[8]=8'h24; rom[9]=8'h74; rom[10]=8'h57;
      rom[11]=8'hff;
      run_contract(8'h57,0,0,8'h11,"counter_compare",7);

      clear_memories;
      rom[0]=8'h75; rom[1]=8'h60; rom[2]=8'h74; rom[3]=8'h58; rom[4]=8'hff;
      run_contract(8'h58,8'h5a,0,0,"peripheral_read",3);
      branch_programs;
    end
  endtask

  task interrupt_program;
    input running;
    input [2:0] requests;
    input [11:0] vector_address;
    input [7:0] acknowledge;
    input [8*32:1] check_id;
    integer tick, rom_index;
    reg vector_seen, left_stop, finished, request_sent;
    reg result_ok;
    begin
      clear_memories;
      rom[0]=8'h3b; rom[1]=8'h7f; rom[2]=8'hff;
      rom[3]=8'h3c; rom[4]=0; rom[5]=1; rom[6]=8'h5c;
      for (rom_index=7; rom_index<32; rom_index=rom_index+1) rom[rom_index]=0;
      rom[32]=8'h24; rom[33]=8'h74; rom[34]=8'h60; rom[35]=8'hff;
      rom[vector_address]=8'h01; rom[vector_address+1]=1; rom[vector_address+2]=0;
      rom[256]=8'h3b; rom[257]=0; rom[258]=1;
      rom[259]=8'h3c; rom[260]=0; rom[261]=1; rom[262]=8'h69;
      rom[263]=8'h76; rom[264]=8'ha0; rom[265]=8'h70; rom[266]=8'h14;
      @(negedge clk); reset=1; run=0; {int2,int1,int0}=0;
      repeat(2) @(posedge clk);
      @(negedge clk); reset=0;
      @(negedge clk);
      if (running) run=1; else {int2,int1,int0}=requests;
      tick=0; vector_seen=0; left_stop=0; finished=0; request_sent=!running;
      while (!finished && tick < 256+1024*(40+1)) begin
        @(posedge clk); #1; tick=tick+1;
        if (state !== 8'h00) left_stop=1;
        if (left_stop && state === 8'h00) finished=1;
        @(negedge clk); run=0;
        if (running && !request_sent && state===8'h02 && code_add===12'd7) begin
          {int2,int1,int0}=requests; request_sent=1;
        end
        if (!vector_seen && code_add===vector_address) begin
          vector_seen=1; {int2,int1,int0}=0;
        end
        if (vector_seen && code_add===12'd256) {int2,int1,int0}=3'b100;
        if (vector_seen && code_add===12'd266) {int2,int1,int0}=0;
      end
      {int2,int1,int0}=0;
      result_ok=finished && vector_seen && io_writes[1]==1 &&
                io_values[1]==(8'h5a | acknowledge) && io_writes[112]==1 && io_values[112]==8'ha0;
      if (running)
        result_ok=result_ok && r_out===32'h00008000 && flags===8'h0a &&
          io_writes[96]==1 && io_values[96]==0 && stack_writes==4 &&
          stack[0]===16'd7 && stack[1]===16'h8000 && stack[2]===0 && stack[3]===16'h000a;
      else result_ok=result_ok && r_out===0 && flags===8'h11 && stack_writes==0;
      if (!result_ok) $display("INTERRUPT_FAIL id=%0s vector=%b finished=%b R=%08h flags=%02h writes=%0d ack=%02h",check_id,vector_seen,finished,r_out,flags,stack_writes,io_values[1]);
      contract_check("F07_interrupts",check_id,result_ok);
    end
  endtask

  initial begin
                                                                                        
    clear_memories;
    rom[0]=8'h3b; rom[1]=8'h12; rom[2]=8'h34;
    rom[3]=8'h3c; rom[4]=8'h00; rom[5]=8'h02;
    rom[6]=8'h5b; rom[7]=8'h24; rom[8]=8'h74; rom[9]=8'h42; rom[10]=8'hff;
    run_program(8'h42, 8'h36);

                                                                               
    clear_memories;
    rom[0]=8'h3b; rom[1]=8'hf0; rom[2]=8'hf0;
    rom[3]=8'h3c; rom[4]=8'h0f; rom[5]=8'hf0;
    rom[6]=8'h69; rom[7]=8'h24; rom[8]=8'h74; rom[9]=8'h11; rom[10]=8'hff;
    run_program(8'h11, 8'h00);

                                                                       
    clear_memories;
    rom[0]=8'h3b; rom[1]=8'hbe; rom[2]=8'hef;
    rom[3]=8'h41; rom[4]=8'h01; rom[5]=8'h23;
    rom[6]=8'h3b; rom[7]=8'h00; rom[8]=8'h00;
    rom[9]=8'h45; rom[10]=8'h01; rom[11]=8'h23;
    rom[12]=8'h74; rom[13]=8'h33; rom[14]=8'hff;
    run_program(8'h33, 8'hef);

                                                                    
    clear_memories;
    rom[0]=8'h3b; rom[1]=8'hca; rom[2]=8'hfe;
    rom[3]=8'h15; rom[4]=8'h3b; rom[5]=8'h00; rom[6]=8'h00;
    rom[7]=8'h1b; rom[8]=8'h74; rom[9]=8'h44; rom[10]=8'hff;
    run_program(8'h44, 8'hfe);

    extended_isa;
    interrupt_program(0,3'b111,12'hffd,1,"stopped_priority_int0");
    interrupt_program(0,3'b110,12'hffa,2,"stopped_priority_int1");
    interrupt_program(0,3'b100,12'hff7,4,"stopped_int2");
    interrupt_program(1,3'b111,12'hffd,1,"running_reti_restore");
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", total_count, pass_count);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
    if (pass_count != total_count) $fatal(1, "functional mismatch");
    $finish;
  end
endmodule
`default_nettype wire
