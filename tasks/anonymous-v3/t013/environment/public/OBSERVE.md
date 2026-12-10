# Observe the circuit

## What the probe shows and what you submit

The observed circuit is a core connected to one SRAM, SRAM 0. The probe simulates the whole circuit. Its inputs are the functional inputs only; its outputs are the functional outputs plus every pin between the core and SRAM 0, including the SRAM read data. You submit the core only: top module `dut` with the interface below. SRAM 0 is not part of the submission. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

## Submission interface (`dut`)

`probe info` returns this interface, in this order, as `submission_ports`.

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| `clk` | input | 1 | Compute clock. |
| `rst` | input | 1 | Reset. |
| `input0` | input | 384 | Bias input vector: 16 signed 24-bit lanes. |
| `input1` | input | 1 | Downstream ready to accept the result vector. |
| `input2` | input | 381 | Packed operation-control input. |
| `input3` | input | 128 | Activation/input vector: 16 signed 8-bit lanes. |
| `input4` | input | 1 | Bias-vector valid. |
| `input5` | input | 1 | Weight-vector valid. |
| `input6` | input | 1 | Activation/input-vector valid. |
| `input7` | input | 128 | Weight input vector: 16 signed 8-bit lanes. |
| `output0` | output | 128 | Result vector: 16 quantized 8-bit lanes. |
| `output1` | output | 1 | Ready to accept a weight vector. |
| `output2` | output | 1 | Computation in progress. |
| `output3` | output | 1 | Ready to accept a bias vector. |
| `output4` | output | 1 | Ready to accept an activation/input vector. |
| `output5` | output | 1 | Result-vector valid. |
| `sram0_we` | output | 1 | SRAM 0: write enable. |
| `sram0_re` | output | 1 | SRAM 0: read enable. |
| `sram0_waddr` | output | 4 | SRAM 0: write word address. |
| `sram0_raddr` | output | 4 | SRAM 0: read word address. |
| `sram0_wdata` | output | 416 | SRAM 0: write-data word. |
| `sram0_rdata` | input | 416 | SRAM 0: read-data word returned to the core. |

## SRAM 0

Model `sram_1r1w` with parameters WORDS = 16, ABITS = 4, WIDTH = 416, BYTE = 8, MBITS = 52, INIT_ZERO = 0 and RDATA_RST = 0: 16 words of 416 bits, 4 address bits, 52 byte-mask bits.

| Pin of `sram_1r1w` | Connected to | Width |
| --- | --- | ---: |
| `clk` | `clk` | 1 |
| `rst_n` | `rst` (the circuit reset, active low) | 1 |
| `we` | `sram0_we` | 1 |
| `re` | `sram0_re` | 1 |
| `waddr` | `sram0_waddr` | 4 |
| `raddr` | `sram0_raddr` | 4 |
| `wdata` | `sram0_wdata` | 416 |
| `wmask` | all ones; not a core port | 52 |
| `rdata` | `sram0_rdata` | 416 |

- Every 4-bit address is in range, so the out-of-range rule below never applies to SRAM 0.
- Contents start unknown (`x`), and `sram0_rdata` starts unknown. While `rst` is 0 the held read address is 0; reset does not change the contents or `sram0_rdata`.
- The byte mask is tied to all ones, so a write replaces the whole word.

Exact behavior rules for `sram_1r1w`:

```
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
```

## Probe rows

An input row carries the circuit inputs; an output row carries the circuit outputs: the functional outputs, the SRAM 0 request pins driven by the core, and `sram0_rdata` driven by SRAM 0. `probe info` returns this layout as `ports`.

| Port | Row | Width | First character |
| --- | --- | ---: | ---: |
| `clk` | input | 1 | 0 |
| `rst` | input | 1 | 1 |
| `input0` | input | 384 | 2 |
| `input1` | input | 1 | 386 |
| `input2` | input | 381 | 387 |
| `input3` | input | 128 | 768 |
| `input4` | input | 1 | 896 |
| `input5` | input | 1 | 897 |
| `input6` | input | 1 | 898 |
| `input7` | input | 128 | 899 |
| `output0` | output | 128 | 0 |
| `output1` | output | 1 | 128 |
| `output2` | output | 1 | 129 |
| `output3` | output | 1 | 130 |
| `output4` | output | 1 | 131 |
| `output5` | output | 1 | 132 |
| `sram0_we` | output | 1 | 133 |
| `sram0_re` | output | 1 | 134 |
| `sram0_waddr` | output | 4 | 135 |
| `sram0_raddr` | output | 4 | 139 |
| `sram0_wdata` | output | 416 | 143 |
| `sram0_rdata` | output | 416 | 559 |

## Operations, encoding and sampling

Observe the reference through `probe`. `probe info` returns the probe row layout as `ports` (directions are the row directions), the interface you submit as `submission_ports`, and SRAM 0 as `srams`.

