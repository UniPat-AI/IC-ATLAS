# Observe the circuit

## Ports

`probe info` returns the ordered public port names, directions and widths. The top module is `dut`.

| Direction | Port | Width | Function |
|---|---|---:| --- |
| input | `clk` | 1 | Accelerator clock. |
| input | `rst` | 1 | Reset. |
| input | `input1` | 1 | Test-mode clock-gating override. |
| input | `input5` | 1 | Synchronization input from a cooperating accelerator. |
| input | `input3` | 1 | Data-memory request grant. |
| input | `input21` | 288 | Data-memory response payload, including the interface padding bits. |
| input | `input2` | 1 | Data-memory response valid. |
| input | `input20` | 1 | Memory-response user attribute. |
| input | `input22` | 8 | Memory-response identifier. |
| input | `input12` | 1 | Memory-response status sideband. |
| input | `input9` | 1 | Memory-response error-correction sideband. |
| input | `input18` | 1 | Redundant memory-grant input. |
| input | `input10` | 1 | Redundant memory-response valid input. |
| input | `input7` | 1 | Configuration-register request. |
| input | `input13` | 32 | Configuration-register address. |
| input | `input19` | 1 | Configuration access selector. |
| input | `input4` | 4 | Configuration write-byte enables. |
| input | `input6` | 32 | Configuration write data. |
| input | `input8` | 4 | Configuration request identifier. |
| input | `input23` | 1 | Weight input-stream valid. |
| input | `input11` | 256 | Weight input-stream payload. |
| input | `input16` | 32 | Weight input-stream byte strobes. |
| input | `input17` | 1 | Activation input-stream valid. |
| input | `input14` | 256 | Activation input-stream payload. |
| input | `input15` | 32 | Activation input-stream byte strobes. |
| input | `input0` | 1 | Downstream ready for the weight output stream. |
| input | `input24` | 1 | Downstream ready for the activation output stream. |
| output | `output20` | 1 | Accelerator busy status. |
| output | `output25` | 1 | Completion/event indication. |
| output | `output15` | 1 | Synchronization output to a cooperating accelerator. |
| output | `output6` | 1 | Data-memory request. |
| output | `output8` | 32 | Data-memory byte address. |
| output | `output21` | 1 | Data-memory access selector. |
| output | `output19` | 288 | Data-memory write payload, including the interface padding bits. |
| output | `output22` | 36 | Data-memory byte enables. |
| output | `output23` | 1 | Data-memory request user attribute. |
| output | `output7` | 8 | Data-memory request identifier. |
| output | `output18` | 1 | Ready to accept a memory response. |
| output | `output3` | 1 | Memory-request error-correction sideband. |
| output | `output14` | 1 | Redundant copy of the memory request. |
| output | `output2` | 1 | Redundant copy of the memory-response ready signal. |
| output | `output0` | 1 | Configuration request grant. |
| output | `output12` | 32 | Configuration read-response data. |
| output | `output11` | 1 | Configuration response valid. |
| output | `output13` | 4 | Configuration response identifier. |
| output | `output24` | 1 | Ready to accept the weight input stream. |
| output | `output10` | 1 | Ready to accept the activation input stream. |
| output | `output17` | 1 | Weight output-stream valid. |
| output | `output5` | 256 | Weight output-stream payload. |
| output | `output1` | 32 | Weight output-stream byte strobes. |
| output | `output9` | 1 | Activation output-stream valid. |
| output | `output16` | 256 | Activation output-stream payload. |
| output | `output4` | 32 | Activation output-stream byte strobes. |

## Operations, encoding and sampling

Top module: `dut`. `probe info` returns the machine-readable interface and serialization order. Ports are unsigned packed fields. Width 1 denotes a scalar. The tables give exact names, directions, widths and serialized order; field names are not renamed.


### Session operations

```sh
probe info
```

