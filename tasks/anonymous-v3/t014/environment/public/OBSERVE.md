# Observe the circuit

## Ports

`probe info` returns the ordered public port names, directions and widths. The top module is `dut`.

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| `clk` | input | 1 | DMA/bus clock. |
| `rst` | input | 1 | Reset. |
| `input5` | input | 32 | Wishbone port 0: slave write data. |
| `input0` | input | 32 | Wishbone port 0: slave byte address. |
| `input6` | input | 4 | Wishbone port 0: slave byte selects. |
| `input9` | input | 1 | Wishbone port 0: slave write select. |
| `input12` | input | 1 | Wishbone port 0: slave bus-cycle qualifier. |
| `input11` | input | 1 | Wishbone port 0: slave request strobe. |
| `input19` | input | 32 | Wishbone port 0: master read-response data. |
| `input21` | input | 1 | Wishbone port 0: master transaction acknowledgement. |
| `input4` | input | 1 | Wishbone port 0: master error response. |
| `input15` | input | 1 | Wishbone port 0: master retry response. |
| `input13` | input | 32 | Wishbone port 1: slave write data. |
| `input22` | input | 32 | Wishbone port 1: slave byte address. |
| `input10` | input | 4 | Wishbone port 1: slave byte selects. |
| `input3` | input | 1 | Wishbone port 1: slave write select. |
| `input1` | input | 1 | Wishbone port 1: slave bus-cycle qualifier. |
| `input2` | input | 1 | Wishbone port 1: slave request strobe. |
| `input16` | input | 32 | Wishbone port 1: master read-response data. |
| `input18` | input | 1 | Wishbone port 1: master transaction acknowledgement. |
| `input7` | input | 1 | Wishbone port 1: master error response. |
| `input17` | input | 1 | Wishbone port 1: master retry response. |
| `input14` | input | 31 | DMA request vector, one bit per channel. |
| `input8` | input | 31 | Per-channel request to advance to the next descriptor. |
| `input20` | input | 31 | Per-channel transfer restart request. |
| `output17` | output | 32 | Wishbone port 0: slave read-response data. |
| `output0` | output | 1 | Wishbone port 0: slave transaction acknowledgement. |
| `output14` | output | 1 | Wishbone port 0: slave error response. |
| `output11` | output | 1 | Wishbone port 0: slave retry response. |
| `output5` | output | 32 | Wishbone port 0: master write data. |
| `output10` | output | 32 | Wishbone port 0: master byte address. |
| `output3` | output | 4 | Wishbone port 0: master byte selects. |
| `output13` | output | 1 | Wishbone port 0: master write select. |
| `output15` | output | 1 | Wishbone port 0: master bus-cycle qualifier. |
| `output21` | output | 1 | Wishbone port 0: master request strobe. |
| `output4` | output | 32 | Wishbone port 1: slave read-response data. |
| `output8` | output | 1 | Wishbone port 1: slave transaction acknowledgement. |
| `output22` | output | 1 | Wishbone port 1: slave error response. |
| `output9` | output | 1 | Wishbone port 1: slave retry response. |
| `output16` | output | 32 | Wishbone port 1: master write data. |
| `output18` | output | 32 | Wishbone port 1: master byte address. |
| `output7` | output | 4 | Wishbone port 1: master byte selects. |
| `output1` | output | 1 | Wishbone port 1: master write select. |
| `output19` | output | 1 | Wishbone port 1: master bus-cycle qualifier. |
| `output2` | output | 1 | Wishbone port 1: master request strobe. |
| `output12` | output | 31 | Per-channel DMA request acknowledgement. |
| `output20` | output | 1 | Interrupt output A. |
| `output6` | output | 1 | Interrupt output B. |

## Operations, encoding and sampling

One shared chip-model slot serves all supported operations.

Top module: `dut`. `probe info` returns the complete ordered interface, including port names, directions and widths. Use its input/output insertion order.

### Batch encoding and time

Decimal rows list every input other than the transport-managed `clk` in interface insertion order, separated by exactly one space. JSON rows instead update previous input values, initially zero; omit `clk` because the batch transport manages it. Integer and binary-string values are width-sized encodings. Output rows concatenate all output fields in interface insertion order as MSB-first binary strings, with lowercase `x` for unknown reference bits.

Batch models statically initialize every input pin to zero before any time-zero operations. A falling transition and the following row assignment share one active time boundary, with no intermediate sample. For row `k`, the transport applies serialized values and `clk=0` at `10*k ns`, samples every output at `10*k+4 ns`, sets `clk=1` at `10*k+5 ns`, and sets `clk=0` at `10*k+10 ns`. The same schedule is used for scoring.

