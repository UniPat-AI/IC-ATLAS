# Observe the circuit

## What the probe runs and what you submit

The probe runs a black box made of a core and 17 SRAMs. You submit only the core, as top module `dut`; the SRAMs are not part of the submission. The black box has only the functional inputs `clk`, `rst`, `input0`, `input1`, `input2` and `input3`. Every SRAM interface signal is observable: the requests the core drives into each SRAM and the read data each SRAM returns to the core.

`probe info` returns the machine-readable interface: `ports` is the probe row layout (inputs: the functional inputs; outputs: the functional outputs followed by every SRAM pin), `submission` is the exact ordered interface of the core you submit (`top`, `ports` with names, directions and widths, `input_bits`, `output_bits`), and `srams` lists each SRAM with its model, parameters and pins. `ports info` prints the same interface.

## Core interface (the submission)

Port order: `clk`, `rst`, `input0` … `input3`, `output0` … `output8`, then the pins of SRAM 0, then the pins of SRAM 1 … SRAM 16, each SRAM in the order listed below.

| Port | Direction | Width | Function |
| --- | --- | --- | --- |
| clk | input | 1 | Accelerator clock. |
| rst | input | 1 | Reset. |
| input0 | input | 1 | Weight-memory response valid. |
| input1 | input | 112 | 112-bit instruction word returned by the external instruction memory. |
| input2 | input | 128 | 128-bit data returned by host memory. |
| input3 | input | 512 | 512-bit weight-memory response payload. |
| output0 | output | 128 | 128-bit host-memory write payload. |
| output1 | output | 1 | Host-memory read request. |
| output2 | output | 1 | Host-memory write enable. |
| output3 | output | 40 | Address for the weight-memory read request. |
| output4 | output | 1 | Weight-memory read request. |
| output5 | output | 12 | Instruction-memory read address. |
| output6 | output | 1 | Program halt indication. |
| output7 | output | 64 | Host-memory write address. |
| output8 | output | 64 | Host-memory read address. |
| `sram0_we0` | output | 1 | SRAM 0, port 0: write enable. |
| `sram0_we1` | output | 1 | SRAM 0, port 1: write enable. |
| `sram0_waddr0` | output | 12 | SRAM 0, port 0: write word address. |
| `sram0_waddr1` | output | 12 | SRAM 0, port 1: write word address. |
| `sram0_raddr0` | output | 12 | SRAM 0, port 0: read word address. |
| `sram0_raddr1` | output | 12 | SRAM 0, port 1: read word address. |
| `sram0_wdata0` | output | 128 | SRAM 0, port 0: write-data word. |
| `sram0_wdata1` | output | 128 | SRAM 0, port 1: write-data word. |
| `sram0_rdata0` | input | 128 | SRAM 0, port 0: read-data word returned to the core. |
| `sram0_rdata1` | input | 128 | SRAM 0, port 1: read-data word returned to the core. |
| `sram1_we` | output | 1 | SRAM 1: write enable. |
| `sram1_waddr` | output | 16 | SRAM 1: write word address. |
| `sram1_raddr0` | output | 16 | SRAM 1, port 0: read word address. |
| `sram1_raddr1` | output | 16 | SRAM 1, port 1: read word address. |
| `sram1_wdata` | output | 32 | SRAM 1: write-data word. |
| `sram1_rdata0` | input | 32 | SRAM 1, port 0: read-data word returned to the core. |
| `sram1_rdata1` | input | 32 | SRAM 1, port 1: read-data word returned to the core. |
| `sram2_we` | output | 1 | SRAM 2: write enable. |
| `sram2_waddr` | output | 16 | SRAM 2: write word address. |
| `sram2_raddr0` | output | 16 | SRAM 2, port 0: read word address. |
| `sram2_raddr1` | output | 16 | SRAM 2, port 1: read word address. |
| `sram2_wdata` | output | 32 | SRAM 2: write-data word. |
| `sram2_rdata0` | input | 32 | SRAM 2, port 0: read-data word returned to the core. |
| `sram2_rdata1` | input | 32 | SRAM 2, port 1: read-data word returned to the core. |
| `sram3_we` | output | 1 | SRAM 3: write enable. |
| `sram3_waddr` | output | 16 | SRAM 3: write word address. |
| `sram3_raddr0` | output | 16 | SRAM 3, port 0: read word address. |
| `sram3_raddr1` | output | 16 | SRAM 3, port 1: read word address. |
| `sram3_wdata` | output | 32 | SRAM 3: write-data word. |
| `sram3_rdata0` | input | 32 | SRAM 3, port 0: read-data word returned to the core. |
| `sram3_rdata1` | input | 32 | SRAM 3, port 1: read-data word returned to the core. |
| `sram4_we` | output | 1 | SRAM 4: write enable. |
| `sram4_waddr` | output | 16 | SRAM 4: write word address. |
| `sram4_raddr0` | output | 16 | SRAM 4, port 0: read word address. |
| `sram4_raddr1` | output | 16 | SRAM 4, port 1: read word address. |
| `sram4_wdata` | output | 32 | SRAM 4: write-data word. |
| `sram4_rdata0` | input | 32 | SRAM 4, port 0: read-data word returned to the core. |
| `sram4_rdata1` | input | 32 | SRAM 4, port 1: read-data word returned to the core. |
| `sram5_we` | output | 1 | SRAM 5: write enable. |
| `sram5_waddr` | output | 16 | SRAM 5: write word address. |
| `sram5_raddr0` | output | 16 | SRAM 5, port 0: read word address. |
| `sram5_raddr1` | output | 16 | SRAM 5, port 1: read word address. |
| `sram5_wdata` | output | 32 | SRAM 5: write-data word. |
| `sram5_rdata0` | input | 32 | SRAM 5, port 0: read-data word returned to the core. |
| `sram5_rdata1` | input | 32 | SRAM 5, port 1: read-data word returned to the core. |
| `sram6_we` | output | 1 | SRAM 6: write enable. |
| `sram6_waddr` | output | 16 | SRAM 6: write word address. |
| `sram6_raddr0` | output | 16 | SRAM 6, port 0: read word address. |
| `sram6_raddr1` | output | 16 | SRAM 6, port 1: read word address. |
| `sram6_wdata` | output | 32 | SRAM 6: write-data word. |
| `sram6_rdata0` | input | 32 | SRAM 6, port 0: read-data word returned to the core. |
| `sram6_rdata1` | input | 32 | SRAM 6, port 1: read-data word returned to the core. |
| `sram7_we` | output | 1 | SRAM 7: write enable. |
| `sram7_waddr` | output | 16 | SRAM 7: write word address. |
| `sram7_raddr0` | output | 16 | SRAM 7, port 0: read word address. |
| `sram7_raddr1` | output | 16 | SRAM 7, port 1: read word address. |
| `sram7_wdata` | output | 32 | SRAM 7: write-data word. |
| `sram7_rdata0` | input | 32 | SRAM 7, port 0: read-data word returned to the core. |
| `sram7_rdata1` | input | 32 | SRAM 7, port 1: read-data word returned to the core. |
| `sram8_we` | output | 1 | SRAM 8: write enable. |
| `sram8_waddr` | output | 16 | SRAM 8: write word address. |
| `sram8_raddr0` | output | 16 | SRAM 8, port 0: read word address. |
| `sram8_raddr1` | output | 16 | SRAM 8, port 1: read word address. |
| `sram8_wdata` | output | 32 | SRAM 8: write-data word. |
| `sram8_rdata0` | input | 32 | SRAM 8, port 0: read-data word returned to the core. |
| `sram8_rdata1` | input | 32 | SRAM 8, port 1: read-data word returned to the core. |
| `sram9_we` | output | 1 | SRAM 9: write enable. |
| `sram9_waddr` | output | 16 | SRAM 9: write word address. |
| `sram9_raddr0` | output | 16 | SRAM 9, port 0: read word address. |
| `sram9_raddr1` | output | 16 | SRAM 9, port 1: read word address. |
| `sram9_wdata` | output | 32 | SRAM 9: write-data word. |
| `sram9_rdata0` | input | 32 | SRAM 9, port 0: read-data word returned to the core. |
| `sram9_rdata1` | input | 32 | SRAM 9, port 1: read-data word returned to the core. |
| `sram10_we` | output | 1 | SRAM 10: write enable. |
| `sram10_waddr` | output | 16 | SRAM 10: write word address. |
| `sram10_raddr0` | output | 16 | SRAM 10, port 0: read word address. |
| `sram10_raddr1` | output | 16 | SRAM 10, port 1: read word address. |
| `sram10_wdata` | output | 32 | SRAM 10: write-data word. |
| `sram10_rdata0` | input | 32 | SRAM 10, port 0: read-data word returned to the core. |
| `sram10_rdata1` | input | 32 | SRAM 10, port 1: read-data word returned to the core. |
| `sram11_we` | output | 1 | SRAM 11: write enable. |
| `sram11_waddr` | output | 16 | SRAM 11: write word address. |
| `sram11_raddr0` | output | 16 | SRAM 11, port 0: read word address. |
| `sram11_raddr1` | output | 16 | SRAM 11, port 1: read word address. |
| `sram11_wdata` | output | 32 | SRAM 11: write-data word. |
| `sram11_rdata0` | input | 32 | SRAM 11, port 0: read-data word returned to the core. |
| `sram11_rdata1` | input | 32 | SRAM 11, port 1: read-data word returned to the core. |
| `sram12_we` | output | 1 | SRAM 12: write enable. |
| `sram12_waddr` | output | 16 | SRAM 12: write word address. |
| `sram12_raddr0` | output | 16 | SRAM 12, port 0: read word address. |
| `sram12_raddr1` | output | 16 | SRAM 12, port 1: read word address. |
| `sram12_wdata` | output | 32 | SRAM 12: write-data word. |
| `sram12_rdata0` | input | 32 | SRAM 12, port 0: read-data word returned to the core. |
| `sram12_rdata1` | input | 32 | SRAM 12, port 1: read-data word returned to the core. |
| `sram13_we` | output | 1 | SRAM 13: write enable. |
| `sram13_waddr` | output | 16 | SRAM 13: write word address. |
| `sram13_raddr0` | output | 16 | SRAM 13, port 0: read word address. |
| `sram13_raddr1` | output | 16 | SRAM 13, port 1: read word address. |
| `sram13_wdata` | output | 32 | SRAM 13: write-data word. |
| `sram13_rdata0` | input | 32 | SRAM 13, port 0: read-data word returned to the core. |
| `sram13_rdata1` | input | 32 | SRAM 13, port 1: read-data word returned to the core. |
| `sram14_we` | output | 1 | SRAM 14: write enable. |
| `sram14_waddr` | output | 16 | SRAM 14: write word address. |
| `sram14_raddr0` | output | 16 | SRAM 14, port 0: read word address. |
| `sram14_raddr1` | output | 16 | SRAM 14, port 1: read word address. |
| `sram14_wdata` | output | 32 | SRAM 14: write-data word. |
| `sram14_rdata0` | input | 32 | SRAM 14, port 0: read-data word returned to the core. |
| `sram14_rdata1` | input | 32 | SRAM 14, port 1: read-data word returned to the core. |
| `sram15_we` | output | 1 | SRAM 15: write enable. |
| `sram15_waddr` | output | 16 | SRAM 15: write word address. |
| `sram15_raddr0` | output | 16 | SRAM 15, port 0: read word address. |
| `sram15_raddr1` | output | 16 | SRAM 15, port 1: read word address. |
| `sram15_wdata` | output | 32 | SRAM 15: write-data word. |
| `sram15_rdata0` | input | 32 | SRAM 15, port 0: read-data word returned to the core. |
| `sram15_rdata1` | input | 32 | SRAM 15, port 1: read-data word returned to the core. |
| `sram16_we` | output | 1 | SRAM 16: write enable. |
| `sram16_waddr` | output | 16 | SRAM 16: write word address. |
| `sram16_raddr0` | output | 16 | SRAM 16, port 0: read word address. |
| `sram16_raddr1` | output | 16 | SRAM 16, port 1: read word address. |
| `sram16_wdata` | output | 32 | SRAM 16: write-data word. |
| `sram16_rdata0` | input | 32 | SRAM 16, port 0: read-data word returned to the core. |
| `sram16_rdata1` | input | 32 | SRAM 16, port 1: read-data word returned to the core. |

