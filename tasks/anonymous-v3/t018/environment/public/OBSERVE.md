# Observe the circuit

## What the probe runs and what you submit

The probe runs a black box made of a core and 20 SRAMs. You submit only the core, as top module `dut`; the SRAMs are not part of the submission. The black box has only the functional inputs `clk`, `rst` and `input0` … `input8`. Every SRAM interface signal is observable: the requests the core drives into each SRAM and the read data each SRAM returns to the core.

`probe info` returns the machine-readable interface: `ports` is the probe row layout (inputs: the functional inputs; outputs: the functional outputs followed by every SRAM pin), `submission` is the exact ordered interface of the core you submit (`top`, `ports` with names, directions and widths, `input_bits`, `output_bits`), and `srams` lists each SRAM with its model, parameters and pins. `ports info` prints the same interface.

## Core interface (the submission)

Port order: `clk`, `rst`, `input0` … `input8`, `output0` … `output9`, then the pins of SRAM 0, SRAM 1 … SRAM 19, each SRAM in the order listed below.

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| clk | input | 1 | Processor clock. |
| rst | input | 1 | Reset. |
| input0 | input | 1 | Start program execution. |
| input1 | input | 1024 | Memory response payload: two lanes of 512 bits. |
| input2 | input | 2 | One response-valid bit per memory channel. |
| input3 | input | 106 | Memory response tags: two lanes of 53 bits, matching the corresponding request tags. |
| input4 | input | 2 | One downstream request-ready bit per memory channel. |
| input5 | input | 1 | Device-control register request valid. |
| input6 | input | 32 | Device-control register write data. |
| input7 | input | 12 | Device-control register address. |
| input8 | input | 1 | Device-control operation. |
| output0 | output | 32 | Device-control register read data. |
| output1 | output | 2 | One read/write bit per memory channel. |
| output2 | output | 2 | One request-valid bit per memory channel. |
| output3 | output | 1024 | Memory write payload: two lanes of 512 bits. |
| output4 | output | 106 | Memory request tags: two lanes of 53 bits. |
| output5 | output | 1 | Device-control response valid. |
| output6 | output | 52 | Memory request addresses: two 26-bit addresses, in units of 64-byte lines. |
| output7 | output | 1 | Program execution in progress. |
| output8 | output | 2 | One response-ready bit per memory channel. |
| output9 | output | 128 | Memory write byte enables: two lanes of 64 bits, one bit per payload byte. |
| `sram0_we` | output | 1 | SRAM 0: write enable. |
| `sram0_re` | output | 1 | SRAM 0: read enable. |
| `sram0_addr` | output | 6 | SRAM 0: word address shared by reads and writes. |
| `sram0_wdata` | output | 32 | SRAM 0: write-data word. |
| `sram0_rdata` | input | 32 | SRAM 0: read-data word returned to the core. |
| `sram1_we` | output | 1 | SRAM 1: write enable. |
| `sram1_re` | output | 1 | SRAM 1: read enable. |
| `sram1_addr` | output | 6 | SRAM 1: word address shared by reads and writes. |
| `sram1_wdata` | output | 32 | SRAM 1: write-data word. |
| `sram1_rdata` | input | 32 | SRAM 1: read-data word returned to the core. |
| `sram2_we` | output | 1 | SRAM 2: write enable. |
| `sram2_re` | output | 1 | SRAM 2: read enable. |
| `sram2_addr` | output | 6 | SRAM 2: word address shared by reads and writes. |
| `sram2_wdata` | output | 32 | SRAM 2: write-data word. |
| `sram2_rdata` | input | 32 | SRAM 2: read-data word returned to the core. |
| `sram3_we` | output | 1 | SRAM 3: write enable. |
| `sram3_re` | output | 1 | SRAM 3: read enable. |
| `sram3_addr` | output | 6 | SRAM 3: word address shared by reads and writes. |
| `sram3_wdata` | output | 32 | SRAM 3: write-data word. |
| `sram3_rdata` | input | 32 | SRAM 3: read-data word returned to the core. |
| `sram4_we` | output | 1 | SRAM 4: write enable. |
| `sram4_re` | output | 1 | SRAM 4: read enable. |
| `sram4_addr` | output | 6 | SRAM 4: word address shared by reads and writes. |
| `sram4_wdata` | output | 32 | SRAM 4: write-data word. |
| `sram4_rdata` | input | 32 | SRAM 4: read-data word returned to the core. |
| `sram5_we` | output | 1 | SRAM 5: write enable. |
| `sram5_re` | output | 1 | SRAM 5: read enable. |
| `sram5_addr` | output | 6 | SRAM 5: word address shared by reads and writes. |
| `sram5_wdata` | output | 32 | SRAM 5: write-data word. |
| `sram5_rdata` | input | 32 | SRAM 5: read-data word returned to the core. |
| `sram6_we` | output | 1 | SRAM 6: write enable. |
| `sram6_re` | output | 1 | SRAM 6: read enable. |
| `sram6_addr` | output | 6 | SRAM 6: word address shared by reads and writes. |
| `sram6_wdata` | output | 32 | SRAM 6: write-data word. |
| `sram6_rdata` | input | 32 | SRAM 6: read-data word returned to the core. |
| `sram7_we` | output | 1 | SRAM 7: write enable. |
| `sram7_re` | output | 1 | SRAM 7: read enable. |
| `sram7_addr` | output | 6 | SRAM 7: word address shared by reads and writes. |
| `sram7_wdata` | output | 32 | SRAM 7: write-data word. |
| `sram7_rdata` | input | 32 | SRAM 7: read-data word returned to the core. |
| `sram8_we` | output | 1 | SRAM 8: write enable. |
| `sram8_re` | output | 1 | SRAM 8: read enable. |
| `sram8_addr` | output | 6 | SRAM 8: word address shared by reads and writes. |
| `sram8_wdata` | output | 32 | SRAM 8: write-data word. |
| `sram8_rdata` | input | 32 | SRAM 8: read-data word returned to the core. |
| `sram9_we` | output | 1 | SRAM 9: write enable. |
| `sram9_re` | output | 1 | SRAM 9: read enable. |
| `sram9_addr` | output | 6 | SRAM 9: word address shared by reads and writes. |
| `sram9_wdata` | output | 32 | SRAM 9: write-data word. |
| `sram9_rdata` | input | 32 | SRAM 9: read-data word returned to the core. |
| `sram10_we` | output | 1 | SRAM 10: write enable. |
| `sram10_re` | output | 1 | SRAM 10: read enable. |
| `sram10_addr` | output | 6 | SRAM 10: word address shared by reads and writes. |
| `sram10_wdata` | output | 32 | SRAM 10: write-data word. |
| `sram10_rdata` | input | 32 | SRAM 10: read-data word returned to the core. |
| `sram11_we` | output | 1 | SRAM 11: write enable. |
| `sram11_re` | output | 1 | SRAM 11: read enable. |
| `sram11_addr` | output | 6 | SRAM 11: word address shared by reads and writes. |
| `sram11_wdata` | output | 32 | SRAM 11: write-data word. |
| `sram11_rdata` | input | 32 | SRAM 11: read-data word returned to the core. |
| `sram12_we` | output | 1 | SRAM 12: write enable. |
| `sram12_re` | output | 1 | SRAM 12: read enable. |
| `sram12_addr` | output | 6 | SRAM 12: word address shared by reads and writes. |
| `sram12_wdata` | output | 32 | SRAM 12: write-data word. |
| `sram12_rdata` | input | 32 | SRAM 12: read-data word returned to the core. |
| `sram13_we` | output | 1 | SRAM 13: write enable. |
| `sram13_re` | output | 1 | SRAM 13: read enable. |
| `sram13_addr` | output | 6 | SRAM 13: word address shared by reads and writes. |
| `sram13_wdata` | output | 32 | SRAM 13: write-data word. |
| `sram13_rdata` | input | 32 | SRAM 13: read-data word returned to the core. |
| `sram14_we` | output | 1 | SRAM 14: write enable. |
| `sram14_re` | output | 1 | SRAM 14: read enable. |
| `sram14_addr` | output | 6 | SRAM 14: word address shared by reads and writes. |
| `sram14_wdata` | output | 32 | SRAM 14: write-data word. |
| `sram14_rdata` | input | 32 | SRAM 14: read-data word returned to the core. |
| `sram15_we` | output | 1 | SRAM 15: write enable. |
| `sram15_re` | output | 1 | SRAM 15: read enable. |
| `sram15_addr` | output | 6 | SRAM 15: word address shared by reads and writes. |
| `sram15_wdata` | output | 32 | SRAM 15: write-data word. |
| `sram15_rdata` | input | 32 | SRAM 15: read-data word returned to the core. |
| `sram16_we` | output | 1 | SRAM 16: write enable. |
| `sram16_re` | output | 1 | SRAM 16: read enable. |
| `sram16_addr` | output | 10 | SRAM 16: word address shared by reads and writes. |
| `sram16_wdata` | output | 32 | SRAM 16: write-data word. |
| `sram16_wmask` | output | 4 | SRAM 16: write mask; enabled groups are specified in the SRAM rules. |
| `sram16_rdata` | input | 32 | SRAM 16: read-data word returned to the core. |
| `sram17_we` | output | 1 | SRAM 17: write enable. |
| `sram17_re` | output | 1 | SRAM 17: read enable. |
| `sram17_addr` | output | 10 | SRAM 17: word address shared by reads and writes. |
| `sram17_wdata` | output | 32 | SRAM 17: write-data word. |
| `sram17_wmask` | output | 4 | SRAM 17: write mask; enabled groups are specified in the SRAM rules. |
| `sram17_rdata` | input | 32 | SRAM 17: read-data word returned to the core. |
| `sram18_we` | output | 1 | SRAM 18: write enable. |
| `sram18_re` | output | 1 | SRAM 18: read enable. |
| `sram18_addr` | output | 10 | SRAM 18: word address shared by reads and writes. |
| `sram18_wdata` | output | 32 | SRAM 18: write-data word. |
| `sram18_wmask` | output | 4 | SRAM 18: write mask; enabled groups are specified in the SRAM rules. |
| `sram18_rdata` | input | 32 | SRAM 18: read-data word returned to the core. |
| `sram19_we` | output | 1 | SRAM 19: write enable. |
| `sram19_re` | output | 1 | SRAM 19: read enable. |
| `sram19_addr` | output | 10 | SRAM 19: word address shared by reads and writes. |
| `sram19_wdata` | output | 32 | SRAM 19: write-data word. |
| `sram19_wmask` | output | 4 | SRAM 19: write mask; enabled groups are specified in the SRAM rules. |
| `sram19_rdata` | input | 32 | SRAM 19: read-data word returned to the core. |

