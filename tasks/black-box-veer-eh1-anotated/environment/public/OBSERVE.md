# Observe the circuit

## What the probe simulates and what you submit

The probe simulates the whole circuit: a core plus 36 SRAMs, SRAM 0 to SRAM 35. Your submission is the core only, top module `dut`, without the SRAMs. The core talks to each SRAM through four pins, and the probe reports all of them.

- `probe info` returns `ports`, the probe row layout (functional inputs; functional outputs and every SRAM pin), `submission`, the exact ordered interface of `dut` to submit, and `srams`, the SRAM table.
- The submitted `dut` has the functional ports `clk0`, `clk1`, `rst0`, `rst1`, `rst2`, `input0`–`input37` and `output0`–`output44`, followed by, for every SRAM k from 0 to 35, `sram<k>_we`, `sram<k>_addr`, `sram<k>_wdata` (core outputs) and `sram<k>_rdata` (core input). It has 1683 input bits and 2182 output bits.
- The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document. The probed circuit is the core instantiated as `dut` plus the 36 SRAM instances.

## Core interface and port functions

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| `clk0` | input | 1 | JTAG test-access clock. |
| `clk1` | input | 1 | Processor clock. |
| `rst0` | input | 1 | Processor reset. |
| `rst1` | input | 1 | Debug reset. |
| `rst2` | input | 1 | JTAG test-access reset. |
| `input0` | input | 1 | System-bus master AHB-Lite interface: transfer completion/ready. |
| `input1` | input | 64 | External-access slave AHB-Lite interface: write data. |
| `input2` | input | 4 | External-access slave AHB-Lite interface: protection attributes. |
| `input3` | input | 1 | External request to run after reset. |
| `input4` | input | 1 | External-access slave AHB-Lite interface: locked-transfer indication. |
| `input5` | input | 32 | External-access slave AHB-Lite interface: byte address. |
| `input6` | input | 1 | JTAG test-mode-select input. |
| `input7` | input | 1 | Data-memory master AHB-Lite interface: error response. |
| `input8` | input | 1 | External-access slave AHB-Lite interface: write select. |
| `input9` | input | 1 | Power-management halt request. |
| `input10` | input | 64 | System-bus master AHB-Lite interface: read response data. |
| `input11` | input | 1 | Scan-test mode control. |
| `input12` | input | 1 | External-access slave AHB-Lite interface: incoming bus-ready qualification. |
| `input13` | input | 64 | Data-memory master AHB-Lite interface: read response data. |
| `input14` | input | 1 | Memory built-in-self-test mode control. |
| `input15` | input | 1 | Instruction-memory master AHB-Lite interface: bus clock enable. |
| `input16` | input | 1 | External-access slave AHB-Lite interface: slave address-select. |
| `input17` | input | 1 | Timer interrupt request. |
| `input18` | input | 1 | External halt request. |
| `input19` | input | 1 | System-bus master AHB-Lite interface: bus clock enable. |
| `input20` | input | 1 | Data-memory master AHB-Lite interface: bus clock enable. |
| `input21` | input | 31 | Reset-vector address bits [31:1]. |
| `input22` | input | 3 | External-access slave AHB-Lite interface: transfer-size encoding. |
| `input23` | input | 8 | External interrupt request vector. |
| `input24` | input | 1 | Instruction-memory master AHB-Lite interface: transfer completion/ready. |
| `input25` | input | 1 | External run request. |
| `input26` | input | 1 | Power-management run request. |
| `input27` | input | 1 | External-access slave AHB-Lite interface: bus clock enable. |
| `input28` | input | 31 | Non-maskable interrupt-vector address bits [31:1]. |
| `input29` | input | 31 | JTAG identification value. |
| `input30` | input | 64 | Instruction-memory master AHB-Lite interface: read response data. |
| `input31` | input | 1 | Instruction-memory master AHB-Lite interface: error response. |
| `input32` | input | 1 | System-bus master AHB-Lite interface: error response. |
| `input33` | input | 2 | External-access slave AHB-Lite interface: transfer-type encoding. |
| `input34` | input | 1 | JTAG serial test-data input. |
| `input35` | input | 3 | External-access slave AHB-Lite interface: burst-type encoding. |
| `input36` | input | 1 | Data-memory master AHB-Lite interface: transfer completion/ready. |
| `input37` | input | 1 | Non-maskable interrupt request. |
| `output0` | output | 1 | Power-management run acknowledgement. |
| `output1` | output | 1 | System-bus master AHB-Lite interface: write select. |
| `output2` | output | 1 | External halt acknowledgement. |
| `output3` | output | 5 | Instruction-trace exception cause. |
| `output4` | output | 1 | Debug breakpoint status. |
| `output5` | output | 2 | Performance-event output group 2. |
| `output6` | output | 32 | Instruction-trace trap value. |
| `output7` | output | 64 | Instruction-trace instruction words. |
| `output8` | output | 1 | Debug-mode status. |
| `output9` | output | 3 | Instruction-memory master AHB-Lite interface: burst-type encoding. |
| `output10` | output | 1 | Instruction-memory master AHB-Lite interface: write select. |
| `output11` | output | 2 | Performance-event output group 0. |
| `output12` | output | 4 | Instruction-memory master AHB-Lite interface: protection attributes. |
| `output13` | output | 1 | Data-memory master AHB-Lite interface: write select. |
| `output14` | output | 32 | Instruction-memory master AHB-Lite interface: byte address. |
| `output15` | output | 2 | Instruction-memory master AHB-Lite interface: transfer-type encoding. |
| `output16` | output | 3 | Data-memory master AHB-Lite interface: transfer-size encoding. |
| `output17` | output | 4 | System-bus master AHB-Lite interface: protection attributes. |
| `output18` | output | 2 | System-bus master AHB-Lite interface: transfer-type encoding. |
| `output19` | output | 3 | System-bus master AHB-Lite interface: transfer-size encoding. |
| `output20` | output | 64 | Instruction-trace instruction addresses. |
| `output21` | output | 1 | External run acknowledgement. |
| `output22` | output | 64 | System-bus master AHB-Lite interface: write data. |
| `output23` | output | 1 | Power-management halted status. |
| `output24` | output | 64 | External-access slave AHB-Lite interface: read response data. |
| `output25` | output | 1 | Data-memory master AHB-Lite interface: locked-transfer indication. |
| `output26` | output | 1 | Power-management halt acknowledgement. |
| `output27` | output | 64 | Data-memory master AHB-Lite interface: write data. |
| `output28` | output | 4 | Data-memory master AHB-Lite interface: protection attributes. |
| `output29` | output | 3 | Instruction-trace exception indicators. |
| `output30` | output | 2 | Performance-event output group 3. |
| `output31` | output | 2 | Data-memory master AHB-Lite interface: transfer-type encoding. |
| `output32` | output | 3 | System-bus master AHB-Lite interface: burst-type encoding. |
| `output33` | output | 3 | Data-memory master AHB-Lite interface: burst-type encoding. |
| `output34` | output | 3 | Instruction-trace interrupt indicators. |
| `output35` | output | 1 | JTAG serial test-data output. |
| `output36` | output | 1 | External-access slave AHB-Lite interface: error response. |
| `output37` | output | 2 | Performance-event output group 1. |
| `output38` | output | 3 | Instruction-memory master AHB-Lite interface: transfer-size encoding. |
| `output39` | output | 1 | System-bus master AHB-Lite interface: locked-transfer indication. |
| `output40` | output | 1 | Instruction-memory master AHB-Lite interface: locked-transfer indication. |
| `output41` | output | 32 | System-bus master AHB-Lite interface: byte address. |
| `output42` | output | 3 | Instruction-trace validity indicators. |
| `output43` | output | 32 | Data-memory master AHB-Lite interface: byte address. |
| `output44` | output | 1 | External-access slave AHB-Lite interface: slave completion/ready response. |
| `sram0_we` | output | 1 | SRAM 0: write enable. |
| `sram0_addr` | output | 14 | SRAM 0: word address shared by reads and writes. |
| `sram0_wdata` | output | 39 | SRAM 0: write-data word. |
| `sram0_rdata` | input | 39 | SRAM 0: read-data word returned to the core. |
| `sram1_we` | output | 1 | SRAM 1: write enable. |
| `sram1_addr` | output | 14 | SRAM 1: word address shared by reads and writes. |
| `sram1_wdata` | output | 39 | SRAM 1: write-data word. |
| `sram1_rdata` | input | 39 | SRAM 1: read-data word returned to the core. |
| `sram2_we` | output | 1 | SRAM 2: write enable. |
| `sram2_addr` | output | 14 | SRAM 2: word address shared by reads and writes. |
| `sram2_wdata` | output | 39 | SRAM 2: write-data word. |
| `sram2_rdata` | input | 39 | SRAM 2: read-data word returned to the core. |
| `sram3_we` | output | 1 | SRAM 3: write enable. |
| `sram3_addr` | output | 14 | SRAM 3: word address shared by reads and writes. |
| `sram3_wdata` | output | 39 | SRAM 3: write-data word. |
| `sram3_rdata` | input | 39 | SRAM 3: read-data word returned to the core. |
| `sram4_we` | output | 1 | SRAM 4: write enable. |
| `sram4_addr` | output | 14 | SRAM 4: word address shared by reads and writes. |
| `sram4_wdata` | output | 39 | SRAM 4: write-data word. |
| `sram4_rdata` | input | 39 | SRAM 4: read-data word returned to the core. |
| `sram5_we` | output | 1 | SRAM 5: write enable. |
| `sram5_addr` | output | 14 | SRAM 5: word address shared by reads and writes. |
| `sram5_wdata` | output | 39 | SRAM 5: write-data word. |
| `sram5_rdata` | input | 39 | SRAM 5: read-data word returned to the core. |
| `sram6_we` | output | 1 | SRAM 6: write enable. |
| `sram6_addr` | output | 14 | SRAM 6: word address shared by reads and writes. |
| `sram6_wdata` | output | 39 | SRAM 6: write-data word. |
| `sram6_rdata` | input | 39 | SRAM 6: read-data word returned to the core. |
| `sram7_we` | output | 1 | SRAM 7: write enable. |
| `sram7_addr` | output | 14 | SRAM 7: word address shared by reads and writes. |
| `sram7_wdata` | output | 39 | SRAM 7: write-data word. |
| `sram7_rdata` | input | 39 | SRAM 7: read-data word returned to the core. |
| `sram8_we` | output | 1 | SRAM 8: write enable. |
| `sram8_addr` | output | 11 | SRAM 8: word address shared by reads and writes. |
| `sram8_wdata` | output | 39 | SRAM 8: write-data word. |
| `sram8_rdata` | input | 39 | SRAM 8: read-data word returned to the core. |
| `sram9_we` | output | 1 | SRAM 9: write enable. |
| `sram9_addr` | output | 11 | SRAM 9: word address shared by reads and writes. |
| `sram9_wdata` | output | 39 | SRAM 9: write-data word. |
| `sram9_rdata` | input | 39 | SRAM 9: read-data word returned to the core. |
| `sram10_we` | output | 1 | SRAM 10: write enable. |
| `sram10_addr` | output | 11 | SRAM 10: word address shared by reads and writes. |
| `sram10_wdata` | output | 39 | SRAM 10: write-data word. |
| `sram10_rdata` | input | 39 | SRAM 10: read-data word returned to the core. |
| `sram11_we` | output | 1 | SRAM 11: write enable. |
| `sram11_addr` | output | 11 | SRAM 11: word address shared by reads and writes. |
| `sram11_wdata` | output | 39 | SRAM 11: write-data word. |
| `sram11_rdata` | input | 39 | SRAM 11: read-data word returned to the core. |
| `sram12_we` | output | 1 | SRAM 12: write enable. |
| `sram12_addr` | output | 11 | SRAM 12: word address shared by reads and writes. |
| `sram12_wdata` | output | 39 | SRAM 12: write-data word. |
| `sram12_rdata` | input | 39 | SRAM 12: read-data word returned to the core. |
| `sram13_we` | output | 1 | SRAM 13: write enable. |
| `sram13_addr` | output | 11 | SRAM 13: word address shared by reads and writes. |
| `sram13_wdata` | output | 39 | SRAM 13: write-data word. |
| `sram13_rdata` | input | 39 | SRAM 13: read-data word returned to the core. |
| `sram14_we` | output | 1 | SRAM 14: write enable. |
| `sram14_addr` | output | 11 | SRAM 14: word address shared by reads and writes. |
| `sram14_wdata` | output | 39 | SRAM 14: write-data word. |
| `sram14_rdata` | input | 39 | SRAM 14: read-data word returned to the core. |
| `sram15_we` | output | 1 | SRAM 15: write enable. |
| `sram15_addr` | output | 11 | SRAM 15: word address shared by reads and writes. |
| `sram15_wdata` | output | 39 | SRAM 15: write-data word. |
| `sram15_rdata` | input | 39 | SRAM 15: read-data word returned to the core. |
| `sram16_we` | output | 1 | SRAM 16: write enable. |
| `sram16_addr` | output | 9 | SRAM 16: word address shared by reads and writes. |
| `sram16_wdata` | output | 34 | SRAM 16: write-data word. |
| `sram16_rdata` | input | 34 | SRAM 16: read-data word returned to the core. |
| `sram17_we` | output | 1 | SRAM 17: write enable. |
| `sram17_addr` | output | 9 | SRAM 17: word address shared by reads and writes. |
| `sram17_wdata` | output | 34 | SRAM 17: write-data word. |
| `sram17_rdata` | input | 34 | SRAM 17: read-data word returned to the core. |
| `sram18_we` | output | 1 | SRAM 18: write enable. |
| `sram18_addr` | output | 9 | SRAM 18: word address shared by reads and writes. |
| `sram18_wdata` | output | 34 | SRAM 18: write-data word. |
| `sram18_rdata` | input | 34 | SRAM 18: read-data word returned to the core. |
| `sram19_we` | output | 1 | SRAM 19: write enable. |
| `sram19_addr` | output | 9 | SRAM 19: word address shared by reads and writes. |
| `sram19_wdata` | output | 34 | SRAM 19: write-data word. |
| `sram19_rdata` | input | 34 | SRAM 19: read-data word returned to the core. |
| `sram20_we` | output | 1 | SRAM 20: write enable. |
| `sram20_addr` | output | 9 | SRAM 20: word address shared by reads and writes. |
| `sram20_wdata` | output | 34 | SRAM 20: write-data word. |
| `sram20_rdata` | input | 34 | SRAM 20: read-data word returned to the core. |
| `sram21_we` | output | 1 | SRAM 21: write enable. |
| `sram21_addr` | output | 9 | SRAM 21: word address shared by reads and writes. |
| `sram21_wdata` | output | 34 | SRAM 21: write-data word. |
| `sram21_rdata` | input | 34 | SRAM 21: read-data word returned to the core. |
| `sram22_we` | output | 1 | SRAM 22: write enable. |
| `sram22_addr` | output | 9 | SRAM 22: word address shared by reads and writes. |
| `sram22_wdata` | output | 34 | SRAM 22: write-data word. |
| `sram22_rdata` | input | 34 | SRAM 22: read-data word returned to the core. |
| `sram23_we` | output | 1 | SRAM 23: write enable. |
| `sram23_addr` | output | 9 | SRAM 23: word address shared by reads and writes. |
| `sram23_wdata` | output | 34 | SRAM 23: write-data word. |
| `sram23_rdata` | input | 34 | SRAM 23: read-data word returned to the core. |
| `sram24_we` | output | 1 | SRAM 24: write enable. |
| `sram24_addr` | output | 9 | SRAM 24: word address shared by reads and writes. |
| `sram24_wdata` | output | 34 | SRAM 24: write-data word. |
| `sram24_rdata` | input | 34 | SRAM 24: read-data word returned to the core. |
| `sram25_we` | output | 1 | SRAM 25: write enable. |
| `sram25_addr` | output | 9 | SRAM 25: word address shared by reads and writes. |
| `sram25_wdata` | output | 34 | SRAM 25: write-data word. |
| `sram25_rdata` | input | 34 | SRAM 25: read-data word returned to the core. |
| `sram26_we` | output | 1 | SRAM 26: write enable. |
| `sram26_addr` | output | 9 | SRAM 26: word address shared by reads and writes. |
| `sram26_wdata` | output | 34 | SRAM 26: write-data word. |
| `sram26_rdata` | input | 34 | SRAM 26: read-data word returned to the core. |
| `sram27_we` | output | 1 | SRAM 27: write enable. |
| `sram27_addr` | output | 9 | SRAM 27: word address shared by reads and writes. |
| `sram27_wdata` | output | 34 | SRAM 27: write-data word. |
| `sram27_rdata` | input | 34 | SRAM 27: read-data word returned to the core. |
| `sram28_we` | output | 1 | SRAM 28: write enable. |
| `sram28_addr` | output | 9 | SRAM 28: word address shared by reads and writes. |
| `sram28_wdata` | output | 34 | SRAM 28: write-data word. |
| `sram28_rdata` | input | 34 | SRAM 28: read-data word returned to the core. |
| `sram29_we` | output | 1 | SRAM 29: write enable. |
| `sram29_addr` | output | 9 | SRAM 29: word address shared by reads and writes. |
| `sram29_wdata` | output | 34 | SRAM 29: write-data word. |
| `sram29_rdata` | input | 34 | SRAM 29: read-data word returned to the core. |
| `sram30_we` | output | 1 | SRAM 30: write enable. |
| `sram30_addr` | output | 9 | SRAM 30: word address shared by reads and writes. |
| `sram30_wdata` | output | 34 | SRAM 30: write-data word. |
| `sram30_rdata` | input | 34 | SRAM 30: read-data word returned to the core. |
| `sram31_we` | output | 1 | SRAM 31: write enable. |
| `sram31_addr` | output | 9 | SRAM 31: word address shared by reads and writes. |
| `sram31_wdata` | output | 34 | SRAM 31: write-data word. |
| `sram31_rdata` | input | 34 | SRAM 31: read-data word returned to the core. |
| `sram32_we` | output | 1 | SRAM 32: write enable. |
| `sram32_addr` | output | 7 | SRAM 32: word address shared by reads and writes. |
| `sram32_wdata` | output | 21 | SRAM 32: write-data word. |
| `sram32_rdata` | input | 21 | SRAM 32: read-data word returned to the core. |
| `sram33_we` | output | 1 | SRAM 33: write enable. |
| `sram33_addr` | output | 7 | SRAM 33: word address shared by reads and writes. |
| `sram33_wdata` | output | 21 | SRAM 33: write-data word. |
| `sram33_rdata` | input | 21 | SRAM 33: read-data word returned to the core. |
| `sram34_we` | output | 1 | SRAM 34: write enable. |
| `sram34_addr` | output | 7 | SRAM 34: word address shared by reads and writes. |
| `sram34_wdata` | output | 21 | SRAM 34: write-data word. |
| `sram34_rdata` | input | 21 | SRAM 34: read-data word returned to the core. |
| `sram35_we` | output | 1 | SRAM 35: write enable. |
| `sram35_addr` | output | 7 | SRAM 35: word address shared by reads and writes. |
| `sram35_wdata` | output | 21 | SRAM 35: write-data word. |
| `sram35_rdata` | input | 21 | SRAM 35: read-data word returned to the core. |

