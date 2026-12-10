// Synchronous two-port SRAM: one read port and one write port on the same clock, plus an asynchronous active-low
// reset pin that clears only the held read address.
// At a rising edge of clk with rst_n = 1:
// - read port: if re = 1, rdata takes word raddr and raddr is stored as the held read address; if re = 0, rdata takes
//   the word at the held read address. So at every edge with re = 0 the read port re-reads the held address, and
//   rdata follows a write to that word one edge after the write.
// - write port: if we = 1, byte j (bits BYTE*j+BYTE-1 .. BYTE*j) of word waddr takes the same byte of wdata, for every
//   j with wmask[j] = 1; other bytes keep their value.
// - a read and a write of the same word at the same edge: rdata gets the word as it was before the write.
// While rst_n = 0 the held read address is 0 (cleared as soon as rst_n falls); clock edges during reset neither
// write nor change rdata.
// Contents start unknown (X); INIT_ZERO = 1 starts them at 0 instead. rdata starts unknown and keeps its value through
// reset; RDATA_RST = 1 clears it to 0 while rst_n = 0 instead.
// Addresses at or above WORDS read X and ignore writes. An unknown we, wmask bit or write address writes nothing; an
// unknown read address reads X; an unknown re leaves the held address unchanged and gives X wherever the two candidate
// words differ.
module sram_1r1w (clk, rst_n, we, re, waddr, raddr, wdata, wmask, rdata);
  parameter WORDS = 16;
  parameter ABITS = 4;
  parameter WIDTH = 416;
  parameter BYTE = 8;
  parameter MBITS = (WIDTH + BYTE - 1) / BYTE;
  parameter INIT_ZERO = 0;
  parameter RDATA_RST = 0;
  input clk, rst_n, we, re;
  input [ABITS-1:0] waddr, raddr;
  input [WIDTH-1:0] wdata;
  input [MBITS-1:0] wmask;
  output reg [WIDTH-1:0] rdata;
  reg [WIDTH-1:0] mem [0:WORDS-1];
  reg [ABITS-1:0] raddr_q;
  integer i, j;
  initial if (INIT_ZERO) for (i = 0; i < WORDS; i = i + 1) mem[i] = {WIDTH{1'b0}};
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      raddr_q <= {ABITS{1'b0}};
      if (RDATA_RST) rdata <= {WIDTH{1'b0}};
    end else begin
      rdata <= re ? mem[raddr] : mem[raddr_q];
      if (we) for (j = 0; j < MBITS; j = j + 1) if (wmask[j]) mem[waddr][j*BYTE +: BYTE] <= wdata[j*BYTE +: BYTE];
      if (re) raddr_q <= raddr;
    end
  end
endmodule