SRAM k pins for k = 0 … 15, in order:

| Pin | Direction at the core | Width | Meaning |
| --- | --- | ---: | --- |
| `sram<k>_we` | output | 1 | write enable |
| `sram<k>_re` | output | 1 | read enable |
| `sram<k>_addr` | output | 6 | address (shared by reads and writes) |
| `sram<k>_wdata` | output | 32 | write data |
| `sram<k>_rdata` | input | 32 | read data, returned by the SRAM |

SRAM k pins for k = 16 … 19, in order:

| Pin | Direction at the core | Width | Meaning |
| --- | --- | ---: | --- |
| `sram<k>_we` | output | 1 | write enable |
| `sram<k>_re` | output | 1 | read enable |
| `sram<k>_addr` | output | 10 | address (shared by reads and writes) |
| `sram<k>_wdata` | output | 32 | write data |
| `sram<k>_wmask` | output | 4 | write lane mask (lane j = bits [8j+7:8j]) |
| `sram<k>_rdata` | input | 32 | read data, returned by the SRAM |

The core has 31 inputs (1823 bits) and 94 outputs (2182 bits).

## The SRAMs

All SRAMs are clocked by `clk`. Each SRAM's `rst` pin is connected to the black box input `rst`; with `RESET_CLEAR` = 0 it has no effect.