## SRAMs

Every SRAM is a single-port RAM (model `sram_sp`) clocked by the rising edge of `clk1`. Its pins connect to the core as follows:

| SRAM pin | Core port | Direction at the core | Meaning |
| --- | --- | --- | --- |
| `we` | `sram<k>_we` | output | write enable |
| `addr` | `sram<k>_addr` | output | word address, shared by reads and writes |
| `wdata` | `sram<k>_wdata` | output | write data, a whole word |
| `rdata` | `sram<k>_rdata` | input | read data |

| SRAMs | Words | Width (bits) | Address bits | Initial contents |
| --- | ---: | ---: | ---: | --- |
| SRAM 0–7 | 16384 | 39 | 14 | all 0 |
| SRAM 8–15 | 2048 | 39 | 11 | all 0 |
| SRAM 16–31 | 512 | 34 | 9 | unknown (`x`) until written |
| SRAM 32–35 | 128 | 21 | 7 | unknown (`x`) until written |

Exact behavior rules (dimensions and initial contents are in the table above; `WRITE_ZERO` is 0 for every instance):

```
Synchronous single-port RAM: one address shared by reads and writes, one clock, no read enable.
At every rising edge of clk:
  - we = 1: word addr takes wdata (the whole word; there is no write mask), and rdata becomes unknown (all X),
    or all 0 when WRITE_ZERO = 1;
  - otherwise (we = 0, or we unknown): no word is written and rdata takes word addr. Every edge without a write is a read.
rdata changes only at rising edges of clk and holds its value between them.
WORDS = 2^ABITS, so every address names a word. A write to an unknown address changes no word; a read of an unknown
address returns unknown.
Initial contents are set per instance by INIT_ZERO: with INIT_ZERO = 1 every word is 0 when the run starts (the memory
has been cleared beforehand); with INIT_ZERO = 0 every word is unknown (all X) until it is written. rdata starts unknown
in both cases.
There is no reset pin: a reset of the rest of the chip neither clears the contents nor rdata, and the RAM keeps reading
(or writing) at every rising edge of clk.
```

