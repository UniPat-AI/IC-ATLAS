# Observe the circuit

## What the probe runs

The probe runs a fixed reference chip: the circuit to reconstruct, called the core, plus two synchronous SRAMs named `sram0` and `sram1`. You drive the chip's functional inputs only. Every observation reports the core's functional outputs and every SRAM interface signal: the requests the core sends to each SRAM and the read data each SRAM returns.

Submit the core alone, as top module `dut`, without the SRAMs. Its interface is the functional ports plus, for each SRAM `k`, the request outputs `sram<k>_we`, `sram<k>_waddr`, `sram<k>_wdata`, `sram<k>_raddr` and the read-data input `sram<k>_rdata`. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

## Ports of `dut`

Inputs:

| Name | Width | Function |
| --- | --- | --- |
| `clk` | 1 | Encoder clock. |
| `rst` | 1 | Reset. |
| `input4` | 1 | Start-of-image control. |
| `input1` | 14 | Image width minus one. |
| `input3` | 14 | Image height minus one. |
| `input0` | 1 | Input-pixel valid. |
| `input2` | 8 | 8-bit grayscale input pixel. |
| `sram0_rdata` | 8 | SRAM 0: read-data word returned to the core. |
| `sram1_rdata` | 13 | SRAM 1: read-data word returned to the core. |

Outputs:

| Name | Width | Function |
| --- | --- | --- |
| `output0` | 1 | Encoded output-word valid. |
| `output1` | 1 | Final encoded output-word indication. |
| `output2` | 16 | 16-bit encoded image bitstream word. |
| `sram0_we` | 1 | SRAM 0: write enable. |
| `sram0_waddr` | 14 | SRAM 0: write word address. |
| `sram0_wdata` | 8 | SRAM 0: write-data word. |
| `sram0_raddr` | 14 | SRAM 0: read word address. |
| `sram1_we` | 1 | SRAM 1: write enable. |
| `sram1_waddr` | 9 | SRAM 1: write word address. |
| `sram1_wdata` | 13 | SRAM 1: write-data word. |
| `sram1_raddr` | 9 | SRAM 1: read word address. |

Port order is free; names, directions and widths must match exactly. Vectors are `[width-1:0]`.

## SRAMs

Each SRAM is an instance of `sram_1r1w`, clocked by `clk`. The model and its parameters are fixed:

| SRAM | Words | Width | Address bits | Write port (from `dut`) | Read port | Instance parameters |
| --- | --- | --- | --- | --- | --- | --- |
| `sram0` | 16384 | 8 | 14 | `sram0_we`, `sram0_waddr`, `sram0_wdata` | `sram0_raddr` to `sram0_rdata` | `WORDS=16384, ABITS=14, WIDTH=8, INIT_ZERO=0` |
| `sram1` | 366 | 13 | 9 | `sram1_we`, `sram1_waddr`, `sram1_wdata` | `sram1_raddr` to `sram1_rdata` | `WORDS=366, ABITS=9, WIDTH=13, INIT_ZERO=0` |

Behavior rules for `sram_1r1w`:

- Synchronous two-port RAM: one write port and one read port on the same clock, no read enable.
- At every rising edge of `clk`: if `we = 1`, word `waddr` takes `wdata` (the whole word; there is no write mask); `rdata` takes word `raddr`. Every edge is a read.
- A read of the word being written at the same edge returns the old word (the value before this edge's write).
- `rdata` changes only at rising edges of `clk` and holds its value between them.
- Addresses at or above `WORDS` are not storage: a write there changes no word and a read there returns unknown (all X). For `sram0`, every address value is in range. For `sram1`, addresses 366 to 511 are out of range.
- A write with `we` unknown, or with an unknown address, changes no word; a read of an unknown address returns unknown.
- Contents start unknown (all X), or all 0 when `INIT_ZERO = 1`. Both SRAMs use `INIT_ZERO = 0`: their contents and their `rdata` start unknown (X) in every probe run, and a read of a word that was never written returns X. There is no reset pin: the contents and `rdata` are kept while the rest of the chip is reset.

## Hidden tests

The hidden tests replay each case open loop on the submitted core; no SRAM model is simulated. For each row, the functional inputs are applied at 0 ns, `clk` rises at 5 ns, and every `sram<k>_rdata` is driven at 6 ns to the value the reference chip's SRAM `k` held after that edge (the value reported in field `21+k` of the output row below). Before the first row's 6 ns, every `sram<k>_rdata` is unknown (X), as an SRAM output is at power-up; read data replayed as X stays X. Outputs are sampled at 4 ns and 9 ns and compared with fields 0 to 18 of the output row described below, bit by bit; bits printed `x` are not compared. Because the read data is replayed, a core that issues different reads or writes than the reference receives data that does not match its own requests.

## Row transport

`probe run INPUT -o OUTPUT` starts a fresh stateless reference replay. Input has one whitespace-separated row per experiment step, with six unsigned decimal integers in this order:

`rst input4 input1 input3 input0 input2`

Each value must fit the port width. Input files also accept one JSON object per line. Blank lines and lines beginning with `#` are ignored. In JSON rows, unspecified row inputs retain their previous value; before the first row they are zero. `clk` is generated by batch `run` and is omitted from row objects.

A stateless replay starts all input declarations at zero before initial processes. At step k, the API scans that row at 10k ns, samples outputs at 10k+4 ns, assigns `clk=1` at 10k+5 ns, samples again at 10k+9 ns, and assigns `clk=0` at 10k+10 ns. The last assignment and the next row scan belong to the same active scheduling group. The last row still reaches its final assignment. Each run uses a fresh reference process. These are API actions, not additional statements about the circuit's functional clock or reset behavior. The SRAMs update at the rising edge, so `sram<k>_rdata` changes at 10k+5 ns.

Each raw output row is the literal `C` followed by 23 single-space-separated fields, each one pin as a full-width lowercase four-state binary word, MSB first:

| Field | Sample offset (ns) | Pins, one per field in this order |
| --- | --- | --- |
| 0..2 | 4 | `output0`, `output1`, `output2` |
| 3..6 | 4 | `sram0_we`, `sram0_waddr`, `sram0_wdata`, `sram0_raddr` |
| 7..10 | 4 | `sram1_we`, `sram1_waddr`, `sram1_wdata`, `sram1_raddr` |
| 11..14 | 9 | `sram0_we`, `sram0_waddr`, `sram0_wdata`, `sram0_raddr` |
| 15..18 | 9 | `sram1_we`, `sram1_waddr`, `sram1_wdata`, `sram1_raddr` |
| 19..20 | 4 | `sram0_rdata`, `sram1_rdata` |
| 21..22 | 9 | `sram0_rdata`, `sram1_rdata` |

All fields are emitted for every complete row. Fields 0 to 18 have exactly the layout of the hidden-test traces. In them, every reference bit that is not compared prints as `x`: `output1` and `output2` (fields 1 and 2) print `x` when `output0` (field 0) is 0; `sram<k>_waddr` and `sram<k>_wdata` print `x` unless `sram<k>_we` is 1 in the same sample; every other field prints the reference value, where `x` means the reference itself is unknown. Both SRAMs read at every rising edge, so `sram<k>_raddr` is never masked. Reference-known bits print as `0` or `1`, and a candidate `x` or `z` at a reference-known bit fails. Fields 19 to 22 report the SRAM read data as observed, unmasked; `x` means the SRAM output is unknown, for example a word that was never written. The hidden test traces may also leave a bit unscored (`x`) where the probe shows a value; the probe never shows `x` where a hidden trace compares a bit.

`--decode` returns one JSON object per output row: `row`, then `sample4` and `sample9` objects that map pin names to integers (or to the bit string when a vector contains `x` or `z`). `--vcd PATH` also writes a public-pin waveform.

## Operations and sessions

`probe info` returns the ordered public pin names, directions and widths of the probed chip (its functional inputs including `clk`, and its functional outputs plus every SRAM pin), the available operations and capacity, and the batch row schema.

Persistent sessions and batch runs share at most one live reference model.

For direct pin/time observations, use `probe open JSON` with a 0/1 value for every input, including `clk`; `probe set TOKEN JSON` changes selected pins; `probe advance TOKEN VALUE --unit fs|ps|ns|us|ms|s` advances time; `probe read TOKEN` reads every output pin of the chip, including every SRAM pin; `probe close TOKEN` releases that session. Values must fit the widths returned by `probe info`; X and Z are not accepted as inputs. A session snapshot applies the same masks at the current instant: `output1` and `output2` read `x` when `output0` is 0, and `sram<k>_waddr`/`sram<k>_wdata` read `x` unless `sram<k>_we` is 1. Session state persists until explicitly closed.

At most one simulation model may be live, across sessions and batch runs. `open` holds the shared slot until `close`. Sessions have no idle expiry. All instance-capacity settings are fixed at 1; environment overrides cannot raise this limit. `probe sessions` lists open tokens and their idle times. After a client crashes or loses a token, use that list and `probe close TOKEN`, or explicitly use `probe close-all` to release all your sessions and their model processes. `info`, `sessions`, and `close` remain available; a busy rejection does not cancel the active model. There is no cumulative probe-call quota.

Batch runs stream their input and output without a total file, row, sample, log, or elapsed-time cap. They share one live-model slot with persistent sessions. Capacity exhaustion returns `ok=false, busy=true`; close the session or wait for the run to finish. The Python streaming batch API waits for capacity without consuming its input. Each batch uses a fresh model. The complete task still has the time limit in instruction.md.

Each JSON/control request is limited to 16777216 bytes, including its terminating newline. An oversized control request returns an error before it can change an existing session. Larger experiments use streamed rows or successive event chunks on the same session. There is no operation, receive, connected-idle, session-idle, or session-lifetime deadline. Model startup and unavailable-target diagnostics, and explicit cancellation/reap grace periods, remain. Native simulation time uses unsigned 64-bit femtoseconds; pin widths are returned by `probe info` and value encodings remain as described.

Minimal syntax-only request: `probe info`.

If model cleanup fails, `sessions` retains its token with `cleanup_pending: true`.
The shared slot remains busy until an explicit `close` retry has reaped that model.
Active and failed batch runs appear in the same listing with `operation: "run"`. Use `close TOKEN` or `close-all` to explicitly cancel an active run or retry cleanup. An active session operation may return busy to another operation on that model; info, sessions, and explicit close remain available. Closing a batch transport or cancelling a long operation stops its owned model. Normal disconnection between completed session requests preserves the session. Failed cleanup keeps its token and reservation until confirmed reap; a pending close response does not free the slot. There is no automatic model restart.

The Python module `chipprobe` provides `encode_row`, `iter_stimulus`, `parse_stimulus`, `run_lines`, `run`, `iter_file`, `run_file`, `iter_events`, `decode_row`, `write_vcd`, `request`, `sessions`, `close_all`, and `Reference`. `iter_stimulus`, `run_lines`, `iter_file`, and `iter_events` stream results. The convenience functions `parse_stimulus`, `run`, `run_file`, and `request` return complete lists or JSON results and therefore retain those results in client memory. CLI replay and VCD conversion stream data, with temporary disk storage when needed. `Reference(initial_pins)` opens a persistent session and supports `set`, `advance`, `read`, `close`, and context-manager cleanup. `request` also accepts `events`, a list of `drive`, `advance`, and `read` operations for one session. `advance` uses integer femtoseconds in raw JSON; the Python method also accepts the units shown by the CLI.

VCD contains only the public pins. Its input assignments and generated `clk` times follow the batch actions above; output values are the existing samples (at +4 ns, and the SRAM pins again at +9 ns), held until the next sample, with the same masks as the rows. It does not add observations between samples or run the model again. The VCD final time is the final batch assignment time.

The reference reports undefined or unscored output bits as `x`. Only reference bits equal to `0` or `1` are compared; a candidate X/Z does not match a defined bit.

For raw batch transport, send a control object with `op: "run"` and `rows: null`. After the successful ready response, send native rows and finish the upload with a write-half-close; continue reading observations and the final status. Positive declared row counts remain supported without a maximum. A half-close ends input; a full disconnect cancels the run.

`probe events TOKEN FILE` reads JSONL drive/advance/read objects and writes one JSON snapshot per event. `iter_events(TOKEN, events)` divides an iterable into control requests of at most 16777216 bytes while retaining the same session and simulation time. Each control request is validated before any of its events execute; completed prior chunks remain part of the session. Raw `events` requests keep their ordinary JSON result by default. Setting `stream: true` returns one newline-terminated object with `ok: true` and a `sample` per event, followed by a final object with `samples_count`, time, and outputs. Errors remain errors after any samples already returned.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
