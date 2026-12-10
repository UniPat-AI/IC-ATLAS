# Observe the circuit

## What the probe runs

The probe runs a fixed reference chip: the circuit to reconstruct, called the core, plus three synchronous SRAMs named `sram0`, `sram1` and `sram2`. You drive the core's functional inputs only. Every output row reports the core's functional outputs and every SRAM interface signal: the requests the core sends to each SRAM and the read data each SRAM returns.

Submit the core alone, as top module `dut`, without the SRAMs. Its interface is the functional ports plus, for each SRAM `k`, the request outputs `sram<k>_we`, `sram<k>_waddr`, `sram<k>_wdata`, `sram<k>_re`, `sram<k>_raddr` and the read-data input `sram<k>_rdata`. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

## Ports of `dut`

Inputs:

| Name | Width | Function |
| --- | --- | --- |
| `clk` | 1 | Sample-processing clock. |
| `rst` | 1 | Reset. |
| `input0` | 1 | Select forward (0) or inverse (1) transform for the input frame. |
| `input1` | 16 | Signed real component of an input complex sample. |
| `input2` | 16 | Signed imaginary component of an input complex sample. |
| `input3` | 1 | Input complex-sample valid. |
| `sram0_rdata` | 34 | SRAM 0: read-data word returned to the core. |
| `sram1_rdata` | 36 | SRAM 1: read-data word returned to the core. |
| `sram2_rdata` | 34 | SRAM 2: read-data word returned to the core. |

Outputs:

| Name | Width | Function |
| --- | --- | --- |
| `output0` | 1 | Output complex-sample valid. |
| `output1` | 1 | Forward/inverse mode associated with the output frame. |
| `output2` | 1 | Input-frame length error indication. |
| `output3` | 16 | Signed imaginary component of an output complex sample. |
| `output4` | 16 | Signed real component of an output complex sample. |
| `sram0_we` | 1 | SRAM 0: write enable. |
| `sram0_waddr` | 9 | SRAM 0: write word address. |
| `sram0_wdata` | 34 | SRAM 0: write-data word. |
| `sram0_re` | 1 | SRAM 0: read enable. |
| `sram0_raddr` | 9 | SRAM 0: read word address. |
| `sram1_we` | 1 | SRAM 1: write enable. |
| `sram1_waddr` | 8 | SRAM 1: write word address. |
| `sram1_wdata` | 36 | SRAM 1: write-data word. |
| `sram1_re` | 1 | SRAM 1: read enable. |
| `sram1_raddr` | 8 | SRAM 1: read word address. |
| `sram2_we` | 1 | SRAM 2: write enable. |
| `sram2_waddr` | 7 | SRAM 2: write word address. |
| `sram2_wdata` | 34 | SRAM 2: write-data word. |
| `sram2_re` | 1 | SRAM 2: read enable. |
| `sram2_raddr` | 7 | SRAM 2: read word address. |

Port order is free; names, directions and widths must match exactly. Vectors are `[width-1:0]`.

## SRAMs

Each SRAM is an instance of `sram_dp`, clocked by `clk`. The model and its parameters are fixed:

| SRAM | Words | Width | Address bits | Write port (from `dut`) | Read port | Instance parameters |
| --- | --- | --- | --- | --- | --- | --- |
| `sram0` | 512 | 34 | 9 | `sram0_we`, `sram0_waddr`, `sram0_wdata` | `sram0_re`, `sram0_raddr` to `sram0_rdata` | `WORDS=512, ABITS=9, WIDTH=34, INIT_ZERO=0` |
| `sram1` | 256 | 36 | 8 | `sram1_we`, `sram1_waddr`, `sram1_wdata` | `sram1_re`, `sram1_raddr` to `sram1_rdata` | `WORDS=256, ABITS=8, WIDTH=36, INIT_ZERO=0` |
| `sram2` | 128 | 34 | 7 | `sram2_we`, `sram2_waddr`, `sram2_wdata` | `sram2_re`, `sram2_raddr` to `sram2_rdata` | `WORDS=128, ABITS=7, WIDTH=34, INIT_ZERO=0` |

Behavior rules for `sram_dp`:

- Synchronous dual-port RAM: one write port and one read port on the same clock.
- At a rising clock edge: if `we = 1`, word `waddr` takes `wdata`; if `re = 1`, `rdata` takes word `raddr` (when `re = 0`, `rdata` keeps its value).
- A read of the word being written in the same edge returns the old word.
- Addresses at or above `WORDS` read X and ignore writes. Here `WORDS = 2^ABITS` for all three SRAMs, so every address value is in range.
- Contents start at 0 when `INIT_ZERO = 1`, otherwise unknown; `rdata` starts unknown. All three SRAMs use `INIT_ZERO = 0`: their contents and their `rdata` start unknown (X) in every probe run.