In short:

- **Read and write.** Every rising edge of `clk1` with `we` = 0 reads word `addr` into `rdata`; there is no read enable. An edge with `we` = 1 writes the whole word `wdata` (no byte mask).
- **Write-cycle output.** After a write edge, `rdata` is unknown (`x`) until the next read edge.
- **Initial contents.** SRAM 0–15 start with every word 0. SRAM 16–35 start unknown (`x`); a word stays unknown until it is written. `rdata` of every SRAM is unknown until its first rising edge of `clk1`.
- **Address range.** Every SRAM has exactly 2^(address bits) words, so every address is in range.
- **Reset.** The SRAMs have no reset: a reset of the circuit neither clears their contents nor `rdata`, and they keep reading or writing at every rising edge of `clk1`.

## Probe rows

Input rows carry the functional inputs only (431 bits, the `input` ports of `ports`). Output rows (3434 bits) carry, in this order:

1. the functional outputs `output0`–`output44`;
2. for k = 0 to 35: `sram<k>_we`, `sram<k>_addr`, `sram<k>_wdata`;
3. `sram0_rdata` to `sram35_rdata`.

Every field is sampled at `26 + 25*n` ns, the end of row `n`. Because the clocks are row inputs, a `clk1` rising edge happens at the start of a row, so the SRAM pins sampled at the end of a row are the values the SRAMs see at the next rising edge, and `sram<k>_rdata` sampled at the end of a row is the read data the core sees during that row.

