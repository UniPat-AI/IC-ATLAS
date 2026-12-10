# Observe the circuit

## What the probe runs and what you submit

The probe runs a black box made of a core and four SRAMs. You submit only the core, as top module `dut`; the four SRAMs are not part of the submission. The black box has only the functional inputs `clk`, `rst`, `input0` and `input1`. Every SRAM interface signal is observable: the request signals the core drives into each SRAM and the read data each SRAM returns to the core.

`probe info` returns the machine-readable interface: `ports` is the interface of the core you submit, `observed_ports` the pins of the black box, `srams` the SRAM parameters, and `input_fields`/`output_fields` the row serialization order. One live model is available.

## Core interface (the submission)

Inputs:

| Port | Width | Function |
| --- | --- | --- |
| clk | 1 | Decoder clock. |
| rst | 1 | Reset. |
| input0 | 8 | Received codeword byte. |
| input1 | 1 | Input-byte clock enable/valid strobe. |
| sram0_rdata | 8 | SRAM 0: read-data word returned to the core. |
| sram1_rdata | 8 | SRAM 1: read-data word returned to the core. |
| sram2_rdata | 8 | SRAM 2: read-data word returned to the core. |
| sram3_rdata | 8 | SRAM 3: read-data word returned to the core. |

Outputs:

| Port | Width | Function |
| --- | --- | --- |
| output0 | 8 | Decoded output byte. |
| output1 | 1 | Output-byte clock-enable strobe. |
| output2 | 1 | Decoded output-block valid indication. |
| sram0_we | 1 | SRAM 0: write enable. |
| sram0_waddr | 8 | SRAM 0: write word address. |
| sram0_wdata | 8 | SRAM 0: write-data word. |
| sram0_re | 1 | SRAM 0: read enable. |
| sram0_raddr | 8 | SRAM 0: read word address. |
| sram1_we | 1 | SRAM 1: write enable. |
| sram1_waddr | 8 | SRAM 1: write word address. |
| sram1_wdata | 8 | SRAM 1: write-data word. |
| sram1_re | 1 | SRAM 1: read enable. |
| sram1_raddr | 8 | SRAM 1: read word address. |
| sram2_we | 1 | SRAM 2: write enable. |
| sram2_waddr | 8 | SRAM 2: write word address. |
| sram2_wdata | 8 | SRAM 2: write-data word. |
| sram2_re | 1 | SRAM 2: read enable. |
| sram2_raddr | 8 | SRAM 2: read word address. |
| sram3_we | 1 | SRAM 3: write enable. |
| sram3_waddr | 8 | SRAM 3: write word address. |
| sram3_wdata | 8 | SRAM 3: write-data word. |
| sram3_re | 1 | SRAM 3: read enable. |
| sram3_raddr | 8 | SRAM 3: read word address. |

## The SRAMs

SRAM k (k = 0..3) is connected to the core through six pins; all four SRAMs are clocked by `clk`.

| Pin | Width | Direction at the core | Meaning |
| --- | --- | --- | --- |
| `sram<k>_we` | 1 | output | write enable |
| `sram<k>_waddr` | 8 | output | write address |
| `sram<k>_wdata` | 8 | output | write data |
| `sram<k>_re` | 1 | output | read enable |
| `sram<k>_raddr` | 8 | output | read address |
| `sram<k>_rdata` | 8 | input | read data, returned by the SRAM |

| SRAM | Words | Address bits | Data bits | Initial contents |
| --- | --- | --- | --- | --- |
| 0 | 205 | 8 | 8 | every word 0 |
| 1 | 205 | 8 | 8 | every word 0 |
| 2 | 188 | 8 | 8 | every word 0 |
| 3 | 188 | 8 | 8 | every word 0 |

Behavior rules, identical for all four SRAMs:

> Synchronous dual-port RAM: one write port and one read port on the same clock.
> At a rising clock edge: if we = 1, word waddr takes wdata; if re = 1, rdata takes word raddr (when re = 0, rdata keeps its value). A read of the word being written in the same edge returns the old word. Addresses at or above WORDS read X and ignore writes. Contents start at 0 when INIT_ZERO = 1, otherwise unknown; rdata starts unknown.

