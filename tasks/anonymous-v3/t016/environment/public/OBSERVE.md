# Observe the circuit

## Ports, operations and sampling

One shared chip-model slot serves all supported operations.

Top module: `dut`.

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| `clk` | input | 1 | Controller clock. |
| `inout0` | inout | 1 | Bidirectional I2C serial-data pin; the probe exposes external pull-low and resolved-pad observations below. |
| `input0` | input | 1 | Serial data received from the SPI peripheral. |
| `output0` | output | 1 | Motor phase-A PWM drive. |
| `output1` | output | 1 | UART serial transmit output. |
| `output2` | output | 1 | SPI slave-select output. |
| `output3` | output | 1 | PWM drive enable. |
| `output4` | output | 1 | I2C serial-clock output. |
| `output5` | output | 1 | Motor phase-B PWM drive. |
| `output6` | output | 1 | Serial data transmitted to the SPI peripheral. |
| `output7` | output | 1 | Motor phase-C PWM drive. |
| `output8` | output | 1 | SPI serial clock. |
| `rst` | input | 1 | Controller reset. |

Inspect the service with:

```sh
probe info
```

Reference operations simulate private
reference circuit directly; they do not execute a submitted design.

### Persistent sessions

`probe open JSON` creates a fresh session at time zero. Supply `clk`, `rst`,
`input0` and `inout0_low` as binary values. `inout0_low=1` applies an external
pull-low to `inout0` and zero releases that external driver. Returned observations include
the listed outputs, resolved `inout0`, `inout0_en`, `inout0_out` and
`inout0_contention`. The last field reports simultaneous DUT drive-high and
external pull-low. A disabled split output is reported as zero; this does not
change the physical resolved pad value. Known output bits are returned as integers; an observation containing unspecified or high-impedance bits uses a full-width `0`/`1`/`x`/`z` string. State becomes defined only through the caller's input activity.

Use `probe set TOKEN JSON`, `probe advance TOKEN AMOUNT --unit UNIT`,
`probe read TOKEN` and `probe close TOKEN`. `advance` changes time only. The
session does not supply input waveforms. Units are fs, ps, ns, us, ms and s;
simulation time is an unsigned 64-bit integer number of femtoseconds, and an
overflowing advance is rejected. Python `chipprobe.Reference` supplies `set`,
`advance`, `read`, `events`, `close` and context-manager cleanup.

An `events` request contains ordered `drive` operations with `pins`, `advance`
operations with integer `fs`, and `read` operations. Results contain one sample
per event. Successful requests preserve time, input values and hardware state.
Operations on a session are serialized. The service has one shared chip-model
slot for persistent sessions and batch runs. Opening a session reserves that
slot until its model is closed and reaped, including startup and cleanup. A
second open or batch run reports busy without cancelling the active session.
There is no cumulative query count or idle expiry. Environment and configuration
overrides cannot increase the shared capacity.

A single JSON control request, including its newline, is limited to 16777216
bytes. An oversized or invalid request is rejected before its events execute and
does not change the existing session. There is no cumulative query, event, row,
input-file, output or log limit, and no operation, transfer, idle or lifetime
deadline. Simulation time must still fit its unsigned 64-bit representation.
The task's overall time and resources still apply.

`probe events TOKEN FILE` accepts one event object per JSONL line; `-` reads
stdin. It splits the input into control requests and streams one observation
per event without reopening the chip. Python `iter_events(TOKEN, EVENTS)` and
`Reference.iter_events(EVENTS)` consume an iterator and yield samples in order.
An invalid segment leaves that segment unexecuted; earlier completed segments
remain part of the session state. The convenience `request` and `Reference.events`
APIs return a complete result object and use caller memory proportional to that
result. Use the iterator API for a large observation stream.

`probe sessions` lists session tokens, including a model still opening;
`probe runs` lists batch tokens. `probe close TOKEN` closes a session, and
`probe cancel TOKEN` stops either kind of experiment. Metadata and explicit
close/cancel remain available during a long operation; another operation on the
same busy session may report busy. Cancellation or an abnormal disconnect during
execution stops and reaps that model. Already streamed samples remain valid.
Normal completion preserves the session, including between requests and across
long idle periods. If a token is lost, list and explicitly close it. An unreaped
model keeps the shared slot reserved until cleanup succeeds.

