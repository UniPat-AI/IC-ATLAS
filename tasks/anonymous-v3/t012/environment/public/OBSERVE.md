# Observe the circuit

## Ports

`probe info` returns the ordered public port names, directions and widths. The top module is `dut`.

| Direction | Port | Width | Offset | Function |
| --- | --- | ---: | ---: | --- |
| input | clk | 1 | 0 | Processing clock. |
| input | rst | 1 | 1 | Reset. |
| input | input1 | 128 | 2 | 128-bit plaintext or ciphertext block to process. |
| input | input2 | 1 | 130 | Valid strobe for the input block. |
| input | input3 | 256 | 131 | Encryption/decryption key, up to 256 bits. |
| input | input0 | 2 | 387 | Key-length selection. |
| input | input4 | 1 | 389 | Encryption/decryption operation selection. |
| output | output1 | 128 | 0 | 128-bit processed block. |
| output | output0 | 1 | 128 | Output-block valid strobe. |

## Operations, encoding and sampling

The top module is `dut`. Packed input and output rows use the port order and widths below. Each port value is most significant bit first. Offsets count characters from zero within the corresponding row.


Input rows have 390 characters and output rows have 129 characters, followed by LF. Characters are `0`, `1`, `x`, and `z`. A reference `x` bit is not scored; a candidate X/Z at a reference-defined bit fails.

At time zero every input pin is driven to 0. Row k is applied at `1 + 25*k` ns and sampled at `26 + 25*k` ns, with 1 ps precision. This describes the observation driver. It does not add an internal state initialization or an automatic pin sequence.

Run `probe info` for interface and current service state. `probe run FILE -o OUTPUT` starts a new chip and streams complete rows. `probe open` prints a session token. `probe step TOKEN FILE -o OUTPUT` continues that chip and simulation time. `probe sessions` lists recoverable tokens, `probe close TOKEN` closes one, and `probe close-all` closes sessions even while busy. `probe cancel` cancels an active batch run. A new run/open is rejected while the single chip is occupied. Recover a lost token with `probe sessions`; no idle or lifetime expiry resets a session.

Use `--vcd FILE` with run or step to write only the top-level input/output ports from those same returned rows. A step VCD retains its absolute row time; it contains only that segment. Conversion does not rerun the chip. If a run fails after returning samples, `-o OUTPUT` preserves those samples in `OUTPUT.partial` and leaves an existing OUTPUT unchanged. `probe encode FILE --direction input` reads JSON objects, one per line, with every input port present as an unsigned integer or a full-width `0b` string. `probe decode FILE --direction output` performs the reverse conversion. Use `-` for standard input.

The wire protocol is one LF-terminated JSON control object followed, when applicable, by the declared raw rows. A control object, including its LF, is at most 16777216 bytes. The service accepts `{"op":"info"}`, `{"op":"open"}`, `{"op":"sessions"}`, `{"op":"close","session":"TOKEN"}`, `{"op":"close-all"}`, and `{"op":"cancel"}`. Batch uses `{"op":"run","rows":N}`; step uses `{"op":"step","session":"TOKEN","rows":N}`. N is a positive integer. The service replies `{"ok":true,"ready":true}` before bulk upload, then complete output rows and a final JSON status with `ok` and `rows` (plus `session_rows` for step). Errors use `ok:false`, a code, and an error message. Invalid requests do not advance an existing chip.

There is one simultaneously live chip across batch and sessions. Bulk rows, returned samples, logs, query count, operation duration, upload duration, connected idle time and session lifetime have no cumulative cap or fixed timeout. Data are transferred with bounded memory and disk-backed streaming; filesystem and task execution limits still apply. Close/cancel and metadata requests remain available during long operations.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