The local endpoint is `/run/oracle/oracle.sock`; `ORACLE_SOCK` can select another endpoint. Each control request is one newline-terminated UTF-8 JSON object on a new connection, at most 16777216 bytes including its newline. An oversized request is rejected without changing an existing session. `open` accepts `initial_pins` containing every input field and returns an opaque `session` token. Values are unsigned integers within the declared width or full-width strings containing only 0 and 1. Session state and time persist until close. Storage begins unspecified until the applied inputs establish it; opening or sending a request does not reset internal state. There is no cumulative query quota, operation timeout, receive deadline, connection idle expiry, session idle expiry or session lifetime limit. Larger experiments use streamed rows or repeated requests on the same session, retaining its state and time. The service has exactly one chip-instance slot shared by interactive sessions and batch runs, reserved before construction through complete process cleanup. A busy request is rejected immediately without changing the current experiment. No environment setting can raise the one-instance cap. Session operations are serialized without a wait queue. `probe info`, `probe sessions`, `probe runs`, explicit close and cancel remain responsive during computation. `probe sessions` lists session tokens; `probe close TOKEN` closes one. `probe runs` lists active batch tokens; `probe cancel TOKEN` cancels one. `probe close-all` explicitly closes all sessions and cancels all batch runs. These requests acknowledge cancellation immediately; a `closing` item still holds the slot until cleanup finishes. A cleanup error retains the token and slot for an explicit close or cancel retry. An initialization failure can return a `cleanup_session` token. If a client loses its session token, recover it through `probe sessions`; sessions do not expire to admit another experiment. Disconnecting during an active operation cancels that operation and its model. Closing a completed request connection leaves its session open.

| Operation | Fields after `op` |
|---|---|
| `info` | none; returns `interface` and service policy |
| `open` | `initial_pins` as described above |
| `drive` | `session`, `pins` object; changes listed fields and retains omitted fields |
| `advance` | `session`, `fs`: nonnegative integer relative time increment; resulting time must fit a nonnegative signed 64-bit integer |
| `read` | `session`; observes without advancing time |
| `events` | `session`, `events`: ordered drive/advance/read records |
| `close` | `session`; releases its model |
| `sessions` | none; lists session and cleanup tokens |
| `runs` | none; lists active batch run and cleanup tokens |
| `cancel` | `run`; cancels that batch run |
| `close_all` | none; closes sessions and cancels batch runs |

Batches are validated before execution. Event forms are `{"op":"drive","pins":PIN_OBJECT}`, `{"op":"advance","fs":INTEGER}` and `{"op":"read"}`. Input changes are evaluated at the current time; time advancement does not itself synthesize input changes. Replies contain `ok`, `time_fs` and the output object where applicable. Errors contain `ok:false` and `error`. The Python `Reference` wrapper provides `set`, `advance`, `read`, `events` and `close`; its context manager closes the session on exit. `events` returns one sample per event; send multiple bounded requests for a larger experiment on the same session. Python time defaults to picoseconds, so pass an explicit unit when needed. CLI `advance TOKEN N --unit UNIT` requires a unit from fs/ps/ns/us/ms/s. A JSON argument of `-` reads stdin.

### Row-helper sampling profile

For a period beginning at T, `Stimulus.cycle` emits the input assignments with its selected field (`clock`, default `clk`) set to 0, observes at T+4 ns, assigns that field 1 at T+5 ns, and starts the next period at T+10 ns. The constructor arguments `period_fs`, `sample_fs`, `rise_fs` and `clock` are unchanged. Explicit D/R files control their own events. `drive`, `set`, `cycle`, `lines`, `encode_drive`, `encode_read`, `decode_row`, `run`, `run_file`, `run_lines` and `write_vcd` are the existing helper APIs.

### Batch runs

### Stimulus rows

A stimulus is a text file with one row per line (gzip-compressed files and `-`
for stdin are accepted; blank lines and lines starting with `#` are skipped):

* `D TIME_FS W1 W2 ... W27` drives every input. `TIME_FS` is the absolute
  simulation time in femtoseconds (a decimal integer from 0 through
  9223372036854775807, at most 20 digits). The 27
  words are the inputs in the order of the table in `/app/OBSERVE.md` (also
  `probe info` -> `batch_run.input_order`), each written in binary with exactly
  the pin's width, most significant bit first.