SRAM 0 pins, in order:

| Pin | Direction at the core | Width | Meaning |
| --- | --- | --- | --- |
| `sram0_we0` | output | 1 | write enable, write port 0 |
| `sram0_we1` | output | 1 | write enable, write port 1 |
| `sram0_waddr0` | output | 12 | write address, write port 0 |
| `sram0_waddr1` | output | 12 | write address, write port 1 |
| `sram0_raddr0` | output | 12 | read address, read port 0 |
| `sram0_raddr1` | output | 12 | read address, read port 1 |
| `sram0_wdata0` | output | 128 | write data, write port 0 |
| `sram0_wdata1` | output | 128 | write data, write port 1 |
| `sram0_rdata0` | input | 128 | read data of read port 0, returned by the SRAM |
| `sram0_rdata1` | input | 128 | read data of read port 1, returned by the SRAM |

SRAM k pins (k = 1 … 16), in order:

| Pin | Direction at the core | Width | Meaning |
| --- | --- | --- | --- |
| `sram<k>_we` | output | 1 | write enable |
| `sram<k>_waddr` | output | 16 | write address |
| `sram<k>_raddr0` | output | 16 | read address, read port 0 |
| `sram<k>_raddr1` | output | 16 | read address, read port 1 |
| `sram<k>_wdata` | output | 32 | write data |
| `sram<k>_rdata0` | input | 32 | read data of read port 0, returned by the SRAM |
| `sram<k>_rdata1` | input | 32 | read data of read port 1, returned by the SRAM |

