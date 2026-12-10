# Observe the circuit

## Ports

`probe info` returns the ordered public port names, directions and widths. The top module is `dut`.

| Port | Direction | Width |
| --- | --- | ---: |
| `clk` | input | 1 |
| `rst` | input | 1 |
| `input0` | input | 3 |
| `input1` | input | 1 |
| `input2` | input | 1 |
| `input3` | input | 64 |
| `input4` | input | 1 |
| `input5` | input | 1 |
| `input6` | input | 16 |
| `input7` | input | 1 |
| `input8` | input | 3 |
| `input9` | input | 1 |
| `input10` | input | 2 |
| `input11` | input | 1 |
| `input12` | input | 64 |
| `input13` | input | 8 |
| `input14` | input | 1 |
| `input15` | input | 2 |
| `input16` | input | 2 |
| `input17` | input | 1 |
| `input18` | input | 6 |
| `input19` | input | 5 |
| `input20` | input | 1 |
| `input21` | input | 16 |
| `input22` | input | 1 |
| `input23` | input | 16 |
| `input24` | input | 1 |
| `input25` | input | 2 |
| `input26` | input | 16 |
| `input27` | input | 8 |
| `input28` | input | 1 |
| `input29` | input | 16 |
| `input30` | input | 6 |
| `input31` | input | 1 |
| `input32` | input | 1 |
| `input33` | input | 1 |
| `input34` | input | 1 |
| `input35` | input | 6 |
| `input36` | input | 1 |
| `input37` | input | 6 |
| `output0` | output | 1 |
| `output1` | output | 1 |
| `output2` | output | 32 |

## Operations, encoding and sampling

Observe the reference through `probe`. The exact ordered interface is returned by `probe info`.

Run `probe info` for the complete ordered port names, directions and widths. Filter that reported order by direction for packed input/output rows.

Rows are ASCII with a final LF. An input row has 287 characters and an output row has 34, each from `01xz`. Concatenate ports in the port order returned by `probe info`, filtered by direction, most significant bit first within each port. Integers are unsigned; full-width `0b` strings can also contain x/z. The `ports` Python module provides `pack(values, direction)`, `unpack(row, direction)` and `validate_row(row, direction)`, plus JSONL encode/decode operations through its command line.

All input pins initially have value 0. A new model waits 1 ns; input row k is applied at `1+25*k` ns and output is sampled at `26+25*k` ns. All input pins are assigned together in the active region of each row application. Precision is 1 ps. Stateful steps continue the same row index and simulation time. A reference x output bit is not compared by the verifier; candidate x/z at a reference-defined bit fails.

`probe info` is a complete request. `probe run FILE [-o OUTPUT] [--vcd WAVE]` streams a complete file through a fresh chip. `probe open` returns an opaque token. `probe step TOKEN FILE [-o OUTPUT] [--vcd WAVE]` applies more rows to that chip. `probe sessions` lists open chips; `probe close TOKEN` closes and cancels that chip, including a busy step; `probe close-all` closes all sessions. `probe cancel` cancels a running batch. Closing then opening creates a fresh chip. No operation applies an implicit reset. Output files are replaced only after successful completion. If an operation fails after returning rows, an explicit output target is preserved and those returned rows are saved as `OUTPUT.partial`. VCD is generated from the same returned rows and shows only top-level ports under `dut`.

Exactly one chip can be alive at a time; a batch and an open session share that slot. Info, list, close and cancel remain available while another operation runs. A busy request is rejected without advancing a chip. Sessions have no idle or absolute lifetime limit. There are no cumulative file, sample, query, log, operation, replay, upload or transport idle limits. The overall task limit and deployed memory/disk allocations still apply. Each JSON control request, including its LF, must be at most 16777216 bytes; the row data following it is a separate stream. Invalid requests are rejected before changing an existing chip. A native execution or cleanup failure is reported as an infrastructure failure.

The Unix socket accepts one LF-terminated JSON control object per connection. Metadata requests use `{"op":"info"}`, `{"op":"open"}`, `{"op":"sessions"}`, `{"op":"close-all"}` or `{"op":"cancel"}`. Close uses `{"op":"close","session":"TOKEN"}`. Batch uses `{"op":"run","rows":N}`; step uses `{"op":"step","session":"TOKEN","rows":N}`. N is a positive integer. Successful run/step first returns `{"ok":true,"ready":true}`, then accepts exactly N streamed input rows. It returns N output rows followed by an `ok` JSON status containing the row count; steps also report cumulative `session_rows`. Rejections return `{"ok":false,"code":...,"error":...}`. Disconnecting a batch cancels it; a failed upload does not advance a session. Explicit close reclaims a session. Complete files can be streamed in one operation or split across steps of the same session without resetting it.

A setup sequence can be applied with `probe step` on an open chip, with its returned observations saved separately. Further steps continue that same chip and simulation time. All returned cold-state observations remain real reference outputs; no implicit reset or output masking depends on whether a request is first.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.

