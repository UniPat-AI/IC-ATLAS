# Observe the circuit

## What you build

The reference is a chip made of two parts: a **core** and one **SRAM** (SRAM 0). You submit the core only, as a structural
netlist with top module `dut`. The SRAM is not part of your submission. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

## Core ports (your submission)

`probe info` returns these as `submission_interface`. Use exactly these ports, in this order.

| Port | Direction | Width | Function |
| --- | --- | --- | --- |
| `clk` | input | 1 | Packet-processing clock. |
| `rst` | input | 1 | Reset. |
| `input14` | input | 1 | Incoming Ethernet frame: header valid. |
| `input18` | input | 48 | Incoming Ethernet frame: destination MAC address. |
| `input20` | input | 48 | Incoming Ethernet frame: source MAC address. |
| `input32` | input | 16 | Incoming Ethernet frame: EtherType. |
| `input38` | input | 8 | Incoming Ethernet frame: payload byte. |
| `input31` | input | 1 | Incoming Ethernet frame: payload-byte valid. |
| `input27` | input | 1 | Incoming Ethernet frame: last payload byte. |
| `input10` | input | 1 | Incoming Ethernet frame: payload error indication. |
| `input33` | input | 1 | Outgoing Ethernet frame: header ready. |
| `input12` | input | 1 | Outgoing Ethernet frame: payload-byte ready. |
| `input0` | input | 1 | Outgoing IP packet supplied by the application: header valid. |
| `input35` | input | 6 | Outgoing IP packet supplied by the application: IP differentiated-services field. |
| `input19` | input | 2 | Outgoing IP packet supplied by the application: IP explicit-congestion field. |
| `input16` | input | 16 | Outgoing IP packet supplied by the application: IP packet length. |
| `input37` | input | 8 | Outgoing IP packet supplied by the application: IP time to live. |
| `input17` | input | 8 | Outgoing IP packet supplied by the application: IP protocol number. |
| `input8` | input | 32 | Outgoing IP packet supplied by the application: source IPv4 address. |
| `input39` | input | 32 | Outgoing IP packet supplied by the application: destination IPv4 address. |
| `input24` | input | 8 | Outgoing IP packet supplied by the application: payload byte. |
| `input43` | input | 1 | Outgoing IP packet supplied by the application: payload-byte valid. |
| `input40` | input | 1 | Outgoing IP packet supplied by the application: last payload byte. |
| `input41` | input | 1 | Outgoing IP packet supplied by the application: payload error indication. |
| `input34` | input | 1 | Incoming IP packet delivered to the application: header ready. |
| `input30` | input | 1 | Incoming IP packet delivered to the application: payload-byte ready. |
| `input6` | input | 1 | Outgoing UDP packet supplied by the application: header valid. |
| `input42` | input | 6 | Outgoing UDP packet supplied by the application: IP differentiated-services field. |
| `input7` | input | 2 | Outgoing UDP packet supplied by the application: IP explicit-congestion field. |
| `input29` | input | 8 | Outgoing UDP packet supplied by the application: IP time to live. |
| `input1` | input | 32 | Outgoing UDP packet supplied by the application: source IPv4 address. |
| `input4` | input | 32 | Outgoing UDP packet supplied by the application: destination IPv4 address. |
| `input9` | input | 16 | Outgoing UDP packet supplied by the application: UDP source port. |
| `input26` | input | 16 | Outgoing UDP packet supplied by the application: UDP destination port. |
| `input22` | input | 16 | Outgoing UDP packet supplied by the application: UDP datagram length. |
| `input3` | input | 16 | Outgoing UDP packet supplied by the application: UDP checksum. |
| `input13` | input | 8 | Outgoing UDP packet supplied by the application: payload byte. |
| `input11` | input | 1 | Outgoing UDP packet supplied by the application: payload-byte valid. |
| `input15` | input | 1 | Outgoing UDP packet supplied by the application: last payload byte. |
| `input23` | input | 1 | Outgoing UDP packet supplied by the application: payload error indication. |
| `input28` | input | 1 | Incoming UDP packet delivered to the application: header ready. |
| `input21` | input | 1 | Incoming UDP packet delivered to the application: payload-byte ready. |
| `input2` | input | 48 | Local MAC address. |
| `input5` | input | 32 | Local IPv4 address. |
| `input36` | input | 32 | Default-gateway IPv4 address. |
| `input44` | input | 32 | IPv4 subnet mask. |
| `input25` | input | 1 | Clear cached ARP address-resolution entries. |
| `sram0_rdata` | input | 10 | SRAM 0: read-data word returned to the core. |
| `output63` | output | 1 | Incoming Ethernet frame: header ready. |
| `output1` | output | 1 | Incoming Ethernet frame: payload-byte ready. |
| `output40` | output | 1 | Outgoing Ethernet frame: header valid. |
| `output69` | output | 48 | Outgoing Ethernet frame: destination MAC address. |
| `output31` | output | 48 | Outgoing Ethernet frame: source MAC address. |
| `output49` | output | 16 | Outgoing Ethernet frame: EtherType. |
| `output26` | output | 8 | Outgoing Ethernet frame: payload byte. |
| `output50` | output | 1 | Outgoing Ethernet frame: payload-byte valid. |
| `output45` | output | 1 | Outgoing Ethernet frame: last payload byte. |
| `output8` | output | 1 | Outgoing Ethernet frame: payload error indication. |
| `output10` | output | 1 | Outgoing IP packet supplied by the application: header ready. |
| `output54` | output | 1 | Outgoing IP packet supplied by the application: payload-byte ready. |
| `output35` | output | 1 | Incoming IP packet delivered to the application: header valid. |
| `output21` | output | 48 | Incoming IP packet delivered to the application: Ethernet destination MAC address. |
| `output14` | output | 48 | Incoming IP packet delivered to the application: Ethernet source MAC address. |
| `output0` | output | 16 | Incoming IP packet delivered to the application: EtherType. |
| `output36` | output | 4 | Incoming IP packet delivered to the application: IP version. |
| `output71` | output | 4 | Incoming IP packet delivered to the application: IP header length. |
| `output41` | output | 6 | Incoming IP packet delivered to the application: IP differentiated-services field. |
| `output24` | output | 2 | Incoming IP packet delivered to the application: IP explicit-congestion field. |
| `output13` | output | 16 | Incoming IP packet delivered to the application: IP packet length. |
| `output52` | output | 16 | Incoming IP packet delivered to the application: IP packet identification. |
| `output33` | output | 3 | Incoming IP packet delivered to the application: IP fragmentation flags. |
| `output44` | output | 13 | Incoming IP packet delivered to the application: IP fragment offset. |
| `output3` | output | 8 | Incoming IP packet delivered to the application: IP time to live. |
| `output22` | output | 8 | Incoming IP packet delivered to the application: IP protocol number. |
| `output32` | output | 16 | Incoming IP packet delivered to the application: IP header checksum. |
| `output72` | output | 32 | Incoming IP packet delivered to the application: source IPv4 address. |
| `output39` | output | 32 | Incoming IP packet delivered to the application: destination IPv4 address. |
| `output2` | output | 8 | Incoming IP packet delivered to the application: payload byte. |
| `output47` | output | 1 | Incoming IP packet delivered to the application: payload-byte valid. |
| `output19` | output | 1 | Incoming IP packet delivered to the application: last payload byte. |
| `output42` | output | 1 | Incoming IP packet delivered to the application: payload error indication. |
| `output17` | output | 1 | Outgoing UDP packet supplied by the application: header ready. |
| `output65` | output | 1 | Outgoing UDP packet supplied by the application: payload-byte ready. |
| `output29` | output | 1 | Incoming UDP packet delivered to the application: header valid. |
| `output15` | output | 48 | Incoming UDP packet delivered to the application: Ethernet destination MAC address. |
| `output11` | output | 48 | Incoming UDP packet delivered to the application: Ethernet source MAC address. |
| `output61` | output | 16 | Incoming UDP packet delivered to the application: EtherType. |
| `output18` | output | 4 | Incoming UDP packet delivered to the application: IP version. |
| `output60` | output | 4 | Incoming UDP packet delivered to the application: IP header length. |
| `output7` | output | 6 | Incoming UDP packet delivered to the application: IP differentiated-services field. |
| `output55` | output | 2 | Incoming UDP packet delivered to the application: IP explicit-congestion field. |
| `output38` | output | 16 | Incoming UDP packet delivered to the application: IP packet length. |
| `output23` | output | 16 | Incoming UDP packet delivered to the application: IP packet identification. |
| `output27` | output | 3 | Incoming UDP packet delivered to the application: IP fragmentation flags. |
| `output4` | output | 13 | Incoming UDP packet delivered to the application: IP fragment offset. |
| `output28` | output | 8 | Incoming UDP packet delivered to the application: IP time to live. |
| `output20` | output | 8 | Incoming UDP packet delivered to the application: IP protocol number. |
| `output58` | output | 16 | Incoming UDP packet delivered to the application: IP header checksum. |
| `output66` | output | 32 | Incoming UDP packet delivered to the application: source IPv4 address. |
| `output43` | output | 32 | Incoming UDP packet delivered to the application: destination IPv4 address. |
| `output12` | output | 16 | Incoming UDP packet delivered to the application: UDP source port. |
| `output51` | output | 16 | Incoming UDP packet delivered to the application: UDP destination port. |
| `output67` | output | 16 | Incoming UDP packet delivered to the application: UDP datagram length. |
| `output70` | output | 16 | Incoming UDP packet delivered to the application: UDP checksum. |
| `output6` | output | 8 | Incoming UDP packet delivered to the application: payload byte. |
| `output57` | output | 1 | Incoming UDP packet delivered to the application: payload-byte valid. |
| `output59` | output | 1 | Incoming UDP packet delivered to the application: last payload byte. |
| `output68` | output | 1 | Incoming UDP packet delivered to the application: payload error indication. |
| `output34` | output | 1 | IP receive engine busy. |
| `output30` | output | 1 | IP transmit engine busy. |
| `output37` | output | 1 | UDP receive engine busy. |
| `output16` | output | 1 | UDP transmit engine busy. |
| `output56` | output | 1 | IP receive error: header ended prematurely. |
| `output25` | output | 1 | IP receive error: payload ended prematurely. |
| `output64` | output | 1 | IP receive error: invalid header. |
| `output46` | output | 1 | IP receive error: invalid header checksum. |
| `output48` | output | 1 | IP transmit error: payload ended prematurely. |
| `output5` | output | 1 | IP transmit error: ARP resolution failed. |
| `output53` | output | 1 | UDP receive error: header ended prematurely. |
| `output62` | output | 1 | UDP receive error: payload ended prematurely. |
| `output9` | output | 1 | UDP transmit error: payload ended prematurely. |
| `sram0_we` | output | 1 | SRAM 0: write enable. |
| `sram0_re` | output | 1 | SRAM 0: read enable. |
| `sram0_waddr` | output | 11 | SRAM 0: write word address. |
| `sram0_raddr` | output | 11 | SRAM 0: read word address. |
| `sram0_wdata` | output | 10 | SRAM 0: write-data word. |