The core has 40 inputs (2035 bits) and 97 outputs (1914 bits).

## The SRAMs

All SRAMs are clocked by `clk`.

| SRAM | Model | `WORDS` | `ABITS` | `WIDTH` | `INIT_ZERO` | Initial contents |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `sram_2r2w` | 4096 | 12 | 128 | 1 | every word 0 |
| 1 … 16 | `sram_2r1w` | 65536 | 16 | 32 | 1 | every word 0 |

Behavior rules for `sram_2r2w`:

> RAM with two combinational read ports and two write ports, all on one clock (no read register, no read enable).
> Reads: rdata0 is word raddr0 and rdata1 is word raddr1 of the current contents at all times. A read port follows its address and the addressed word immediately, with no clock and no latency.
> Writes: at a rising edge of clk, word waddr0 takes wdata0 if we0 = 1 and word waddr1 takes wdata1 if we1 = 1. If both ports write the same word at the same edge, the word takes wdata1. There is no write mask. A write needs we = 1 (0 or x writes nothing) and an address without x/z bits (otherwise nothing is written).
> A word written at an edge reads its old value before the edge and the new value after it.
> Addresses at or above WORDS read x and ignore writes. Contents start at 0 when INIT_ZERO = 1, otherwise unknown (x). There is no reset pin.

