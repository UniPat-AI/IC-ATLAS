// Synchronous single-port RAM: one address shared by the read and the write, one clock, no reset pin.
// Every rising clock edge performs a read: rdata takes the word at addr as it was before the edge. There is no read
// enable, so rdata changes only at rising edges and keeps its value between them. At the same edge, if we = 1, the
// word at addr takes wdata; rdata then shows the old word (read-first). A we that is not 1 (0, x or z) writes nothing.
// An addr with x or z bits, or an addr at or above WORDS, reads all-x and writes nothing. No write mask: a write
// replaces the whole word. Contents start unknown (all x) when INIT_ZERO = 0, or 0 when INIT_ZERO = 1; rdata starts
// unknown until the first rising edge.
module sram_1rw (clk, we, addr, wdata, rdata);
  parameter WORDS = 256;
  parameter ABITS = 8;
  parameter WIDTH = 8;
  parameter INIT_ZERO = 0;
  input clk, we;
  input [ABITS-1:0] addr;
  input [WIDTH-1:0] wdata;
  output reg [WIDTH-1:0] rdata;
  reg [WIDTH-1:0] mem [0:WORDS-1];
  integer i;
  initial if (INIT_ZERO) for (i = 0; i < WORDS; i = i + 1) mem[i] = {WIDTH{1'b0}};
  always @(posedge clk) begin
    if (we) mem[addr] <= wdata;
    rdata <= mem[addr];
  end
endmodule
