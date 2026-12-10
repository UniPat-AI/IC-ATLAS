// Synchronous dual-port SRAM: one write port and one read port, both on the rising edge of the same clock clk.
// At every rising edge of clk:
//   - write: if we = 1, word waddr takes wdata (the whole word; there is no write mask). If we is 0 or unknown, no word
//     is written. A write to an unknown address, or to an address at or above WORDS, changes no word.
//   - read: if re = 1, rdata takes word raddr. If re is 0 or unknown, rdata keeps its value. A read of an unknown
//     address, or of an address at or above WORDS, returns all X.
//   - a read of the word that is written at the same edge returns the old word (the value before the write).
// rdata changes only at rising edges of clk and holds its value between them; a write never changes rdata by itself.
// Contents start unknown (all X), or all 0 when INIT_ZERO = 1. rdata starts unknown (all X). There is no reset pin:
// neither the contents nor rdata are cleared while the rest of the chip is reset.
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
