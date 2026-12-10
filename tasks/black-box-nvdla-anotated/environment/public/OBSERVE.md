# Observe the circuit

## Ports

`probe info` returns the ordered public port names, directions and widths. The top module is `dut`.

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| `clk` | input | 1 | Compute clock. |
| `rst` | input | 1 | Reset. |
| `input0` | input | 3 | Output-channel index for the operand-table write, 0 to 7. |
| `input1` | input | 1 | Post-processing stage 2: enable PReLU-style sign-dependent multiplication. |
| `input2` | input | 1 | Post-processing stage 1: bypass the ALU. |
| `input3` | input | 64 | Activation vector: eight signed INT8 values. |
| `input4` | input | 1 | Weight-row load enable. |
| `input5` | input | 1 | Post-processing stage 2: bypass the ALU. |
| `input6` | input | 16 | Post-processing stage 1: 16-bit multiplier operand. |
| `input7` | input | 1 | Downstream ready to accept an output word. |
| `input8` | input | 3 | Weight-row/output-channel index, 0 to 7. |
| `input9` | input | 1 | Post-processing stage 1: multiplier operand source. |
| `input10` | input | 2 | Output-position/accumulation-context selector, 0 to 3. |
| `input11` | input | 1 | Post-processing stage 2: bypass multiplication. |
| `input12` | input | 64 | Weight row: eight signed INT8 values. |
| `input13` | input | 8 | Weight-lane enable/nonzero mask, one bit per INT8 value. |
| `input14` | input | 1 | Input activation-vector valid. |
| `input15` | input | 2 | Post-processing stage 1: ALU operation. |
| `input16` | input | 2 | Operand-table selection. |
| `input17` | input | 1 | Post-processing stage 2: ALU operand source. |
| `input18` | input | 6 | Post-processing stage 1: right-shift/truncation control after multiplication. |
| `input19` | input | 5 | Truncation/right-shift control for the completed accumulation. |
| `input20` | input | 1 | Post-processing stage 1: ALU operand source. |
| `input21` | input | 16 | Post-processing stage 2: 16-bit multiplier operand. |
| `input22` | input | 1 | Write a per-channel post-processing operand. |
| `input23` | input | 16 | Post-processing stage 2: 16-bit ALU operand. |
| `input24` | input | 1 | Last channel group for this output position; completes the accumulation. |
| `input25` | input | 2 | Post-processing stage 2: ALU operation. |
| `input26` | input | 16 | Post-processing stage 1: 16-bit ALU operand. |
| `input27` | input | 8 | Activation-lane enable/nonzero mask, one bit per INT8 value. |
| `input28` | input | 1 | Post-processing stage 1: bypass ReLU activation. |
| `input29` | input | 16 | 16-bit operand-table write data. |
| `input30` | input | 6 | Post-processing stage 2: right-shift/truncation control after multiplication. |
| `input31` | input | 1 | Post-processing stage 2: multiplier operand source. |
| `input32` | input | 1 | Post-processing stage 2: bypass ReLU activation. |
| `input33` | input | 1 | Post-processing stage 1: bypass multiplication. |
| `input34` | input | 1 | Post-processing stage 1: enable PReLU-style sign-dependent multiplication. |
| `input35` | input | 6 | Post-processing stage 2: left shift of the ALU operand. |
| `input36` | input | 1 | First channel group for this output position; starts a new accumulation. |
| `input37` | input | 6 | Post-processing stage 1: left shift of the ALU operand. |
| `output0` | output | 1 | Processed output-word valid. |
| `output1` | output | 1 | Ready to accept an input activation vector. |
| `output2` | output | 32 | 32-bit convolution result after the selected post-processing. |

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
