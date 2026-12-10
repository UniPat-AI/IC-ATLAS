# Observe the circuit

## Ports

`probe info` returns the ordered public port names, directions and widths. The top module is `dut`.

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| `clk` | input | 1 | Controller clock. |
| `rst` | input | 1 | Controller reset. |
| `input13` | input | 1 | AXI slave interface: write-address valid. |
| `input7` | input | 32 | AXI slave interface: write byte address. |
| `input18` | input | 4 | AXI slave interface: write transaction ID. |
| `input6` | input | 8 | AXI slave interface: write burst length minus one. |
| `input0` | input | 2 | AXI slave interface: write burst type. |
| `input3` | input | 1 | AXI slave interface: write-data valid. |
| `input10` | input | 32 | AXI slave interface: write-data payload. |
| `input12` | input | 4 | AXI slave interface: write byte strobes. |
| `input17` | input | 1 | AXI slave interface: last write-data beat. |
| `input11` | input | 1 | AXI slave interface: write-response ready. |
| `input9` | input | 1 | AXI slave interface: read-address valid. |
| `input15` | input | 32 | AXI slave interface: read byte address. |
| `input14` | input | 4 | AXI slave interface: read transaction ID. |
| `input16` | input | 8 | AXI slave interface: read burst length minus one. |
| `input4` | input | 2 | AXI slave interface: read burst type. |
| `input2` | input | 1 | AXI slave interface: read-response ready. |
| `input5` | input | 32 | DFI memory-PHY interface: read data from the memory PHY. |
| `input1` | input | 1 | DFI memory-PHY interface: PHY read-data valid. |
| `input8` | input | 2 | DFI memory-PHY interface: PHY read-data-not-valid flags. |
| `output10` | output | 1 | AXI slave interface: write-address ready. |
| `output19` | output | 1 | AXI slave interface: write-data ready. |
| `output2` | output | 1 | AXI slave interface: write-response valid. |
| `output21` | output | 2 | AXI slave interface: write-response status. |
| `output0` | output | 4 | AXI slave interface: write-response ID. |
| `output9` | output | 1 | AXI slave interface: read-address ready. |
| `output3` | output | 1 | AXI slave interface: read-data valid. |
| `output7` | output | 32 | AXI slave interface: read-data payload. |
| `output23` | output | 2 | AXI slave interface: read-response status. |
| `output15` | output | 4 | AXI slave interface: read-response ID. |
| `output13` | output | 1 | AXI slave interface: last read-data beat. |
| `output11` | output | 15 | DFI memory-PHY interface: DRAM row/column/command address. |
| `output5` | output | 3 | DFI memory-PHY interface: DRAM bank address. |
| `output8` | output | 1 | DFI memory-PHY interface: column-address-strobe command. |
| `output18` | output | 1 | DFI memory-PHY interface: DRAM clock enable. |
| `output12` | output | 1 | DFI memory-PHY interface: DRAM chip select. |
| `output20` | output | 1 | DFI memory-PHY interface: on-die termination control. |
| `output6` | output | 1 | DFI memory-PHY interface: row-address-strobe command. |
| `output1` | output | 1 | DFI memory-PHY interface: DRAM reset. |
| `output16` | output | 1 | DFI memory-PHY interface: DRAM write-enable command. |
| `output22` | output | 32 | DFI memory-PHY interface: write-data payload. |
| `output4` | output | 1 | DFI memory-PHY interface: write-data enable. |
| `output17` | output | 4 | DFI memory-PHY interface: write-data mask. |
| `output14` | output | 1 | DFI memory-PHY interface: read-data enable. |

## Operations, encoding and sampling

`probe info` supplies the ordered input/output names, directions and widths.

`probe info` returns the interface and current service limits. For example:

```sh
probe info
```

Raw sessions require an explicit initial value for every input. Inputs accept width-fitting unsigned integers or full-width 0/1 strings. Raw sessions support drive, advance, read, close, listing open sessions and explicit close-all recovery. Time advances are nonnegative integers in fs, ps, ns, us, ms or s. One caller advances only its own session. The service drives only the supplied input values.

Raw-session command syntax:

| Command | Arguments and successful JSON reply |
| --- | --- |
| `probe open PINS` | `PINS` is a JSON object containing every input. Reply: `ok`, `session` (token string), and `time_fs` (integer). |
| `probe open --zeros [PINS]` | Initialize omitted inputs to zero; explicit `PINS` entries override them. Reply has the same fields as `open`. |
| `probe set TOKEN PINS` | Update the listed inputs; omitted inputs retain their values. `PINS` may be `{}`. Reply: `ok`, `outputs`, `time_ps`, and `time_fs`. |
| `probe advance TOKEN VALUE --unit UNIT` | Advance by a nonnegative integer in `fs`, `ps`, `ns`, `us`, `ms`, or `s`. Reply: `ok`, `outputs`, `time_ps`, and `time_fs`. |
| `probe read TOKEN` | Reply: `ok`, `outputs`, `time_ps`, and `time_fs`. |
| `probe sessions` | Reply: `ok`, `max_sessions`, `session_idle_timeout_sec`, a `sessions` array, and a `runs` array for active batch recovery tokens. Entries contain `session`, `opened_seconds_ago`, `idle_seconds`, and `time_fs`; a cleanup-pending entry instead has `cleanup_pending: true` and may omit `opened_seconds_ago`. |
| `probe close TOKEN` | Close that session. Reply: `{"ok": true}`. |
| `probe close-all` | Explicitly close all raw sessions. Reply: `ok`, `closed` (integer count), and `close_failures` (integer count). |
| `probe events TOKEN EVENTS [-o OUTPUT]` | `EVENTS` is a JSON list of `drive`, `advance` (integer `fs`) and `read` objects; `-` reads it from stdin. Reply: `ok`, ordered `samples`, final `time_fs`, and `outputs`. `-o` streams the complete JSON reply to a file. |
| `probe cancel TOKEN` | Cancel a listed session or run. A run reply includes `cancelled` and `cleanup_pending`; retry the same listed token if cleanup remains pending. |