- Out-of-range addresses: a read of an address at or above the number of words (205 for SRAMs 0 and 1, 188 for SRAMs 2 and 3) returns `x` on every bit; a write to such an address is ignored.
- Initial state: every word of every SRAM is 0 (INIT_ZERO = 1). `sram<k>_rdata` is unknown (`x`) until the first read.

The SRAM model type is `sram_dp` (parameters `WORDS`, `ABITS`, `WIDTH`, `INIT_ZERO`). The reference black box consists of `dut` plus one `sram_dp` per SRAM with the parameters above. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

## Ports, operations and sampling

`probe info` returns the interface and limits. `probe list` returns the active run id; `probe cancel ID` cancels that run. These metadata and cancellation operations remain available during replay. `probe run STIM [-o TRACE] [--vcd FILE] [--decode]` runs a fresh model from time zero. `STIM=-` reads standard input; without `-o`, the trace goes to standard output. State ends with the run.

Each LF-terminated stimulus row has three space-separated fields, in this exact order:

```
rst input1 input0
```

The first two fields are binary digits. The third is two hexadecimal digits.

Row k begins at 10k ns: drive `clk=0` and the three fields. At offset 4 ns sample the twenty fields marked `_pre` below. At offset 5 ns drive `clk=1`; the core and the SRAMs update on this edge. At offset 9 ns sample `output0`, `output1`, `output2`, the twenty fields marked `_post` and the four `sram<k>_rdata` fields. At offset 10 ns read the next row; EOF causes no further pin update. Before the first row, `clk`, `rst`, `input1` and `input0` are zero. These are replay operations.

Each trace row has 47 binary fields in this exact order:

| Field | Width | Sample offset (ns) |
| --- | --- | --- |
| output0 | 8 | 9 |
| output1 | 1 | 9 |
| output2 | 1 | 9 |
| sram0_raddr_pre | 8 | 4 |
| sram0_waddr_pre | 8 | 4 |
| sram0_wdata_pre | 8 | 4 |
| sram0_we_pre | 1 | 4 |
| sram0_re_pre | 1 | 4 |
| sram1_raddr_pre | 8 | 4 |
| sram1_waddr_pre | 8 | 4 |
| sram1_wdata_pre | 8 | 4 |
| sram1_we_pre | 1 | 4 |
| sram1_re_pre | 1 | 4 |
| sram2_raddr_pre | 8 | 4 |
| sram2_waddr_pre | 8 | 4 |
| sram2_wdata_pre | 8 | 4 |
| sram2_we_pre | 1 | 4 |
| sram2_re_pre | 1 | 4 |
| sram3_raddr_pre | 8 | 4 |
| sram3_waddr_pre | 8 | 4 |
| sram3_wdata_pre | 8 | 4 |
| sram3_we_pre | 1 | 4 |
| sram3_re_pre | 1 | 4 |
| sram0_raddr_post | 8 | 9 |
| sram0_waddr_post | 8 | 9 |
| sram0_wdata_post | 8 | 9 |
| sram0_we_post | 1 | 9 |
| sram0_re_post | 1 | 9 |
| sram1_raddr_post | 8 | 9 |
| sram1_waddr_post | 8 | 9 |
| sram1_wdata_post | 8 | 9 |
| sram1_we_post | 1 | 9 |
| sram1_re_post | 1 | 9 |
| sram2_raddr_post | 8 | 9 |
| sram2_waddr_post | 8 | 9 |
| sram2_wdata_post | 8 | 9 |
| sram2_we_post | 1 | 9 |
| sram2_re_post | 1 | 9 |
| sram3_raddr_post | 8 | 9 |
| sram3_waddr_post | 8 | 9 |
| sram3_wdata_post | 8 | 9 |
| sram3_we_post | 1 | 9 |
| sram3_re_post | 1 | 9 |
| sram0_rdata | 8 | 9 |
| sram1_rdata | 8 | 9 |
| sram2_rdata | 8 | 9 |
| sram3_rdata | 8 | 9 |

`output0` is reported as `x` in every row whose `output2` sample is 0. In every sample, `sram<k>_waddr` and `sram<k>_wdata` are reported as `x` unless `sram<k>_we` is 1 in that same sample, and `sram<k>_raddr` is reported as `x` unless `sram<k>_re` is 1 in that same sample. These bits are unscored. `output1`, `output2`, `we`, `re` and `rdata` are always reported as simulated, and so is `output0` whenever `output2` is not 0. Reference `x` bits are excluded from functional comparison. Other reference bits, including `z`, must match. Candidate `x`/`z` on reference `0`/`1` fails. `--decode` returns one JSON object per row, keyed by the field names above; known fields become integers and fields containing `x`/`z` remain strings.

