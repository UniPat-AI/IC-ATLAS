// Synchronous single-port RAM: one address shared by reads and writes, one clock, no read enable.
// At every rising edge of clk:
//   - we = 1: word addr takes wdata (the whole word; there is no write mask), and rdata becomes unknown (all X),
//     or all 0 when WRITE_ZERO = 1;
//   - otherwise (we = 0, or we unknown): no word is written and rdata takes word addr. Every edge without a write is a read.
// rdata changes only at rising edges of clk and holds its value between them.
// WORDS = 2^ABITS, so every address names a word. A write to an unknown address changes no word; a read of an unknown
// address returns unknown.
// Initial contents are set per instance by INIT_ZERO: with INIT_ZERO = 1 every word is 0 when the run starts (the memory
// has been cleared beforehand); with INIT_ZERO = 0 every word is unknown (all X) until it is written. rdata starts unknown
// in both cases.
// There is no reset pin: a reset of the rest of the chip neither clears the contents nor rdata, and the RAM keeps reading
// (or writing) at every rising edge of clk.
module sram_sp (clk, we, addr, wdata, rdata);
  parameter WORDS = 512;
  parameter ABITS = 9;
  parameter WIDTH = 34;
  parameter INIT_ZERO = 0;
  parameter WRITE_ZERO = 0;
  input clk, we;
  input [ABITS-1:0] addr;
  input [WIDTH-1:0] wdata;
  output reg [WIDTH-1:0] rdata;
  reg [WIDTH-1:0] mem [0:WORDS-1];
  integer i;
  initial if (INIT_ZERO) for (i = 0; i < WORDS; i = i + 1) mem[i] = {WIDTH{1'b0}};
  always @(posedge clk) begin
    if (we) begin
      mem[addr] <= wdata;
      rdata <= WRITE_ZERO ? {WIDTH{1'b0}} : {WIDTH{1'bx}};
    end else
      rdata <= mem[addr];
  end
endmodule