`sram0_we`, `sram0_re`, `sram0_waddr`, `sram0_raddr` and `sram0_wdata` are the core's requests to SRAM 0; `sram0_rdata` is
the SRAM's read data coming back into the core. All other ports are the chip's functional ports.

## SRAM 0

| Parameter | Value |
| --- | --- |
| Model | `sram_dp` |
| `WORDS` | 2048 |
| `ABITS` | 11 |
| `WIDTH` | 10 |
| `INIT_ZERO` | 0 |
| Clock | `clk` (rising edge) |
| Pins | `clk`←`clk`, `we`←`sram0_we`, `re`←`sram0_re`, `waddr`←`sram0_waddr`, `raddr`←`sram0_raddr`, `wdata`←`sram0_wdata`, `rdata`→`sram0_rdata` |

Behavior rules for `sram_dp`:

```
Synchronous dual-port SRAM: one write port and one read port, both on the rising edge of the same clock clk.
At every rising edge of clk:
  - write: if we = 1, word waddr takes wdata (the whole word; there is no write mask). If we is 0 or unknown, no word
    is written. A write to an unknown address, or to an address at or above WORDS, changes no word.
  - read: if re = 1, rdata takes word raddr. If re is 0 or unknown, rdata keeps its value. A read of an unknown
    address, or of an address at or above WORDS, returns all X.
  - a read of the word that is written at the same edge returns the old word (the value before the write).
rdata changes only at rising edges of clk and holds its value between them; a write never changes rdata by itself.
Contents start unknown (all X), or all 0 when INIT_ZERO = 1. rdata starts unknown (all X). There is no reset pin:
neither the contents nor rdata are cleared while the rest of the chip is reset.
```