For `open` and `set`, `PINS` may be `-` to read the JSON object from standard input. In raw replies, `outputs` maps every output name to an unsigned integer when all its bits are known, or a full-width binary string containing `x` or `z` when any bit is unknown. `time_fs` is the absolute session time in femtoseconds; `time_ps` is the integer picosecond part. Commands print errors to standard error and return a nonzero exit status.

`probe run STIMULUS -o OUTPUT` starts a fresh model. Each text row gives every input except `clk`, in the order reported by `probe info`. Every row field is an unsigned hexadecimal integer without a prefix. JSON-object rows may instead change previous values using width-fitting integer values; initially unspecified fields are zero. Blank lines and lines beginning with `#` are ignored by the client.

A batch starts with all input declarations at zero before its first complete row. Row `r` installs its complete input values at `10r ns`, samples every output at `10r + 4 ns`, assigns `clk=1` at `10r + 5 ns` and assigns `clk=0` at `10r + 10 ns`. The final assignment is retained. Each output row gives one full-width binary field per output in the order reported by `probe info`, preserving unknown `x` values. Every row uses the same process and state until the batch ends. `--decode` produces JSON output rows; `--vcd` writes the supplied inputs and the same sampled output values as a VCD of public pins with 1 ps timestamps. Output values are sampled observations held until the next observation; intermediate output transitions are not captured. No additional simulation is run.

Each JSON/control request is limited to 16777216 bytes (16 MiB), including its terminating newline; an oversized request is rejected without changing an existing session. A batch control line is `{"op":"run","rows":N}` followed by exactly `N` encoded rows; the streamed rows are not part of the control-line limit. Input files, rows, returned samples, accumulated logs, events across requests, and query counts have no cumulative limit. There is no probe operation, batch execution, request-receive, connected-I/O idle, session idle or session lifetime timeout. The task's overall time and resource limits still apply. The simulator's finite time encoding remains a format constraint.

A session retains the same model, pins, state and simulation time between requests, including arbitrarily long gaps. Close it explicitly when finished. Split larger event lists into consecutive requests on that same token. Every individual event request is validated before its events are applied; a malformed request does not change that session. Batch runs start a fresh model and keep it for all declared rows. Busy requests do not close or reset an active model.

The public service has one shared chip-instance reservation. An open session holds it until explicit close/cancel and confirmed model cleanup. While it is occupied, another open or run returns a busy error; a batch upload/run also holds the reservation until its model is cleaned up. `info`, `sessions`, and explicit `close`/`close-all`/`cancel` remain available during long operations. A concurrent operation on the same model may return busy. Listing sessions recovers a lost token; closing the listed session releases its reservation. A malformed request never evicts an unrelated active session. The instance limit is fixed at 1 and cannot be increased by environment configuration.

If construction cleanup fails, `sessions` lists a `cleanup_pending` token and the shared instance remains busy. Retry `close TOKEN` or `close-all`; capacity is released only after the owned child has been reaped. Active batch entries list a `run` token and phase; use `cancel TOKEN` to stop an upload or replay. A disconnected batch or interrupted in-flight pin operation is cancelled and its model is reaped; losing a token between completed calls does not discard a healthy session. List it and close it explicitly. Already returned samples remain available after an interruption; an interrupted reply is an error, not a successful complete result.

Reference output bits shown as `x` are excluded from functional comparison; a submitted `x` or `z` on a reference-defined bit fails the complete hidden test case.

The Python module `chipprobe` provides `request`, `request_file`, `sessions`, `close_all`, `cancel`, `time_fs`, `row_pins`, `encode_row`, `decode_row`, `run`, `run_file`, `run_stream`, and `write_vcd`. `request(op="events", session=TOKEN, events=[...])` returns ordered samples. `request_file(OUTPUT, op="events", session=TOKEN, events=[...])` streams the same JSON reply to a file. A partial file is retained and an error is raised if interrupted. Server output, files, diagnostics and VCD conversion use streaming or disk-backed storage with bounded memory buffers. `run_file` streams encoded input/output files; `run_stream(N, ROWS, DELIVER)` consumes an iterator and calls `DELIVER` for each output row. The convenience `run` and `request` APIs return complete lists/objects and use memory proportional to their arguments and results. `run` accepts encoded text rows; JSON-object rows are accepted by the CLI.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