Behavior rules for `sram_2r1w`:

> RAM with two combinational read ports and one write port on one clock (no read register, no read enable).
> Reads: rdata0 is word raddr0 and rdata1 is word raddr1 of the current contents at all times. A read port follows its address and the addressed word immediately, with no clock and no latency.
> Write: at a rising edge of clk, word waddr takes wdata if we = 1. There is no write mask. A write needs we = 1 (0 or x writes nothing) and an address without x/z bits (otherwise nothing is written).
> A word written at an edge reads its old value before the edge and the new value after it.
> Addresses at or above WORDS read x and ignore writes. Contents start at 0 when INIT_ZERO = 1, otherwise unknown (x). There is no reset pin.

Every address of these SRAMs is in range (`WORDS` = 2^`ABITS`). An unknown read address reads `x`.

The SRAM model types are `sram_2r2w` and `sram_2r1w`. The reference black box consists of `dut` plus the 17 SRAM instances with the parameters above; its ports are the functional ports and the SRAM pins are internal nets named as in the core. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

## Operations, encoding and sampling

Rows are ASCII with a final LF. An input row has 755 characters and an output row has 3194, each from `01xz`. An input row concatenates the functional inputs `clk`, `rst`, `input0`, `input1`, `input2`, `input3`; an output row concatenates `output0` … `output8` and then every SRAM pin in the core port order above (requests and read data). Ports are packed in the order of `ports` returned by `probe info`, filtered by direction, most significant bit first within each port. Integers are unsigned; full-width `0b` strings can also contain x/z. The `ports` Python module provides `pack(values, direction)`, `unpack(row, direction)` and `validate_row(row, direction)`, plus JSONL encode/decode operations through its command line.