| SRAM | Model | `WORDS` | `ABITS` | `WIDTH` | `LANES` | `INIT_ZERO` | `RESET_CLEAR` | Initial contents |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 0 … 15 | `sram_sp` | 64 | 6 | 32 | – | 0 | 0 | unknown (x) |
| 16 … 19 | `sram_sp_mask` | 1024 | 10 | 32 | 4 | 0 | 0 | unknown (x) |

Behavior rules for `sram_sp`:

> Synchronous single-port RAM: one address shared by reads and writes, one clock, a read enable, whole-word writes.
> At a rising edge of clk:
> - we = 1: word addr takes wdata. we = 0 or unknown: no word is written.
> - re = 1: rdata takes word addr as it was before this edge, so a read and a write of the same word at one edge
> return the old word. re = 0 or unknown: rdata keeps its value.
> rdata changes only at rising edges of clk and holds its value between them.
> Addresses at or above WORDS read unknown (all X) and ignore writes. An unknown address reads unknown and writes no word.
> Contents start unknown (all X), or all 0 when INIT_ZERO = 1. rdata starts unknown.
> rst has an effect only when RESET_CLEAR = 1: then a rising edge with rst = 1 sets rdata to 0 instead of reading
> (writes still happen). With RESET_CLEAR = 0, rst is ignored and the contents and rdata are kept through reset.

