`timescale 1ns/1ps
`default_nettype none
                                                                                                  
                                                                                      
                                                                                                      
module tb;
  reg clk = 0;
  reg reset = 0;
  reg run = 0;
  reg [7:0] code;
  reg [15:0] din = 0, sin = 0;
  reg [7:0] io_i = 0;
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
  reg [7:0] rom [0:15];
  integer pass_count = 0;
  integer total_count = 0;
  integer total_op_cycles = 0;
  integer op_count = 0;
  integer cycle_count = 0;
  localparam integer PROGRAM_LIMIT=256+1024*6;
  reg io_seen = 0;
  reg started;
  reg reset_ok = 1;

  Nano_cpu dut (
    .clk(clk), .reset(reset), .run(run), .state(state), .flags(flags),
    .code_add(code_add), .code(code), .data_add(data_add), .din(din),
    .dout(dout), .data_we(data_we), .stk_add(stk_add), .sin(sin),
    .sout(sout), .stk_we(stk_we), .io_add(io_add), .io_i(io_i),
    .io_o(io_o), .io_we(io_we), .int0(int0), .int1(int1),
    .int2(int2), .r_out(r_out)
  );

  always #5 clk = ~clk;
  always @* code = (code_add < 16) ? rom[code_add] : 8'hff;
  always @(posedge clk) if (io_we && io_add == 8'h42 && io_o == 8'h36) io_seen = 1'b1;

  initial begin
    rom[0]=8'h3b; rom[1]=8'h12; rom[2]=8'h34;
    rom[3]=8'h3c; rom[4]=8'h00; rom[5]=8'h02;
    rom[6]=8'h5b; rom[7]=8'h24; rom[8]=8'h74; rom[9]=8'h42;
    rom[10]=8'hff; rom[11]=8'hff; rom[12]=8'hff; rom[13]=8'hff; rom[14]=8'hff; rom[15]=8'hff;
    reset = 1'b1;
    repeat (2) @(posedge clk);
    #1;
    if (state !== 8'h00 || code_add !== 12'h000 || flags !== 8'h00 ||
        r_out !== 32'h00000000 || data_we || stk_we || io_we) reset_ok = 1'b0;
    @(negedge clk); reset = 1'b0;
    @(negedge clk); run = 1'b1;
    @(posedge clk); #1; cycle_count = 1;
    @(negedge clk); run = 1'b0;
    while ((state == 8'h00) && (cycle_count < PROGRAM_LIMIT)) begin
      @(posedge clk); #1; cycle_count = cycle_count + 1;
    end
    started = (^state !== 1'bx) && state != 8'h00;
    while ((state != 8'h00) && (cycle_count < PROGRAM_LIMIT)) begin
      @(posedge clk); #1; cycle_count = cycle_count + 1;
    end
    total_count = 1;
    op_count = 1;
    total_op_cycles = cycle_count;
    if (reset_ok && started && state === 8'h00 && cycle_count <= PROGRAM_LIMIT && io_seen && r_out == 32'h00001236) pass_count = 1;
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
    if (pass_count != total_count) $fatal(1, "functional mismatch");
    $finish;
  end
endmodule
`default_nettype wire
