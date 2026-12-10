// Synchronous dual-port RAM: one write port and one read port on the same clock.
// At a rising clock edge: if we = 1, word waddr takes wdata; if re = 1, rdata takes word raddr (when re = 0, rdata keeps its
// value). A read of the word being written in the same edge returns the old word. Addresses at or above WORDS read X and
// ignore writes. Contents start at 0 when INIT_ZERO = 1, otherwise unknown; rdata starts unknown.
module sram_dp (clk, we, waddr, wdata, re, raddr, rdata);
  parameter WORDS = 256;
  parameter ABITS = 8;
  parameter WIDTH = 8;
  parameter INIT_ZERO = 0;
  input clk, we, re;
  input [ABITS-1:0] waddr, raddr;
  input [WIDTH-1:0] wdata;
  output reg [WIDTH-1:0] rdata;
  reg [WIDTH-1:0] mem [0:WORDS-1];
  integer i;
  initial if (INIT_ZERO) for (i = 0; i < WORDS; i = i + 1) mem[i] = {WIDTH{1'b0}};
  always @(posedge clk) begin
    if (we == 1'b1) mem[waddr] <= wdata;
    if (re == 1'b1) rdata <= mem[raddr];
  end
endmodule