### Complete batch replay

`probe run STIMULUS [-o OUTPUT]` starts a fresh reference model and returns its
complete output transition trace. `--vcd FILE` also writes a port-level VCD
waveform (timescale 1 fs, one scope `top`) of `clk`, `rst`, `input0`,
`inout0_low`, the resolved `inout0` and the eleven row values below; inputs change
at the evaluation times of the schedule below. Changes before and after a
sample retain their original order at the same timestamp. Output fields contain
only the sampled trace values, held between recorded transitions; this is not
a continuous or internal waveform. It accepts the same fixed pin-event transport used by
grading; inputs are independent of the submitted design's outputs.

The first line is `chip-pin-stimulus-v1 CYCLES`, with a positive integer
`CYCLES`. Its final scheduled timestamp must fit the unsigned 64-bit fs time
representation; there is no separate cycle-count quota. Subsequent lines are decimal `PHASE VALUE`. Phases strictly
increase and are at most `4*CYCLES+8`. `VALUE` encodes
`inout0_low + 2*input0` and is from 0 through 3. Omitted phases hold their
previous value, initially 2. Python `encode_pin_stimulus` and
`decode_pin_stimulus` encode and decode this transport.

For this batch API, the initial sample is at time zero. Its fixed scheduler
starts with `clk=0`, `rst=0`, then assigns `rst=1` at 310000000 fs and toggles
`clk` at `310000000 + floor((h*1980000000+73)/146)` fs for half-edge indices
`h=1,2,...`. The final sample is one femtosecond after the final requested rising
edge. Scheduled evaluations after the initial sample have indices `j=0,1,...`:
phase `2*j` applies input values before that evaluation and sample; phase
`2*j+1` applies them after sampling. This specifies the tool's replay schedule.
Persistent sessions allow callers to supply their own pin/time events.

Output rows are `TIME BITS`, with decimal time in femtoseconds and `BITS` the
eleven binary digits of `output0`, `output1`, `output2`, `output3`, `output4`,
`output5`, `output6`, `output7`, `output8`, `inout0_en` and `inout0_out`, in that
order; `inout0_out` is reported as zero while `inout0_en` is zero. The initial
row is at zero; another row appears whenever a sampled value changes. Values
hold between rows. These transition rows encode every scored sample without
masking. Python helpers include `run_file`, `decode_trace_line`, `read_trace`
and `write_vcd(TRACE, VCD, STIMULUS_TEXT)`.

Batch file input, transition rows and diagnostics stream without cumulative
byte/row/event limits or a replay/transfer deadline. The CLI and `run_file` do
not load the complete input into memory. `encode_pin_stimulus` and
`decode_pin_stimulus` are convenience string/list APIs; `write_pin_stimulus`
and `write_vcd_file(TRACE, VCD, STIMULUS_FILE)` process large iterators/files with
bounded buffers. String inputs and complete-result convenience APIs retain their
normal caller-memory cost. VCD conversion uses the same saved trace and input
stream, without another simulation.

The wire upload begins with a JSON control request containing `op="run"`,
`upload=true` and `trace=true` or `false`. The service replies
`ready {"run":"TOKEN"}` followed by a newline. Send `input N` and a newline,
then exactly N input bytes; each chunk is at most 16777216 bytes. Repeat as
needed and end with `input 0` and a newline. The complete input is validated
before the new model starts. Replies contain `trace N` plus a newline and N
bytes of transition rows when requested, then `done JSON` and a newline.
The final object reports completion, byte/row counts and the trace digest;
it does not replace the transition rows. The older JSON `stimulus` string
request remains supported within the single-control-request limit.

At most one model exists across batch runs and persistent sessions. While a batch
is active, another run or open reports busy; use its listed token to explicitly
cancel it or wait for completion. Busy CLI calls wait without a deadline by
default; `--wait 0` reports busy immediately. Closing or killing the batch client
reaps its owned model before releasing the shared slot. Interrupted file outputs
retain their `.partial` trace; stdout and iterator samples are emitted as they
arrive. A new batch starts with fresh state. Removed limits are reported as
JSON null by `probe info`; the single-request limit and single-instance count
remain explicit.