## Hidden tests

The hidden tests replay each case open loop on the submitted core; no SRAM model is simulated. For each row, the functional inputs are applied at 0 ns, `clk` rises at 5 ns, and every `sram<k>_rdata` is driven at 6 ns to the value the reference chip's SRAM `k` held after that edge (the value reported in field `39+k` below). Outputs are sampled at 4 ns and 9 ns and compared with fields 0 to 35 of the output row described below, bit by bit; bits printed `x` are not compared. Because the read data is replayed, a core that issues different reads or writes than the reference receives data that does not match its own requests.

## Row transport

Each input file begins with `#config C0=0`. Subsequent input rows have five single-space-separated fields, numbered from zero. Blank lines and lines beginning with `#` after the header are ignored. Fields are MSB first. Binary fields use `0` or `1`; hexadecimal fields use exactly four lowercase hexadecimal digits.

| Field | Port | Width | Encoding |
| --- | --- | --- | --- |
| 0 | `rst` | 1 | binary |
| 1 | `input0` | 1 | binary |
| 2 | `input1` | 16 | hexadecimal |
| 3 | `input2` | 16 | hexadecimal |
| 4 | `input3` | 1 | binary |

Row `k` starts at `t = 10*k ns`. The transport sets `clk=0` and applies the fields at `t`, sets `clk=1` at `t+5 ns`, and sets `clk=0` at `t+10 ns`. The next row starts at that same timestamp without an added evaluation. Resolution is 1 ps. No evaluation is appended after the final row's end. The SRAMs update at the rising edge, so `sram<k>_rdata` changes at `t+5 ns`.

Each output row has 42 single-space-separated fields, each one pin, vectors MSB first:

| Field | Sample offset (ns) | Pins, one per field in this order |
| --- | --- | --- |
| 0 | 9 | `output0` |
| 1 | 9 | `output1` |
| 2 | 9 | `output2` |
| 3 | 9 | `output3` |
| 4 | 9 | `output4` |
| 5 | 4 | `output2` |
| 6..10 | 4 | `sram0_raddr`, `sram0_waddr`, `sram0_wdata`, `sram0_we`, `sram0_re` |
| 11..15 | 4 | `sram1_raddr`, `sram1_waddr`, `sram1_wdata`, `sram1_we`, `sram1_re` |
| 16..20 | 4 | `sram2_raddr`, `sram2_waddr`, `sram2_wdata`, `sram2_we`, `sram2_re` |
| 21..25 | 9 | `sram0_raddr`, `sram0_waddr`, `sram0_wdata`, `sram0_we`, `sram0_re` |
| 26..30 | 9 | `sram1_raddr`, `sram1_waddr`, `sram1_wdata`, `sram1_we`, `sram1_re` |
| 31..35 | 9 | `sram2_raddr`, `sram2_waddr`, `sram2_wdata`, `sram2_we`, `sram2_re` |
| 36..38 | 4 | `sram0_rdata`, `sram1_rdata`, `sram2_rdata` |
| 39..41 | 9 | `sram0_rdata`, `sram1_rdata`, `sram2_rdata` |

All fields are emitted for every complete row. Fields 0 to 35 have exactly the layout of the hidden-test traces. In them, every reference bit that is not compared prints as `x`: `output1`, `output3` and `output4` (fields 1, 3 and 4) print `x` when `output0` (field 0) is 0; `sram<k>_waddr` and `sram<k>_wdata` print `x` unless `sram<k>_we` is 1 in the same sample, and `sram<k>_raddr` prints `x` unless `sram<k>_re` is 1 in the same sample; every other field prints the reference value, where `x` means the reference itself is unknown. Reference-known bits print as `0` or `1`, and a candidate `x` or `z` at a reference-known bit fails. Fields 36 to 41 report the SRAM read data as observed, unmasked; `x` means the SRAM output is unknown, for example a word that was never written.

### Commands and lifecycle

```sh
probe info
```

 `probe example` prints encoding syntax only. `probe info` reports current load and limits. `probe run FILE` starts a fresh reference instance; `-` reads stdin. `-o FILE` writes raw rows, `--decode` prints named fields, and `--vcd FILE` formats pin samples as a waveform. These operations run only the reference. The formatted waveform is an observation display, not a physical-cell power waveform.

`probe run` starts at time zero on a fresh instance. Disconnecting stops that run's process. `probe open` starts an independent persistent instance and prints its session token. `probe step TOKEN FILE` appends complete input rows to that instance; each file includes the same configuration header. `-` reads stdin and `-o FILE` writes raw output rows. A step executes each appended row once, keeping the same process and state between calls.