Behavior rules for `sram_sp_mask`:

> Synchronous single-port RAM with a lane write mask: one address shared by reads and writes, one clock, a read enable.
> A word has LANES lanes of WIDTH/LANES bits; lane j is bits [j*(WIDTH/LANES) + WIDTH/LANES - 1 : j*(WIDTH/LANES)].
> At a rising edge of clk:
> - we = 1: for every j with wmask[j] = 1, lane j of word addr takes lane j of wdata; lanes with wmask[j] = 0 or
> unknown keep their value. we = 0 or unknown: no word is written.
> - re = 1: rdata takes word addr as it was before this edge, so a read and a write of the same word at one edge
> return the old word. re = 0 or unknown: rdata keeps its value.
> rdata changes only at rising edges of clk and holds its value between them.
> Addresses at or above WORDS read unknown (all X) and ignore writes. An unknown address reads unknown and writes no word.
> Contents start unknown (all X), or all 0 when INIT_ZERO = 1. rdata starts unknown.
> rst has an effect only when RESET_CLEAR = 1: then a rising edge with rst = 1 sets rdata to 0 instead of reading
> (writes still happen). With RESET_CLEAR = 0, rst is ignored and the contents and rdata are kept through reset.

Every address of these SRAMs is in range (`WORDS` = 2^`ABITS`). The SRAMs keep their contents and read data while the rest of the chip is reset.

The SRAM model types are `sram_sp` and `sram_sp_mask`. The reference black box consists of `dut` plus the 20 SRAM instances with the parameters above; its ports are the functional ports and the SRAM pins are internal nets named as in the core. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

## Main memory

There are two independent main-memory channels outside the chip. Each request and response bus holds one field per channel, with channel *c* in the *c*-th field from the least significant end.

| Port | Role |
| --- | --- |
| `output2` | request valid, one bit per channel |
| `output1` | request kind, one bit per channel (1 = write, 0 = read) |
| `output6` | request address, 26 bits per channel, in units of 64-byte lines |
| `output9` | write byte enables, 64 bits per channel |
| `output3` | write data, 512 bits per channel |
| `output4` | request tag, 53 bits per channel |
| `input4` | request ready, one bit per channel |
| `input2` | response valid, one bit per channel |
| `input1` | response data, 512 bits per channel |
| `input3` | response tag, 53 bits per channel |
| `output8` | response ready, one bit per channel |

- **Requests:** a request is accepted at a rising edge where its valid and ready bits are both 1.
- **Reads:** a read response carries the corresponding request's tag. Responses can arrive after any delay. A response is consumed at a rising edge where its valid and ready bits are both 1.
- **Writes:** writes return no response.
- **Initial contents:** in the hidden test cases, main-memory bytes that the test has not written read as 0. In probe experiments you supply the responses yourself.

## Operations, encoding and sampling

Rows are ASCII with a final LF. An input row has 1183 characters and an output row has 2822, each from `01xz`. An input row concatenates the functional inputs `clk`, `rst`, `input0` … `input8`; an output row concatenates `output0` … `output9` and then every SRAM pin of SRAM 0 … SRAM 19 in the core port order above (requests and read data). Ports are packed in the order of `ports` returned by `probe info`, filtered by direction, most significant bit first within each port. Integers are unsigned; full-width `0b` strings can also contain x/z. The `ports` Python module provides `pack(values, direction)`, `unpack(row, direction)` and `validate_row(row, direction)`, plus JSONL encode/decode operations through its command line.