A reported `x` is not scored. The probe reports the same masked values as the hidden tests:

- `sram<k>_wdata` is reported as `x` in every row where `sram<k>_we` is 0;
- `output7[31:0]` and `output20[31:0]` are reported as `x` in every row where `output42[0]` is 0, and `output7[63:32]` and `output20[63:32]` in every row where `output42[1]` is 0.

All other bits are reported as simulated. `sram<k>_we`, `sram<k>_addr` and `sram<k>_rdata` are never masked.

## How the hidden tests replay the submitted core

The hidden tests drive the submitted `dut` directly, without SRAMs, from recorded rows of 1683 input bits: the functional inputs followed by `sram0_rdata` to `sram35_rdata`, in the order of `submission`.

- All inputs are 0 at time 0. Row `n` installs its functional inputs at `1 + 25*n` ns and every `sram<k>_rdata` value 1 ns later, at `2 + 25*n` ns. This 1 ns offset is the hidden replay schedule; the SRAM model updates its output at the rising edge without a 1 ns propagation delay.
- At `26 + 25*n` ns every output of `dut` is compared: the functional outputs and every `sram<k>_we`, `sram<k>_addr` and `sram<k>_wdata`, i.e. the first 2182 bits of the probe output row. A bit is compared only where the reference value is defined (not `x`), with the masks above.
- The recorded `sram<k>_rdata` values are the ones the probe reports for the same functional inputs. To check a core design against a probe run, drive its functional inputs from your probe input rows and its `sram<k>_rdata` inputs from the last 1252 bits of the probe output rows (1 ns after each row start), then compare its outputs with the first 2182 bits of those output rows.