Out-of-range rule: every 11-bit address names one of the 2048 words, so no address is out of range. Initial contents:
unknown (`INIT_ZERO` = 0).

## Observing the reference

The reference you probe is the whole chip (core plus SRAM). You drive only its functional inputs. You observe its
functional outputs and every SRAM 0 pin, including `sram0_rdata`.

`probe info` returns `interface`: its inputs are the functional inputs (`clk`, `rst`, `input0`..`input44`), and its
outputs are the 73 functional outputs followed by `sram0_we`, `sram0_re`, `sram0_waddr`, `sram0_raddr`, `sram0_wdata`
and `sram0_rdata`. It also returns `submission_interface`, `srams`, `batch_output_fields` and `output_masks`.

## Operations, encoding and sampling

The `probe` client accesses the private reference through its mounted Unix socket. Run `probe info` to obtain the interface, timing units, capacity, and current service status.

It runs one precompiled circuit instance at a time.

Run `probe info` for the input and output maps in their encoding order. All vectors below are unsigned bit vectors.


`probe open JSON` creates a session from a complete input-pin object. Each value is a width-fitting nonnegative integer or a full-width lowercase `01xz` string. `probe set SESSION JSON` updates named input pins. `probe advance SESSION VALUE --unit fs|ps|ns|us|ms|s` advances time; `probe read SESSION` samples outputs; `probe close SESSION` ends the session. Native time values are nonnegative integers in femtoseconds, below the simulator 64-bit time bound.