`probe read TOKEN` returns the latest complete output row as JSON without driving pins, advancing time, adding an evaluation, or extending the session's lifetime. Before the first step its status is `no_sample`, with `rows=0` and `time_ns=0`. After a step, `sample` contains the last 42-field output row, `rows` is the cumulative row count, `time_ns=10*rows`, and `sample_times_ns` gives the two sample positions of the last row.

`probe close TOKEN` releases one session after its process has exited. `probe sessions` lists the current task's tokens and progress, including a token lost when an experiment exits. `probe close_all` explicitly releases the current task's open session; it leaves batch runs alone. `probe cancel` explicitly stops the current batch or session and confirms process cleanup. A disconnected in-progress step closes its own session; an interrupted upload that has not executed rows can be recovered through `sessions`. Status, listing and close requests remain available while a model is running.

If process cleanup cannot be confirmed, the token remains listed with `state: cleanup_failed` and keeps the instance slot reserved. Repeated close requests report the cleanup failure; they cannot free the slot by treating an earlier failed close as complete. Further experiments require the service owner to resolve that cleanup failure.

Batch runs and open sessions share one chip instance. `open` reserves it until the session is explicitly closed or cancelled, including between steps; a batch reserves it through process cleanup. The capacity is fixed at one even if an environment setting requests more. Excess requests receive `busy` without waiting in the service. The batch client also fails immediately by default; `--wait SECONDS` explicitly enables bounded client retries. Wait for a batch to finish, or use `probe sessions` to recover a lost token and `probe close TOKEN` or `probe close_all` to release a session. An active session is never evicted to admit another request. There are no total file-size, row-count, sample-count, call-count, operation-duration, upload-duration, connected-idle, session-idle or absolute-session-lifetime limits. The whole task still has its declared time and resource budget. `info` reports the removed limits as JSON `null`, with `max_request_bytes=16777216` and `max_instances=1`.

A single JSON control line, including its terminating newline, is limited to 16 MiB. Each upload payload frame is also limited to 16 MiB. Larger files use consecutive frames on one connection and one model; the CLI and file APIs do this automatically. A malformed or oversized request does not alter an existing session. A file is streamed to disk and validated completely before it drives the chip. Output rows then stream with backpressure. Simulator diagnostics are continuously drained into a bounded 1 MiB tail; cumulative diagnostic volume does not stop a simulation. A disconnected active operation is cancelled; an idle open session remains available until explicit close/cancel or task shutdown.

The JSON-framed socket also accepts `run_stream` and `step_stream` control operations; a step includes its `session` token. Follow the control line with repeated `{"bytes": N}` lines and exactly `N` payload bytes for each frame, ending with `{"bytes": 0}`. The assembled payload uses the same header and input-row format. The existing `run` and `step` controls with a `bytes` count remain available for one bounded payload. Responses retain the original header, raw output rows and `#end` status framing. No frame boundary adds a sample or model instance.

Python `chipprobe` provides `encode_row(cfg, field0, field1, field2, field3, field4)`, `stimulus(cfg, rows)`, `parse_config(text)`, `run(text)`, `run_file(input_path, output_path)`, `run_stream(text, sink)`, `decode_row(cfg, line)`, `write_vcd(input_text, output_text, path)`, `write_vcd_file(input_path, output_path, path)`, and `info()`. `cfg` is `{'C0': 0}`. `field0`, `field1` and `field4` accept 0 or 1; `field2` and `field3` accept signed 16-bit integers and serialize their exact two's-complement patterns. Decoder output has `sample4` and `sample9` dictionaries mapping sampled output pins to bit strings, plus `_signed` and `_unsigned` numeric dictionaries; an unknown vector has numeric value `null`.

Persistent operations are `open_session()`, `step(token, text)`, `step_stream(token, text, sink)`, `read_session(token)`, `close_session(token)`, `sessions()`, `step_file(token, input_path, output_path)`, `close_all()`, and `cancel()`. The service is JSON framed over its local socket; the CLI and Python API expose the same operations. VCD export contains only the public pins and the listed sample observations (SRAM read data appears at its two sample times); bits printed `x` in the rows are `x` in the VCD. It does not add output samples.


File APIs, the CLI, decoder iteration and file VCD export use bounded buffers and disk streams. `run(text)` and `step(token, text)` are convenience APIs that return the complete result string; their caller memory grows with the supplied or returned text. `run_stream(text, sink)` and `step_stream(token, text, sink)` stream results but still receive caller-resident input strings. `run_source(source, sink)` and `step_source(token, source, sink)` accept seekable binary streams.