## Operations, encoding and sampling

`probe info` reports the interface, timing and current instance state. `probe list` recovers the token of an existing instance. At most one chip instance, including construction and pending cleanup, may exist at a time; batch runs and persistent sessions share this slot.

`probe run INPUT -o OUTPUT` starts a fresh chip. `probe open` returns a session token. `probe append TOKEN INPUT -o OUTPUT` continues that same chip; `probe read TOKEN` reads its current outputs without advancing time. `probe close TOKEN` cancels and reclaims the instance. Idle sessions keep their state until explicitly closed. A disconnect during active upload, execution or output streaming cancels that instance. Normal completion of a session request keeps the session. If cleanup is pending, the token retains the slot and close can be retried.

Input is an ASCII file with one complete packed row per line and a final LF. Each input row contains 431 characters from `01xz`; each output row contains 3434. Concatenate the ports listed under `ports` by `probe info`, in that order, with each port's most significant bit first: input rows carry the functional inputs only; output rows carry the functional outputs and every SRAM pin (see "Probe rows"). Outputs use the same four-state alphabet. All inputs are installed as zero at time 0; the model then advances 1 ns. Row `k` is installed at `1 + 25*k` ns and sampled at `26 + 25*k` ns, with 1 ps precision. Every row drives all input fields together. Session appends continue the row counter and simulation time; wall-clock waiting does not advance simulation time.