Filter `ports` by direction for packed input/output rows.

Rows are ASCII with a final LF. An input row has 1027 characters and an output row has 975, each from `01xz`. Concatenate ports in the order of `ports` returned by `probe info`, filtered by direction, most significant bit first within each port. Integers are unsigned; full-width `0b` strings can also contain x/z. The `ports` Python module provides `pack(values, direction)`, `unpack(row, direction)` and `validate_row(row, direction)`, plus JSONL encode/decode operations through its command line.

All input pins initially have value 0. A new model waits 1 ns; input row k is applied at `1+25*k` ns and output is sampled at `26+25*k` ns. All input pins are assigned together in the active region of each row application. Precision is 1 ps. Stateful steps continue the same row index and simulation time. SRAM 0 acts at rising edges of `clk`, which occur at the start of rows with `clk` = 1: the output sample of the previous row (`clk` = 0) shows the request it takes at that edge, and `sram0_rdata` changes at that edge. A reference x output bit is not compared by the verifier; candidate x/z at a reference-defined bit fails.

`probe info` is a complete request. `probe run FILE [-o OUTPUT] [--vcd WAVE]` streams a complete file through a fresh chip. `probe open` returns an opaque token. `probe step TOKEN FILE [-o OUTPUT] [--vcd WAVE]` applies more rows to that chip. `probe sessions` lists open chips; `probe close TOKEN` closes and cancels that chip, including a busy step; `probe close-all` closes all sessions. `probe cancel` cancels a running batch. Closing then opening creates a fresh chip. No operation applies an implicit reset. Output files are replaced only after successful completion. If an operation fails after returning rows, an explicit output target is preserved and those returned rows are saved as `OUTPUT.partial`. VCD is generated from the same returned rows and shows the probe row ports (the circuit pins listed above) under `dut`.

Exactly one chip can be alive at a time; a batch and an open session share that slot. Info, list, close and cancel remain available while another operation runs. A busy request is rejected without advancing a chip. Sessions have no idle or absolute lifetime limit. There are no cumulative file, sample, query, log, operation, replay, upload or transport idle limits. The overall task limit and deployed memory/disk allocations still apply. Each JSON control request, including its LF, must be at most 16777216 bytes; the row data following it is a separate stream. Invalid requests are rejected before changing an existing chip. A native execution or cleanup failure is reported as an infrastructure failure.

The Unix socket accepts one LF-terminated JSON control object per connection. Metadata requests use `{"op":"info"}`, `{"op":"open"}`, `{"op":"sessions"}`, `{"op":"close-all"}` or `{"op":"cancel"}`. Close uses `{"op":"close","session":"TOKEN"}`. Batch uses `{"op":"run","rows":N}`; step uses `{"op":"step","session":"TOKEN","rows":N}`. N is a positive integer. Successful run/step first returns `{"ok":true,"ready":true}`, then accepts exactly N streamed input rows. It returns N output rows followed by an `ok` JSON status containing the row count; steps also report cumulative `session_rows`. Rejections return `{"ok":false,"code":...,"error":...}`. Disconnecting a batch cancels it; a failed upload does not advance a session. Explicit close reclaims a session. Complete files can be streamed in one operation or split across steps of the same session without resetting it.

A setup sequence can be applied with `probe step` on an open chip, with its returned observations saved separately. Further steps continue that same chip and simulation time. All returned cold-state observations remain real reference outputs; no implicit reset or output masking depends on whether a request is first.

## Output qualification

Each item below names output bits and a qualifier that is evaluated on the reference outputs of the same sample with four-state Verilog operators. At a sample where the qualifier is known `0`, those bits are not compared and `probe run` reports them as `x`. Qualifiers 1, x and z leave the data unchanged. Qualifier outputs are compared at every sample.

- `output0` is not compared at samples where `output5` is known `0`; `probe run` outputs `x` in these positions.
- `sram0_waddr` and `sram0_wdata` are not compared at samples where `sram0_we` is known `0`; `probe run` outputs `x` in these positions.
- `sram0_raddr` is not compared at samples where `sram0_re` is known `0`; `probe run` outputs `x` in these positions.

## How the hidden tests replay the core

The verifier replays your `dut` alone, without SRAM 0. A hidden test row carries the circuit inputs (1027 characters, laid out as a probe input row) followed by the recorded `sram0_rdata` of the reference (416 characters). Row k applies the circuit inputs at `1+25*k` ns and `sram0_rdata` 1 ns later, at `2+25*k` ns. Every `dut` output (`output0`–`output5`, `sram0_we`, `sram0_re`, `sram0_waddr`, `sram0_raddr`, `sram0_wdata`) is sampled at `26+25*k` ns and compared with the reference under the output qualification above. A probe run therefore gives a core test directly: the stimulus row is the probe input row followed by the last 416 characters of the matching probe output row, and the expected row is the first 559 characters of that output row.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
