// Synchronous RAM with one write port and one read port on the same clock, no reset pin.
// Every rising clock edge performs a read: rdata takes the word at raddr as it was before the edge. There is no read
// enable, so rdata changes only at rising edges and keeps its value between them. At the same edge, if we = 1, the
// word at waddr takes wdata. A read of the word that is written at the same edge returns the old word (read-first).
// A we that is not 1 (0, x or z) writes nothing. An address with x or z bits, or an address at or above WORDS, reads
// all-x (raddr) or writes nothing (waddr). No write mask: a write replaces the whole word. Contents start unknown
// (all x) when INIT_ZERO = 0, or 0 when INIT_ZERO = 1; rdata starts unknown until the first rising edge.
module sram_1w1r (clk, we, waddr, raddr, wdata, rdata);
  parameter WORDS = 512;
  parameter ABITS = 9;
  parameter WIDTH = 32;
  parameter INIT_ZERO = 0;
  input clk, we;
  input [ABITS-1:0] waddr, raddr;
  input [WIDTH-1:0] wdata;
  output reg [WIDTH-1:0] rdata;
  reg [WIDTH-1:0] mem [0:WORDS-1];
  integer i;
  initial if (INIT_ZERO) for (i = 0; i < WORDS; i = i + 1) mem[i] = {WIDTH{1'b0}};
  always @(posedge clk) begin
    if (we) mem[waddr] <= wdata;
    rdata <= mem[raddr];
  end
endmodule