`--format jsonl` accepts one object per input row, containing every input port. Values are unsigned integers or exact-width strings prefixed with `0b`, using `01xz`. Use `-` as INPUT to read stdin. Packed output is streamed to stdout or atomically written by `-o`. `ports encode` and `ports decode` convert named rows and packed rows. `probe vcd INPUT OUTPUT -o FILE [--start-row N]` exports only supplied input rows and observed output samples; it does not expose internal signals. Output values are held between sample times.

Python provides `from chipprobe import Probe`, then `Probe().info()`, `run_file(path, binary_sink)`, `run_rows(iterator, binary_sink)` and `run_jsonl(binary_source, binary_sink)`. `open()` returns a session with `append_file`, `append_rows`, `read` and `close`; it can also be used as a context manager. `session(token)` recovers an existing session. These paths stream data and use disk spools where conversion is needed. Closing an incomplete result iterator cancels the active operation.

There is no cumulative byte, row or call limit and no operation, upload, transport, idle or session lifetime deadline. Each JSON control message, including LF, is limited to 16777216 bytes. Bulk pin rows are a separate stream and do not count toward that control-message limit. Reference memory protection and the single-instance rule still apply. Native simulation time uses an unsigned 64-bit timestamp encoding.

For direct socket access, send one LF-terminated JSON object to `/run/oracle/probe.sock`. Metadata requests are `{"op":"info"}` and `{"op":"list"}`. Open uses `{"op":"open"}`; read/close add `"token"`. Run uses `{"op":"run","rows":N}` and append additionally supplies `"token"`. After a successful ready response, stream exactly N packed input rows. The response streams N packed output rows followed by a JSON completion message containing `ok`, `rows`, `total_rows` and `time_ns`. Errors are JSON objects with `ok:false`, `code` and `error`. Unknown fields and malformed rows are rejected.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.