All input pins initially have value 0. A new model waits 1 ns; input row k is applied at `1+25*k` ns and output is sampled at `26+25*k` ns. Precision is 1 ps. Stateful steps continue the same row index and simulation time. A rising edge of `clk` happens when a row changes `clk` from 0 to 1; the SRAMs and the core update on that edge.

Some data fields are reported as `x` when their qualifier is a known 0 in the same output row; qualifier values 1, x or z leave the data reported. `output0` and `output7` are `x` when `output2` is 0; `output8` is `x` when `output1` is 0; `output3` is `x` when `output4` is 0. For every SRAM write port, `waddr` and `wdata` are `x` when that port's `we` is 0 (`sram0_waddr0`/`sram0_wdata0` with `sram0_we0`, `sram0_waddr1`/`sram0_wdata1` with `sram0_we1`, `sram<k>_waddr`/`sram<k>_wdata` with `sram<k>_we`). These bits are unscored. Qualifiers, read addresses, read data and every other output bit are always reported as simulated. A reference x output bit is not compared by the verifier; candidate x/z at a reference-defined bit fails.

`probe info` is a complete request. `probe run FILE [-o OUTPUT] [--vcd WAVE]` streams a complete file through a fresh chip. `probe open` returns an opaque token. `probe step TOKEN FILE [-o OUTPUT] [--vcd WAVE]` applies more rows to that chip. `probe sessions` lists open chips; `probe close TOKEN` closes and cancels that chip, including a busy step; `probe close-all` closes all sessions. `probe cancel` cancels a running batch. Closing then opening creates a fresh chip. No operation applies an implicit reset. Output files are replaced only after successful completion. If an operation fails after returning rows, an explicit output target is preserved and those returned rows are saved as `OUTPUT.partial`. VCD is generated from the same returned rows and shows only the row fields under `dut`: the functional ports and every SRAM pin, with the masked bits as `x`.

Exactly one chip can be alive at a time; a batch and an open session share that slot. Info, list, close and cancel remain available while another operation runs. A busy request is rejected without advancing a chip. Sessions have no idle or absolute lifetime limit. There are no cumulative file, sample, query, log, operation, replay, upload or transport idle limits. The overall task limit and deployed memory/disk allocations still apply. Each JSON control request, including its LF, must be at most 16777216 bytes; the row data following it is a separate stream. Invalid requests are rejected before changing an existing chip. A native execution or cleanup failure is reported as an infrastructure failure.

The Unix socket accepts one LF-terminated JSON control object per connection. Metadata requests use `{"op":"info"}`, `{"op":"open"}`, `{"op":"sessions"}`, `{"op":"close-all"}` or `{"op":"cancel"}`. Close uses `{"op":"close","session":"TOKEN"}`. Batch uses `{"op":"run","rows":N}`; step uses `{"op":"step","session":"TOKEN","rows":N}`. N is a positive integer. Successful run/step first returns `{"ok":true,"ready":true}`, then accepts exactly N streamed input rows. It returns N output rows followed by an `ok` JSON status containing the row count; steps also report cumulative `session_rows`. Rejections return `{"ok":false,"code":...,"error":...}`. Disconnecting a batch cancels it; a failed upload does not advance a session. Explicit close reclaims a session. Complete files can be streamed in one operation or split across steps of the same session without resetting it.

A setup sequence can be applied with `probe step` on an open chip, with its returned observations saved separately. Further steps continue that same chip and simulation time. All returned cold-state observations remain real reference outputs; no implicit reset or output masking depends on whether a request is first.

## How hidden tests replay the core

Hidden tests simulate your core alone, open loop, on the same 25 ns row grid. A hidden case starts with one setup row (applied at 1 ns and not sampled), followed by its scored rows. Before the first row every core input is 0. In each row the functional inputs are applied at the row start and every `sram<k>_rdata*` input 1 ns later, with the read data the SRAM returned in the black box during that row: the read-data fields of the probe output row with the same index (`x` where the probe reports `x`). Every core output (the functional outputs and the SRAM request outputs, in core port order) is sampled 25 ns after the row start and compared with the reference under the same `x` rule as above. A probe run therefore gives a complete test of a core: test input row k is input row k followed by the read-data fields of output row k (in core input order), and the expected row k is output row k without the read-data fields.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
