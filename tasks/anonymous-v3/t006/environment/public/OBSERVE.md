# Observe the circuit

## Ports

`probe info` returns the ordered public port names, directions and widths. The top module is `dut`.

| Direction | Port | Width | Function |
|---|---|---| --- |
| input | `clk` | 1 | Processor clock. |
| input | `rst` | 1 | Processor reset. |
| input | `input4` | 1 | External cluster clock-enable input; unused in this standalone configuration. |
| input | `input9` | 1 | Test-mode override of clock gating. |
| input | `input14` | 32 | Boot program address. |
| input | `input5` | 32 | Initial machine trap-vector base address. |
| input | `input2` | 32 | Entry address when the processor enters debug mode. |
| input | `input8` | 32 | Processor hardware-thread identifier. |
| input | `input0` | 32 | Exception-handler address while in debug mode. |
| input | `input6` | 1 | Instruction-memory request grant. |
| input | `input12` | 1 | Instruction-memory response-data valid. |
| input | `input13` | 32 | Instruction-memory response word. |
| input | `input11` | 1 | Data-memory request grant. |
| input | `input3` | 1 | Data-memory response-data valid. |
| input | `input7` | 32 | Data-memory response word. |
| input | `input1` | 32 | Interrupt request vector. |
| input | `input10` | 1 | External request to enter debug mode. |
| input | `input15` | 1 | Enable instruction fetching. |
| output | `output1` | 1 | Instruction-memory request. |
| output | `output4` | 32 | Instruction-memory byte address. |
| output | `output12` | 1 | Data-memory request. |
| output | `output2` | 1 | Data-memory write select. |
| output | `output11` | 4 | Byte enables for the data-memory transaction. |
| output | `output5` | 32 | Data-memory byte address. |
| output | `output10` | 32 | Data-memory write word. |
| output | `output3` | 1 | Interrupt acknowledgement. |
| output | `output7` | 5 | Identifier of the acknowledged interrupt. |
| output | `output6` | 1 | Debug status indicating that the processor has been reset. |
| output | `output8` | 1 | Debug status: processor running. |
| output | `output0` | 1 | Debug status: processor halted. |
| output | `output9` | 1 | Processor sleep/clock-gating status. |

## Operations, encoding and sampling

Provide top module `dut` with exactly these unsigned packed ports; width 1 is scalar.


`probe info` reports the schema and service limits. `probe open JSON` creates an independent session at time 0; JSON supplies every input as a width-fitting integer. Use `probe set SESSION JSON`, `probe advance SESSION INTEGER --unit ns`, `probe read SESSION`, and `probe close SESSION`. JSON `-` reads stdin. Time units are fs, ps, ns, us, ms or s; values are nonnegative integers. Absolute simulation time must remain at most 18446744073709551615 fs, including after unit conversion and cumulative advances. Reads return `time_fs` and all outputs. Defined output values are integers; an output with undefined bits is a full-width bit string containing x or z. Sets settle at the current time. Advance does not drive pins; read does not drive pins. The caller supplies every transition.

At most 1 session may be open; there is no idle expiry or query quota. A full service returns an error; close sessions to release slots. Process/thread/memory exhaustion can also reject an open. `probe sessions` lists tokens; `probe close-all` closes your sessions. All operations in a session act on that same instance until close. Independent sessions share no state. Python `chipprobe.Reference`, `Reference.events`, `chipprobe.sessions()` and `chipprobe.close_all()` expose the same operations.

### Complete input replay

`probe run STIMULUS [-o OUTPUT]` executes one independent fresh reference process from time 0. STIMULUS is a path or `-` for stdin. ASCII events contain one space between fields and a final newline:

```text
D <time_fs> <input1_bits> ... <last_input_bits>
R <time_fs>
```

The input order is the table above; each word contains exactly its declared width of 0/1 characters, most significant bit first. D supplies every input. R requests a sample. Times are absolute femtoseconds written as canonical decimal integers (0 or digits without a leading zero), at most 18446744073709551615. They never decrease, and the first event is D at 0. Equal-time operations retain file order, settling after each D. Every R returns one line in output-port order:

```text
R <time_fs> <output1_bits> ... <last_output_bits>
```

Outputs use width-fitting binary words; undefined reference bits appear as x. Hidden test cases compare every defined reference bit; candidate X/Z at a defined reference bit is a mismatch. The same output-bit projection is used in raw, JSON, JSONL, session, decoded, and VCD observations. `--decode` gives JSON samples; `--vcd FILE` writes only top-level driven inputs and sampled outputs from this same run. Outputs hold the most recently returned sample between sample times; this is a sampled trace, not continuous observation. `-o` writes the received samples, including a partial result if the run fails; otherwise samples stream to stdout. Failure exits 1 with a diagnostic.

The optional JSON row API expands each row into a 10 ns interval: D with clk=0 at its start, R at +4 ns, D with clk=1 at +5 ns; the following row starts with a clk=0 D retaining previous inputs, then that row's input update at the same time. A final D supplies clk=0. Row0 supplies all other inputs, later rows supply changes. This describes API expansion only. Explicit event input allows callers to supply the complete schedule. Python `chipprobe.iter_row_events`, `row_events`, `encode_drive`, `encode_read`, `run_stream`, `run`, `run_file`, `decode_sample` and `write_vcd` expose these file operations. `iter_row_events` and `run_stream` yield records; `run_file(..., output=PATH, collect=False)` streams samples to a file and returns their count. The convenience `row_events` and `run` return complete lists, and `run_file` also collects by default; their returned collections use memory proportional to the results.

A single JSON/control request, including its final newline, may contain at most 16 MiB (16777216 bytes). Larger event sequences use the file/stream API, or multiple control requests in the same session. Oversized or invalid control requests leave an existing session unchanged. There is no cumulative file, sample, event, query or log limit, and no individual replay, operation, receive, connected-idle or session-lifetime deadline. Format widths and the absolute time range above still apply. `info` reports the removed limits as null. At most 1 batch run may reserve the instance, sharing capacity with the open session. `--no-wait` returns busy immediately; otherwise the client waits for capacity without a deadline. Legacy `--wait 0` also returns busy immediately, while other `--wait` values no longer impose a deadline. Interrupting or disconnecting a batch client cancels its run. `probe info` lists active batch tokens; `probe cancel TOKEN` requests cancellation. Capacity becomes available after the owned model is fully reaped. Invalid batch input fails before model execution. Reference session and batch operations use the same private reference model.

Minimal command:

```sh
probe info
```

Batch execution and stateful open/set/advance operations use one execution slot, under the same single-instance reservation. A busy open/set/advance returns an error before applying that operation; it may be retried. Reading a session returns its settled snapshot and uses no execution slot.

The public service has one shared chip-instance reservation. An open session holds it until close, explicit recovery, or a reported model failure. While it is occupied, another open or run returns a busy error; a batch upload/run also holds the reservation until its model is cleaned up. `info`, `sessions`, explicit `close`/`close-all`, and batch `cancel` remain available during long operations. Listing sessions recovers a lost token; closing the listed session releases its reservation. A malformed request never evicts an unrelated active session. The instance limit is fixed at 1 and cannot be increased by environment configuration.

If session construction or cleanup fails, `sessions` lists a `cleanup_pending` token and the shared instance remains busy. Retry `close TOKEN` or `close-all`; capacity is released only after the owned child has been reaped.


A batch cleanup failure retains its token in `info` and keeps the instance busy; retry `probe cancel TOKEN`. Python `chipprobe.cancel(TOKEN)` exposes the same operation. File input, streamed samples and VCD conversion use bounded buffers; a slow connected transfer applies backpressure without expiring.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