For native sessions, public input declarations initially hold zero; the complete explicit initial input object is assigned at time zero before the first settled sample. Subsequent pin changes are applied together and settled at the current time. A native session adds no automatic input transitions.

`probe sessions` lists live sessions. `probe close-all` closes them, including sessions left behind after a client exits. At most 1 session can remain open. Sessions persist until explicitly closed or the reference service stops; cumulative queries are unlimited. A full service refuses another open request until a session is closed.

`probe run FILE [-o OUTPUT] [--decode] [--vcd FILE]` starts a fresh row replay. Its input has one field for every
input except `clk`, in interface input order; every field is lowercase hexadecimal, exactly ceil(width/4) digits with
zero high padding. A line may instead be a JSON object of changed row input pins; omitted pins retain their preceding
values, initially zero. Blank lines and lines beginning with `#` are ignored. `--decode` renders output rows as JSON;
otherwise each output field is a full-width `01xz` string.

For row replay, public input declarations initially hold zero. Each row assigns all non-clock input fields at the row
boundary, samples all outputs 4 ns later, assigns `clk=1` at 5 ns, samples the SRAM 0 pins again at 9 ns, and assigns
`clk=0` at 10 ns. The next row assignments follow that final assignment in the same active scheduling group; the final
falling assignment is retained. These are observation transport operations.

Each output row has 84 fields:

| Field | Signal | Width | Sampled |
| --- | --- | --- | --- |
| 1 | `output63` | 1 | 4 ns |
| 2 | `output1` | 1 | 4 ns |
| 3 | `output40` | 1 | 4 ns |
| 4 | `output69` | 48 | 4 ns |
| 5 | `output31` | 48 | 4 ns |
| 6 | `output49` | 16 | 4 ns |
| 7 | `output26` | 8 | 4 ns |
| 8 | `output50` | 1 | 4 ns |
| 9 | `output45` | 1 | 4 ns |
| 10 | `output8` | 1 | 4 ns |
| 11 | `output10` | 1 | 4 ns |
| 12 | `output54` | 1 | 4 ns |
| 13 | `output35` | 1 | 4 ns |
| 14 | `output21` | 48 | 4 ns |
| 15 | `output14` | 48 | 4 ns |
| 16 | `output0` | 16 | 4 ns |
| 17 | `output36` | 4 | 4 ns |
| 18 | `output71` | 4 | 4 ns |
| 19 | `output41` | 6 | 4 ns |
| 20 | `output24` | 2 | 4 ns |
| 21 | `output13` | 16 | 4 ns |
| 22 | `output52` | 16 | 4 ns |
| 23 | `output33` | 3 | 4 ns |
| 24 | `output44` | 13 | 4 ns |
| 25 | `output3` | 8 | 4 ns |
| 26 | `output22` | 8 | 4 ns |
| 27 | `output32` | 16 | 4 ns |
| 28 | `output72` | 32 | 4 ns |
| 29 | `output39` | 32 | 4 ns |
| 30 | `output2` | 8 | 4 ns |
| 31 | `output47` | 1 | 4 ns |
| 32 | `output19` | 1 | 4 ns |
| 33 | `output42` | 1 | 4 ns |
| 34 | `output17` | 1 | 4 ns |
| 35 | `output65` | 1 | 4 ns |
| 36 | `output29` | 1 | 4 ns |
| 37 | `output15` | 48 | 4 ns |
| 38 | `output11` | 48 | 4 ns |
| 39 | `output61` | 16 | 4 ns |
| 40 | `output18` | 4 | 4 ns |
| 41 | `output60` | 4 | 4 ns |
| 42 | `output7` | 6 | 4 ns |
| 43 | `output55` | 2 | 4 ns |
| 44 | `output38` | 16 | 4 ns |
| 45 | `output23` | 16 | 4 ns |
| 46 | `output27` | 3 | 4 ns |
| 47 | `output4` | 13 | 4 ns |
| 48 | `output28` | 8 | 4 ns |
| 49 | `output20` | 8 | 4 ns |
| 50 | `output58` | 16 | 4 ns |
| 51 | `output66` | 32 | 4 ns |
| 52 | `output43` | 32 | 4 ns |
| 53 | `output12` | 16 | 4 ns |
| 54 | `output51` | 16 | 4 ns |
| 55 | `output67` | 16 | 4 ns |
| 56 | `output70` | 16 | 4 ns |
| 57 | `output6` | 8 | 4 ns |
| 58 | `output57` | 1 | 4 ns |
| 59 | `output59` | 1 | 4 ns |
| 60 | `output68` | 1 | 4 ns |
| 61 | `output34` | 1 | 4 ns |
| 62 | `output30` | 1 | 4 ns |
| 63 | `output37` | 1 | 4 ns |
| 64 | `output16` | 1 | 4 ns |
| 65 | `output56` | 1 | 4 ns |
| 66 | `output25` | 1 | 4 ns |
| 67 | `output64` | 1 | 4 ns |
| 68 | `output46` | 1 | 4 ns |
| 69 | `output48` | 1 | 4 ns |
| 70 | `output5` | 1 | 4 ns |
| 71 | `output53` | 1 | 4 ns |
| 72 | `output62` | 1 | 4 ns |
| 73 | `output9` | 1 | 4 ns |
| 74 | `sram0_we` | 1 | 4 ns |
| 75 | `sram0_re` | 1 | 4 ns |
| 76 | `sram0_waddr` | 11 | 4 ns |
| 77 | `sram0_raddr` | 11 | 4 ns |
| 78 | `sram0_wdata` | 10 | 4 ns |
| 79 | `sram0_we@9ns` | 1 | 9 ns |
| 80 | `sram0_re@9ns` | 1 | 9 ns |
| 81 | `sram0_waddr@9ns` | 11 | 9 ns |
| 82 | `sram0_raddr@9ns` | 11 | 9 ns |
| 83 | `sram0_wdata@9ns` | 10 | 9 ns |
| 84 | `sram0_rdata@9ns` | 10 | 9 ns |

Fields 1–83 have the layout of the hidden test traces. Field 84 is the SRAM read data after the row's rising edge: it is
exactly the value the hidden tests drive into `sram0_rdata` at 6 ns of that row.

Masks. A reported `x` is not compared; the same rules are applied to the hidden traces:
- in each sample, `sram0_waddr` and `sram0_wdata` report `x` unless `sram0_we` is 1, and `sram0_raddr` reports `x` unless
  `sram0_re` is 1;
- `output40` = 0 makes `output69`, `output31`, `output49` report `x`.
- `output50` = 0 makes `output26`, `output45`, `output8` report `x`.
- `output35` = 0 makes `output21`, `output14`, `output0`, `output36`, `output71`, `output41`, `output24`, `output13`, `output52`, `output33`, `output44`, `output3`, `output22`, `output32`, `output72`, `output39` report `x`.
- `output47` = 0 makes `output2`, `output19`, `output42` report `x`.
- `output29` = 0 makes `output15`, `output11`, `output61`, `output18`, `output60`, `output7`, `output55`, `output38`, `output23`, `output27`, `output4`, `output28`, `output20`, `output58`, `output66`, `output43`, `output12`, `output51`, `output67`, `output70` report `x`.
- `output57` = 0 makes `output6`, `output59`, `output68` report `x`.