All input pins initially have value 0. A new model waits 1 ns; input row k is applied at `1+25*k` ns and output is sampled at `26+25*k` ns. Precision is 1 ps. Stateful steps continue the same row index and simulation time. A rising edge of `clk` happens when a row changes `clk` from 0 to 1; the SRAMs and the core update on that edge.

Some data fields are reported as `x` when their qualifier is a known 0 in the same output row; qualifier values 1, x or z leave the data reported. `output0` is `x` when `output5` is 0. For channel *c*, the request kind bit `output1[c]`, the address field and the tag field of `output6` and `output4` are `x` when `output2[c]` is 0; the 64 byte enables of channel *c* in `output9` are `x` when `output2[c] && output1[c]` is 0; byte *j* of channel *c* of `output3` (bits [512c+8j+7 : 512c+8j]) is `x` when `output2[c] && output1[c] && output9[64c+j]` is 0. For every SRAM k, `sram<k>_addr` is `x` when `sram<k>_we || sram<k>_re` is 0; for k = 0 … 15, `sram<k>_wdata` is `x` when `sram<k>_we` is 0; for k = 16 … 19, `sram<k>_wmask` is `x` when `sram<k>_we` is 0 and lane *j* of `sram<k>_wdata` is `x` when `sram<k>_we && sram<k>_wmask[j]` is 0. These bits are unscored. Qualifiers, read data and every other output bit are always reported as simulated. A reference x output bit is not compared by the verifier; candidate x/z at a reference-defined bit fails.

`probe info` is a complete request. `probe run FILE [-o OUTPUT] [--vcd WAVE]` streams a complete file through a fresh chip. `probe open` returns an opaque token. `probe step TOKEN FILE [-o OUTPUT] [--vcd WAVE]` applies more rows to that chip. `probe sessions` lists open chips; `probe close TOKEN` closes and cancels that chip, including a busy step; `probe close-all` closes all sessions. `probe cancel` cancels a running batch. Closing then opening creates a fresh chip. No operation applies an implicit reset. Output files are replaced only after successful completion. If an operation fails after returning rows, an explicit output target is preserved and those returned rows are saved as `OUTPUT.partial`. VCD is generated from the same returned rows and shows only the row fields under `dut`: the functional ports and every SRAM pin, with the masked bits as `x`.

Exactly one chip can be alive at a time; a batch and an open session share that slot. Info, list, close and cancel remain available while another operation runs. A busy request is rejected without advancing a chip. Sessions have no idle or absolute lifetime limit. There are no cumulative file, sample, query, log, operation, replay, upload or transport idle limits. The overall task limit and deployed memory/disk allocations still apply. Each JSON control request, including its LF, must be at most 16777216 bytes; the row data following it is a separate stream. Invalid requests are rejected before changing an existing chip. A native execution or cleanup failure is reported as an infrastructure failure.

The Unix socket accepts one LF-terminated JSON control object per connection. Metadata requests use `{"op":"info"}`, `{"op":"open"}`, `{"op":"sessions"}`, `{"op":"close-all"}` or `{"op":"cancel"}`. Close uses `{"op":"close","session":"TOKEN"}`. Batch uses `{"op":"run","rows":N}`; step uses `{"op":"step","session":"TOKEN","rows":N}`. N is a positive integer. Successful run/step first returns `{"ok":true,"ready":true}`, then accepts exactly N streamed input rows. It returns N output rows followed by an `ok` JSON status containing the row count; steps also report cumulative `session_rows`. Rejections return `{"ok":false,"code":...,"error":...}`. Disconnecting a batch cancels it; a failed upload does not advance a session. Explicit close reclaims a session. Complete files can be streamed in one operation or split across steps of the same session without resetting it.

## How hidden tests replay the core

Hidden tests simulate your core alone, open loop, on the same 25 ns row grid. Before the first row every core input is 0. In each row the functional inputs are applied at the row start and every `sram<k>_rdata` input 1 ns later, with the read data the SRAM returned in the black box during that row: the read-data fields of the probe output row with the same index (`x` where the probe reports `x`). Every core output (the functional outputs and the SRAM request outputs, in core port order) is sampled 25 ns after the row start and compared with the reference under the same `x` rule as above. A probe run therefore gives a complete test of a core: test input row k is input row k followed by the read-data fields of output row k (in core input order), and the expected row k is output row k without the read-data fields.
