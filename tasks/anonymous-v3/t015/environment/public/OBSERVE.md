# Observe the circuit

## Ports

`probe info` returns the ordered public port names, directions and widths. The top module is `dut`.

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| `clk` | input | 1 | Processor/controller clock. |
| `rst` | input | 1 | Reset. |
| `input0` | input | 32 | Host command word controlling memory access and program execution. |
| `input1` | input | 32 | Host-command payload, including write data and command parameters. |
| `input2` | input | 32 | Read data returned on external memory port 0. |
| `input3` | input | 32 | Read data returned on external memory port 1. |
| `output0` | output | 1 | Floating-point emission strobe for the shared emission-data output. |
| `output1` | output | 32 | External memory port 0: read address. |
| `output2` | output | 1 | Integer emission strobe for the shared emission-data output. |
| `output3` | output | 32 | External memory port 0: write data. |
| `output4` | output | 32 | Shared emitted value; its interpretation is selected by the integer/float emission strobes. |
| `output5` | output | 1 | Host-command acknowledgement. |
| `output6` | output | 1 | Unused; always 0. |
| `output7` | output | 32 | External memory port 1: write data. |
| `output8` | output | 32 | Data returned to the host. |
| `output9` | output | 32 | External memory port 1: read address. |
| `output10` | output | 1 | External memory port 0: write enable. |
| `output11` | output | 1 | External memory port 1: write enable. |
| `output12` | output | 32 | External memory port 1: write address. |
| `output13` | output | 32 | External memory port 0: write address. |

## Operations, encoding and sampling

The submission top is `dut`. `probe info` reports the ordered input/output names, directions and widths. Bit 0 is the least significant bit of a bus.

The original Nangate cell model and its functional profile are in `/opt/chip/fixed-cells/`. Functional simulation uses `-g2012 -gno-specify -DTETRAMAX`, with NTC and RECREM undefined and no SDF annotation. The model retains unspecified storage until real input activity establishes state.

`probe` and the Python module `chipprobe` access only reference pins and never run a submission. There is no query budget. Use `probe info` to obtain the current interface and limits.

### Batch runs

`probe run STIMULUS [-o OUTPUT] [--decode] [--vcd FILE]` starts a fresh reference at time zero. Use `-` for standard input. Each data row has seven whitespace-separated fields: `RST INPUT0 INPUT1 INPUT2_L INPUT3_L INPUT2_H INPUT3_H`. RST is decimal 0 or 1; the other six fields are unsigned hexadecimal 32-bit words, optionally prefixed by `0x`. Empty lines and lines whose first byte is `#` are skipped.

For row r, the operation drives `clk=0`, `rst`=RST, `input0`=INPUT0, `input1`=INPUT1, `input2`=INPUT2_L, `input3`=INPUT3_L at 10r ns; samples at 10r+4 ns (L); drives `clk=1` at +5 ns; drives `input2`=INPUT2_H and `input3`=INPUT3_H at +6 ns; samples at +7 ns (H); then drives `clk=0` at +10 ns. The falling drive precedes the next row's input assignment even when both have the same timestamp. These are experiment operations, not inferred DUT requirements.

Each sample line is `ROW PHASE output0 output1 output2 output3 output4 output5 output6 output7 output8 output9 output10 output11 output12 output13`. ROW is decimal, PHASE is L or H, one-bit fields are binary digits or `x`/`z`, and 32-bit fields are eight lowercase hexadecimal digits or `x`/`z` digits. Every reference-defined output bit is compared at both observations; the probe reports undefined or unqualified bits as `x`. The reference preserves fixed-cell four-state values; candidate X/Z on a reference-defined bit fails. `--decode` renders known fields as integers and fields containing X/Z as strings in the sample radix; `--vcd` writes the input schedule and sampled outputs held between observations.

Batch input and output are streamed without a total byte, row, query or execution-time limit. Simulator diagnostics are written to private disk with bounded memory buffering. The task environment still has its assigned resource and overall time limits. Sessions and batch runs share exactly one chip-instance slot. An open session or active batch refuses every additional run or open before another model is constructed. Invalid input returns an error, preserves any samples already produced and makes the client exit with status 1. Closing the connection ends the run.

For long experiments, `probe run`, `run_file(input_path, output_path)` and `write_vcd_stream(...)` use file streams. The convenience `run(stimulus)` and `write_vcd(...)` accept already-materialized values; `run` returns the complete output in the caller’s memory. Python also provides `decode_sample(line)`, `encode_cycle(rst, input0, input1, input2_L, input3_L, input2_H, input3_H)` and `write_vcd(...)`. A failed run raises `chipprobe.RunError` with `.status` and partial `.output`.

### Sessions

`probe open INPUT_JSON` requires all six input values. `probe set TOKEN INPUT_JSON` changes any subset. Each JSON pin value is an unsigned integer that fits its documented width, or an exactly full-width string containing only `0` and `1`; JSON booleans, X and Z are rejected. `probe advance TOKEN N --unit UNIT` advances by a nonnegative integer in fs, ps, ns, us, ms or s. `probe read TOKEN` returns all current outputs and time in femtoseconds. Known outputs are unsigned integers; an output containing unknown or high-impedance bits is an exactly full-width binary string using `0`, `1`, `x` and `z`. The cumulative session time must fit an unsigned 64-bit count of femtoseconds (0 through 18446744073709551615). No inputs or clock transitions are supplied automatically; all six inputs are directly controllable. `probe close TOKEN` releases a session.

Python provides `chipprobe.Reference(initial_pins=...)` with `.set(**pins)`, `.advance(value, unit)`, `.read()`, `.events(steps)` and `.close()` and supports a context manager. Event objects use `op=drive` with pins, `op=advance` with fs, or `op=read`, in the supplied order.

Each session starts at time zero and retains the single shared chip-instance slot until explicit close and completed cleanup. There is no idle expiry. Environment values such as `PROBE_MAX_SESSIONS=16` cannot enlarge the capacity; `probe info` reports `max_instances: 1` and current occupancy. Recover session and active batch tokens with `probe sessions` or `chipprobe.sessions()` and close them with `probe close TOKEN`, `probe close-all` or `chipprobe.close_all()`. Close returns `closing: true` (or a closing count) promptly and may interrupt the selected session or batch; retry a new open/run after the session disappears from the list. A batch releases its slot after completion or disconnection and cleanup. Busy errors never evict an existing session.

A single control request line may contain at most 16 MiB. There is no request-receive, model-operation, connection-idle or session-lifetime deadline. Split larger event sequences into successive requests on the same session; this preserves the chip state. A rejected input or request leaves the session open; a model execution failure closes it. Metadata, listing and close requests remain available during a long model operation. Concurrent operations on the same session return a busy error instead of queuing. There is no lifetime query limit.

If cleanup fails, `probe sessions` keeps a neutral recovery token with `cleanup_pending: true` and `operation: "run"`. The chip slot stays reserved. Use `probe close TOKEN` or `probe close-all` to retry cleanup; the token remains available until the owned process group is fully reaped.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