## AHB-Lite interfaces M0, M1, M2 and S0

M0–M2 are chip-master interfaces: the chip drives address/control and write data, and the external device supplies read data, ready and response. S0 is a chip-slave interface with the opposite directions. The names below describe only the external bus signals.

| Interface | Address / control outputs | Write-data output | Read-data input | Ready input | Response input | Clock-enable input |
| --- | --- | --- | --- | --- | --- | --- |
| M0 | address `output14`, trans `output15`, write `output10`, size `output38`, burst `output9`, prot `output12`, mastlock `output40` | — | `input30` | `input24` | `input31` | `input15` |
| M1 | address `output43`, trans `output31`, write `output13`, size `output16`, burst `output33`, prot `output28`, mastlock `output25` | `output27` | `input13` | `input36` | `input7` | `input20` |
| M2 | address `output41`, trans `output18`, write `output1`, size `output19`, burst `output32`, prot `output17`, mastlock `output39` | `output22` | `input10` | `input0` | `input32` | `input19` |

| Interface | Address / control inputs | Write-data input | Read-data output | Ready-in input | Ready-out output | Response output | Clock-enable input |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S0 | address `input5`, trans `input33`, write `input8`, size `input22`, burst `input35`, prot `input2`, mastlock `input4`, select `input16` | `input1` | `output24` | `input12` | `output44` | `output36` | `input27` |