These functional rules apply only when the enable is exactly 0; an unknown enable keeps the data. Session reads apply
the same rules to the live pins. The hidden traces can mark further bits as `x` that the probe still shows; those bits
are not compared.

## How the hidden tests replay your core

Hidden tests drive your core alone, without the SRAM. Each hidden row gives the functional inputs, driven at the row
boundary, and the recorded SRAM read data, driven into `sram0_rdata` 1 ns after the rising edge (at 6 ns). Your core's
outputs are compared at 4 ns (all outputs) and its SRAM requests again at 9 ns, against the reference's
fields 1–83 above. To turn a probe run into such a test, take its input rows and add field 84 of each output row as the
row's `sram0_rdata`.

Outputs preserve X/Z. A reference X/Z bit is undefined for functional comparison. The reference service keeps independent state for each session and starts a new model for every batch.

The public service has one shared chip-instance reservation. An open session holds it until close or explicit recovery. While it is occupied, another open or run returns a busy error; a batch upload/run also holds the reservation until its model is cleaned up. `info`, `sessions`, and explicit `close`/`close-all` remain available during long operations. A concurrent operation on the same session can report busy. Listing sessions recovers a lost token and lists an active batch's token and status. `close TOKEN` or `close-all` requests cancellation; the reservation is released only after the owned model is reaped. Disconnecting an active operation or batch also cancels it; an idle session persists if its client exits, and can be recovered through `sessions`. The instance limit is fixed at 1 and cannot be increased by environment configuration. Closing and reopening a session, or starting another batch, creates a fresh model with no state inherited from the preceding instance.

If construction cleanup fails, `sessions` lists a `cleanup_pending` token and the shared instance remains busy. Retry `close TOKEN` or `close-all`; capacity is released only after the owned child has been reaped.

Python scripts may import `chipprobe`. `row_fields(interface)` lists the 84 batch output fields. `Reference(initial_pins)` supports `set(**pins)`, `advance(value, unit='ps')`, `read()`, `close()`, and context-manager cleanup. `sessions()` and `close_all()` provide recovery. `request(op='events', session=TOKEN, events=[...])` groups existing `drive`, `advance`, and `read` operations in order, without adding samples; further control requests continue the same state and time. Split a larger experiment across control requests. `request_to_file(output, **payload)` streams the raw JSON response to a binary file or path and returns its byte count; check the response's `ok` field in that file. The server spools grouped samples to disk and streams the response. `request` is a convenience API that retains its complete decoded response in client memory.

`run(rows)` returns all output rows in a client-side list. `run_stream(rows, deliver)` spools its input iterable to disk and calls `deliver(row)` for each output without retaining the batch; `run_file(stimulus, output)` uses files and returns the row count. These APIs and the CLI use the same row samples. File replay and VCD conversion process rows incrementally. File comments and spacing are consumed in chunks; their cumulative length is not a control-request limit. Meaningful typed fields and decoded JSON values must fit their declared port widths. Diagnostic logs stream to disk with bounded memory buffers and have no fixed cumulative log-size cap. `encode_row`, `decode_inputs`, and `decode_row` use the ordered interface returned by `probe info`.

`--vcd` and `write_vcd` convert the input rows and output samples from that same run. They include only public ports under `dut`; output changes are recorded at the documented sample times. Values between samples are a held display of observations. The final clock assignment at the end of the last row is included. No additional simulation is performed.

Failed batch cleanup is listed by `probe sessions` with `cleanup_pending: true` and `operation: "run"`. Its reservation remains occupied until `probe close TOKEN` or `probe close-all` confirms the owned model process has been reaped. A failed recovery keeps the token available for retry.

`--vcd` and `write_vcd` convert the input rows and output samples from that same run. They include the public pins under
`dut`: `clk`, the inputs, the functional outputs and the SRAM 0 pins. The 4 ns fields are shown at 4 ns and the 9 ns fields
at 9 ns of each row. Values between samples are a held display of observations. The final clock assignment at the end of
the last row is included. No additional simulation is performed.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