## How hidden tests replay the core

The standard hidden traces simulate your core alone, open loop, on the same 10 ns row grid. Each test row drives `rst`, `input1` and `input0` at 0 ns and every `sram<k>_rdata` at 6 ns, 1 ns after the rising edge, with the read data the SRAM returned in the black box: the `sram<k>_rdata` fields of the probe trace row with the same index. Before 6 ns of the first row, the `sram<k>_rdata` inputs are `x`. The outputs are sampled exactly like the first 43 trace fields above: `output0`, `output1`, `output2` at 9 ns and every SRAM request field at 4 ns and 9 ns, with the same `x` rule. For these traces, a probe run gives the core test inputs and expected outputs: the test input row k is `rst input1 input0` of stimulus row k followed by `sram0_rdata sram1_rdata sram2_rdata sram3_rdata` of trace row k, and the expected row k is the first 43 fields of trace row k.

Hidden tests can also connect the submitted core to the fixed SRAM models and check the native port-only waveform. Reset responses may be sampled while `clk` is low, before the next rising edge. These samples use the same output-qualification rules; internal core state is neither forced nor read.

## Runs, files and the socket

A run accepts a nonempty stream of rows. There is no fixed cumulative input, row, output, VCD, log or query limit, and no replay, transfer, receive or idle deadline. Each JSON control request is limited to 16777216 bytes including its LF. Requests share one atomic model slot; another run returns `busy` while it is occupied. Input pauses preserve the same model and simulated time; EOF ends that batch, and the next batch starts a fresh model. Interrupting or closing a client cancels its model. A listed id also permits cancellation after a client fault. The slot becomes reusable only after that process is reaped. The overall task resources and deadline still apply. Output files are published after successful completion; a failed streamed transfer may leave a `.part` file. Malformed input exits 2; service faults exit 1.

The VCD preserves the native port events of the black box from that same run, with scope `dut` and the names of `observed_ports`: the functional ports and every SRAM interface signal. `output0` shows `x` while `output2` is 0, `sram<k>_waddr` and `sram<k>_wdata` show `x` while `sram<k>_we` is not 1, and `sram<k>_raddr` shows `x` while `sram<k>_re` is not 1. It contains no internal nodes. Its timestamps and end time are preserved; the ordinary trace-row samples remain at the offsets stated above; subcycle reset checks may additionally observe this same boundary waveform before the next rising edge.

`import chipstim` provides `encode_line(**values)`, `decode_line`, `iter_run`, `stream_file`, `run`, `run_file`, `iter_decode_trace`, `decode_trace`, `read_trace`, `info`, `list_runs` and `cancel`. `encode_line` requires exactly the three stimulus field names above: `rst` and `input1` are 0 or 1, `input0` is an integer 0–255. `run` accepts stimulus text, rows or dictionaries using those field names. `iter_run` accepts the same inputs lazily and yields trace rows while replay continues; close its iterator to cancel. `stream_file(STIM, TRACE, vcd=None, decode=False)` streams files and returns the row count. The CLI, `stream_file`, `iter_run` with a row iterator, and `iter_decode_trace` use bounded buffers. Text and list arguments are already held in the caller's memory. The convenience functions `run`, `run_file`, `read_trace` and `decode_trace` return lists, so their output memory grows with the returned data. VCD files stream to disk from the same run. Simulator diagnostics use a bounded 16777216-byte memory buffer, with no cumulative log limit.

```sh
probe info
```

The local socket protocol starts with an LF-terminated JSON object. `{"op":"run","rows":N,"vcd":false}` is followed by N stimulus rows; `rows:null` accepts rows until the client half-closes its sending side. The reply streams trace rows, then one JSON status with `ok`, `rows`, `vcd_bytes` and `id`; a successful VCD body follows for exactly `vcd_bytes` bytes. `{"op":"info"}`, `{"op":"list"}` and `{"op":"cancel","id":"..."}` use independent connections. A run may supply its own 1–128-character id using letters, digits, underscore, period or hyphen. Invalid controls are rejected without altering an existing run.