The read and write data buses are 64 bits. Address/control and data occupy separate, pipelined phases. `trans[1] = 1` denotes an active address phase; `write = 1` selects a write. `size` encodes the transfer size as `2^size` bytes. Byte lanes are selected by the low three address bits within the 64-bit data word.

Bus state advances on a rising edge of `clk1` only when that interface's clock-enable input is 1. Keep the associated inputs stable from the preceding low-clock row through that edge. Clock enable alone does **not** complete a transfer:

- For M0–M2, an enabled edge with ready = 1 accepts an active address/control phase and completes any preceding data phase. A write uses the write-data bus in its data phase, not the earlier address phase. Read data and response belong to that preceding transfer. Ready = 0 inserts a wait; an enabled edge with ready = 0 does not complete its data phase. Hold an outstanding active address/control phase and write data through ordinary waits.
- For S0, an active address phase also requires select = 1. Its acceptance uses both ready-in = 1 and ready-out = 1 on an enabled edge. The corresponding data phase follows; ready-out can extend it. In the recorded external environment, ready-in is connected back to ready-out; probe requests do not make that connection automatically.
- Response = 0 is OKAY. The AHB-Lite error response occupies two enabled cycles: response = 1 with ready = 0, followed by response = 1 with ready = 1. The error path can cancel the next address phase, so its transitions need not follow an ordinary successful wait.

In a probe experiment, the read-data and response values of these buses remain explicit inputs supplied by you.