* `R TIME_FS` samples every output.

Rows are executed strictly in file order: the run advances to the row's time
(times never decrease; several rows may share one time and then apply in
order), then applies all inputs of a `D` row or samples all outputs of an `R`
row. Advancing time creates no input events: drive `clk` explicitly. The first
row must be a `D` row; the run starts a new simulation with those values at
time zero, advances to the row's time and applies them again (rows are replayed exactly as supplied). Each run has independent state.

The rows can also be JSON objects, which `probe run` converts to the rows above
before sending them: `{"op": "drive", "time_fs": T, "pins": {...}}` changes the
listed inputs of the previous drive (the first drive must list every input) and
`{"op": "read", "time_fs": T}` samples the outputs. Values are integers or
full-width binary strings.

### Output rows

For every `R` row the run returns `R TIME_FS O1 O2 ... O26`: the 26 outputs in
the order of the table in `/app/OBSERVE.md` (`batch_run.output_order`), each in
binary with exactly the pin's width, most significant bit first, separated by
single spaces and ended by a newline. `-o OUTPUT` writes these rows byte for
byte; `--decode` prints `{"time_fs": T, "outputs": {pin: value}}` per row
instead; `--vcd FILE` also writes a waveform of the driven inputs and sampled
outputs (1 fs time unit).

Inputs use binary values. Reference outputs preserve undefined bits as x or z; numeric JSON values are used for fully defined words and full-width strings for undefined words. Reference x bits are not compared; probe outputs x in those positions. Every reference-defined output bit at every scored read is compared. A candidate X or Z on a compared bit fails that hidden test case.

### Relation to scoring

Every hidden test case is a stimulus in exactly this format, built with the
explicit D/R operations above. The
verifier replays the same rows on your design, row by row in the same order,
and the hidden test case passes only if every bit of every read row equals the reference's
row that `probe run` returns for that stimulus.

### Limits and failures

* There is no total stimulus-file, row, sample, query or simulator-log quota and no run, model-operation, receive or connected-idle timeout. Single JSON/control requests remain limited to 16777216 bytes including the terminating newline; each JSONL row is subject to that limit (a missing final newline still counts as one framing byte). Native row widths and the simulator's time representation still apply. The overall task time and physical resources remain finite.
* There is one shared slot for either one open session or one batch run, including model construction and cleanup (see Sessions above).
* Another open or run gets an immediate `busy` error. `probe run` defaults to `--wait 0`; an explicit positive `--wait` opts into client retries while the service itself never queues requests.
* At most 64 client connections are served concurrently; additional connections are rejected. This does not limit cumulative requests.
* The whole stimulus is checked before the simulation starts; a malformed row
  is reported with its row number and nothing is simulated. A failure during
  the simulation ends the output with an error after the rows already sampled.
  `probe run` writes the rows it received, prints the error on stderr and exits
  with status 1.
* Each run starts fresh. Explicit cancellation or client disconnection stops its model. The slot is released only after the process is reaped; failed cleanup stays listed for a cancel retry.

The CLI, `run_file`, `run_lines` and VCD conversion stream through private temporary disk files with bounded buffers. Input is validated before model creation. Output and logs have no cumulative byte cap; disk space and the task's resources still apply. `run` returns a complete list, and the JSON `request`/`Reference.events` convenience APIs return a complete response object, so their caller memory grows with that result. Use streamed row APIs for large outputs. VCD is generated from that same run's input and returned samples, preserving equal-time row order and partial output after failure; it contains only the listed ports.

On the socket, a run is the request line `{"op": "run", "rows": N}` followed by
exactly N stimulus rows. The service answers with the output rows and then one
JSON status line, `{"ok": true, "op": "run", "rows": N, "reads": K, ...}` or
`{"ok": false, "error": "..."}` (with `"busy": true` when the shared chip-instance slot is
taken).

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
