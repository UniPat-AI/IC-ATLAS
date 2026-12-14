# Observe the circuit

## What the probe simulates and what you submit

The probe simulates the whole circuit: a core plus 36 SRAMs, SRAM 0 to SRAM 35. Your submission is the core only, top module `dut`, without the SRAMs. The core talks to each SRAM through four pins, and the probe reports all of them.

- `probe info` returns `ports`, the probe row layout (functional inputs; functional outputs and every SRAM pin), `submission`, the exact ordered interface of `dut` to submit, and `srams`, the SRAM table.
- The submitted `dut` has the functional ports `clk0`, `clk1`, `rst0`, `rst1`, `rst2`, `input0`–`input37` and `output0`–`output44`, followed by, for every SRAM k from 0 to 35, `sram<k>_we`, `sram<k>_addr`, `sram<k>_wdata` (core outputs) and `sram<k>_rdata` (core input). It has 1683 input bits and 2182 output bits.
- The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document. The probed circuit is the core instantiated as `dut` plus the 36 SRAM instances.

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