### Commands and lifecycle

```sh
probe info
```

`probe info` reports the complete interface, one shared chip-instance reservation for sessions and batch runs. All queries are local, with no cumulative call quota. `probe run STIMULUS -o OUTPUT` starts a fresh model; `--decode` decodes fields and `--vcd PATH` exports the input rows and sampled output rows as a port-only waveform. One JSON/control request, including its terminating newline, is limited to 16777216 bytes (16 MiB). Oversized controls are rejected before execution and do not change an existing session. A batch stimulus is streamed separately and has no cumulative file, row, output or log quota. Probe operations, uploads, downloads and connected idle periods have no execution or inactivity deadline. One batch or open session may hold the chip instance; excess concurrent model operations receive an explicit busy error. Each batch closes its model on completion, explicit cancellation, disconnection or failure.

Persistent operations: `probe open`, `probe set TOKEN JSON`, `probe advance TOKEN AMOUNT --unit UNIT`, `probe read TOKEN`, `probe close TOKEN`. Python provides `chipprobe.request(op=...)` and `chipprobe.Reference(initial_pins=...)` with `set`, `advance`, `read` and context-manager cleanup. Raw sessions start at time zero with unspecified input bits unknown; set/read settle at the current time. `advance` accepts nonnegative integer fs/ps/ns/us/ms/s up to 2^64-1 total femtoseconds. Input values are width-sized integers or 0/1 strings. Returned outputs are integers when known, otherwise strings containing x/z. Raw sessions apply only explicit pin/time operations; the batch schedule is not inserted.

When the single instance is occupied, another open or run returns busy=true without creating a second model. Idle sessions remain alive until explicitly closed; losing the client that created an idle session does not reset its experiment. Recover a lost token with `probe sessions`; close one abandoned session with `probe close TOKEN`, or explicitly close this task's sessions with `probe close-all`. A rejected request does not change the active session. There is no automatic idle timeout or session lifetime limit. A disconnected active operation is cancelled and its owned model is reaped; a session with no active operation remains available after its client exits. Use context managers or finally blocks and explicit recovery after a killed client. The service owns and reaps model processes. An open session holds the shared reservation until close; batch upload and execution hold that same reservation through cleanup.

Write your own testbench and use the native EDA tools for your submitted netlist. The probe client executes only the private reference.

The instance limit is fixed at 1; capacity environment settings other than 1 are rejected at startup. `info`, `sessions` and explicit close/close-all remain available while the instance is occupied. A failed open reply is cleaned up. Explicit close cancels active work, including a batch upload listed by its token; failure or disconnection releases capacity only after the owned processes are reaped. Cleanup failures retain the token and busy reservation for an explicit retry.

If construction cleanup fails, `sessions` lists a `cleanup_pending` token and the shared instance remains busy. Retry `close TOKEN` or `close-all`; capacity is released only after the owned child has been reaped.

The VCD records only these public ports at the documented batch drive and sample times. It is a sampled record; intermediate output transitions are not reconstructed. Reference `x` bits are exempt from functional comparison; candidate X/Z at a reference-defined bit fails.

A batch whose process cleanup fails is listed by `probe sessions` with `cleanup_pending: true` and `operation: "run"`. Its model slot remains reserved. Use `probe close TOKEN` or `probe close-all` to retry cleanup; the slot is released only after the owned process is confirmed reaped. A failed recovery preserves the token for another retry.

Long experiments can use multiple ordered `events` control requests on the same session; each request remains within the single-control limit and continues the same state and time. `info` reports removed cumulative and timing limits as JSON `null`. `info`, `sessions`, `close` and `close-all` remain available during slow transfers and long model operations.

`chipprobe.run_file` and `probe run` stream files through bounded buffers; VCD conversion also reads rows incrementally. `chipprobe.request_file(OUTPUT, op=..., ...)` writes a large JSON response directly to a binary file. The convenience `chipprobe.request`/`chipprobe.run` APIs return complete Python objects/lists and use memory proportional to those returned objects. Simulator diagnostics and long response spools use private disk storage; they do not impose a cumulative log cap. The task itself retains its overall execution and physical-resource limits.

Blank and `#` comment lines in bulk stimulus files are skipped incrementally without a line-size quota. Decimal rows are constrained by their public field widths and syntax. A JSON input record remains limited to 16777216 UTF-8 bytes including its terminating newline.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
