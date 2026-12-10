# Observe the circuit

## What the probe runs

The probe runs a fixed reference chip: the circuit to reconstruct, called the core, plus ten synchronous SRAMs named `sram0` to `sram9`. You drive the core's functional inputs only. Every output row reports the core's functional outputs and every SRAM interface signal: the requests the core sends to each SRAM and the read data each SRAM returns.

Submit the core alone, as top module `dut`, without the SRAMs. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

## Ports of `dut`

Inputs:

| Name | Width | Function |
| --- | --- | --- |
| `clk` | 1 | Stream-processing clock. |
| `rst` | 1 | Reset. |
| `input1` | 1 | Input-byte valid. |
| `input0` | 8 | Uncompressed input byte. |
| `input3` | 1 | End-of-input-stream marker associated with the input byte. |
| `input2` | 1 | Downstream ready to accept a compressed output word. |
| `sram0_rdata` | 14 | SRAM 0: read-data word returned to the core. |
| `sram1_rdata` | 8 | SRAM 1: read-data word returned to the core. |
| `sram2_rdata` | 8 | SRAM 2: read-data word returned to the core. |
| `sram3_rdata` | 8 | SRAM 3: read-data word returned to the core. |
| `sram4_rdata` | 8 | SRAM 4: read-data word returned to the core. |
| `sram5_rdata` | 26 | SRAM 5: read-data word returned to the core. |
| `sram6_rdata` | 66 | SRAM 6: read-data word returned to the core. |
| `sram7_rdata` | 18 | SRAM 7: read-data word returned to the core. |
| `sram8_rdata` | 18 | SRAM 8: read-data word returned to the core. |
| `sram9_rdata` | 35 | SRAM 9: read-data word returned to the core. |

Outputs:

| Name | Width | Function |
| --- | --- | --- |
| `output1` | 1 | Ready to accept an uncompressed input byte. |
| `output4` | 1 | Compressed output-word valid. |
| `output2` | 32 | Compressed output word, packed into 32 bits. |
| `output3` | 1 | Last compressed output word. |
| `output0` | 4 | Valid-byte mask for the compressed output word. |
| `sram0_we` | 1 | SRAM 0: write enable. |
| `sram0_re` | 1 | SRAM 0: read enable. |
| `sram0_addr` | 12 | SRAM 0: word address shared by reads and writes. |
| `sram0_wdata` | 14 | SRAM 0: write-data word. |
| `sram1_we` | 1 | SRAM 1: write enable. |
| `sram1_waddr` | 12 | SRAM 1: write word address. |
| `sram1_raddr` | 12 | SRAM 1: read word address. |
| `sram1_wdata` | 8 | SRAM 1: write-data word. |
| `sram2_we` | 1 | SRAM 2: write enable. |
| `sram2_waddr` | 12 | SRAM 2: write word address. |
| `sram2_raddr` | 12 | SRAM 2: read word address. |
| `sram2_wdata` | 8 | SRAM 2: write-data word. |
| `sram3_we` | 1 | SRAM 3: write enable. |
| `sram3_waddr` | 12 | SRAM 3: write word address. |
| `sram3_raddr` | 12 | SRAM 3: read word address. |
| `sram3_wdata` | 8 | SRAM 3: write-data word. |
| `sram4_we` | 1 | SRAM 4: write enable. |
| `sram4_waddr` | 12 | SRAM 4: write word address. |
| `sram4_raddr` | 12 | SRAM 4: read word address. |
| `sram4_wdata` | 8 | SRAM 4: write-data word. |
| `sram5_we` | 1 | SRAM 5: write enable. |
| `sram5_waddr` | 14 | SRAM 5: write word address. |
| `sram5_raddr` | 14 | SRAM 5: read word address. |
| `sram5_wdata` | 26 | SRAM 5: write-data word. |
| `sram6_we` | 1 | SRAM 6: write enable. |
| `sram6_waddr` | 10 | SRAM 6: write word address. |
| `sram6_raddr` | 10 | SRAM 6: read word address. |
| `sram6_wdata` | 66 | SRAM 6: write-data word. |
| `sram7_we` | 1 | SRAM 7: write enable. |
| `sram7_waddr` | 12 | SRAM 7: write word address. |
| `sram7_raddr` | 12 | SRAM 7: read word address. |
| `sram7_wdata` | 18 | SRAM 7: write-data word. |
| `sram8_we` | 1 | SRAM 8: write enable. |
| `sram8_addr` | 8 | SRAM 8: word address shared by reads and writes. |
| `sram8_wdata` | 18 | SRAM 8: write-data word. |
| `sram9_we` | 1 | SRAM 9: write enable. |
| `sram9_waddr` | 10 | SRAM 9: write word address. |
| `sram9_raddr` | 10 | SRAM 9: read word address. |
| `sram9_wdata` | 35 | SRAM 9: write-data word. |

Names, directions and widths must match exactly; this is also the `submission` interface returned by `probe info`. Vectors are `[width-1:0]`. Every SRAM pin is a core port: `sram<k>_rdata` is an input, the other `sram<k>_*` pins are outputs.

## SRAMs

Every SRAM is clocked by `clk` and has no reset pin. The models and their parameters are fixed:

| SRAM | Model | Words | Width | Address bits | Pins | Instance parameters |
| --- | --- | --- | --- | --- | --- | --- |
| `sram0` | `sram_1rw_en` | 4096 | 14 | 12 | `sram0_we`, `sram0_re`, `sram0_addr`, `sram0_wdata`, `sram0_rdata` | `WORDS=4096, ABITS=12, WIDTH=14, INIT_ZERO=1` |
| `sram1` | `sram_1w1r` | 4096 | 8 | 12 | `sram1_we`, `sram1_waddr`, `sram1_raddr`, `sram1_wdata`, `sram1_rdata` | `WORDS=4096, ABITS=12, WIDTH=8, INIT_ZERO=1` |
| `sram2` | `sram_1w1r` | 4096 | 8 | 12 | `sram2_we`, `sram2_waddr`, `sram2_raddr`, `sram2_wdata`, `sram2_rdata` | `WORDS=4096, ABITS=12, WIDTH=8, INIT_ZERO=1` |
| `sram3` | `sram_1w1r` | 4096 | 8 | 12 | `sram3_we`, `sram3_waddr`, `sram3_raddr`, `sram3_wdata`, `sram3_rdata` | `WORDS=4096, ABITS=12, WIDTH=8, INIT_ZERO=1` |
| `sram4` | `sram_1w1r` | 4096 | 8 | 12 | `sram4_we`, `sram4_waddr`, `sram4_raddr`, `sram4_wdata`, `sram4_rdata` | `WORDS=4096, ABITS=12, WIDTH=8, INIT_ZERO=1` |
| `sram5` | `sram_1w1r` | 16384 | 26 | 14 | `sram5_we`, `sram5_waddr`, `sram5_raddr`, `sram5_wdata`, `sram5_rdata` | `WORDS=16384, ABITS=14, WIDTH=26, INIT_ZERO=1` |
| `sram6` | `sram_1w1r` | 1024 | 66 | 10 | `sram6_we`, `sram6_waddr`, `sram6_raddr`, `sram6_wdata`, `sram6_rdata` | `WORDS=1024, ABITS=10, WIDTH=66, INIT_ZERO=1` |
| `sram7` | `sram_1w1r` | 4096 | 18 | 12 | `sram7_we`, `sram7_waddr`, `sram7_raddr`, `sram7_wdata`, `sram7_rdata` | `WORDS=4096, ABITS=12, WIDTH=18, INIT_ZERO=1` |
| `sram8` | `sram_1rw` | 172 | 18 | 8 | `sram8_we`, `sram8_addr`, `sram8_wdata`, `sram8_rdata` | `WORDS=172, ABITS=8, WIDTH=18, BASE=1, INIT_ZERO=1` |
| `sram9` | `sram_1w1r` | 1024 | 35 | 10 | `sram9_we`, `sram9_waddr`, `sram9_raddr`, `sram9_wdata`, `sram9_rdata` | `WORDS=1024, ABITS=10, WIDTH=35, INIT_ZERO=1` |

Behavior rules for `sram_1rw_en` (`sram0`):

```
    Synchronous single-port RAM with a read enable: one address shared by reads and writes, one clock.
    At every rising edge of clk:
      - we = 1: word addr takes wdata (the whole word; there is no write mask);
      - re = 1: rdata takes word addr and holds it. If the same edge also writes that word, rdata takes the old word
        (read before write);
      - re = 0: rdata keeps showing the held word.
    we and re are independent: an edge can write, read, both or neither. rdata changes only at rising edges of clk.
    WORDS = 2^ABITS, so every address names a word. A read of an unknown address returns unknown; a write to an unknown
    address, or with we unknown, changes no word. With re unknown, rdata is the bitwise merge of word addr and the held
    word (unknown where they differ) and the held word does not change.
    Power-up (INIT_ZERO = 1, the default and the setting of every SRAM of this chip): every word is 0, and rdata (the
    held word) is 0, so rdata reads 0 until the first edge with re = 1. INIT_ZERO = 0 makes both unknown instead.
    There is no reset pin: the contents and rdata are kept while the rest of the chip is reset.
```

Behavior of `sram_1w1r` (`sram1` to `sram7` and `sram9`):

```
    Synchronous dual-port RAM: one write port and one read port on the same clock, no read enable.
    At every rising edge of clk:
      - rdata takes word raddr (every edge is a read). If the same edge also writes that word, rdata takes the old word
        (read before write);
      - we = 1: word waddr takes wdata (the whole word; there is no write mask).
    rdata changes only at rising edges of clk.
    WORDS = 2^ABITS, so every address names a word. A read of an unknown address returns unknown; a write to an unknown
    address changes no word; we unknown writes nothing.
    Power-up (INIT_ZERO = 1, the default and the setting of every SRAM of this chip): every word is 0 and rdata is 0.
    INIT_ZERO = 0 makes both unknown instead.
    There is no reset pin: the contents are kept while the rest of the chip is reset.
```

Behavior of `sram_1rw` (`sram8`):

```
    Synchronous single-port RAM without a read enable: one address shared by reads and writes, one clock.
    The words have the addresses BASE .. BASE + WORDS - 1.
    At every rising edge of clk:
      - rdata takes word addr (every edge is a read). If the same edge also writes that word, rdata takes the old word
        (read before write);
      - we = 1: word addr takes wdata (the whole word; there is no write mask).
    rdata changes only at rising edges of clk.
    Addresses below BASE or at or above BASE + WORDS name no word: a read returns 0 and a write changes nothing.
    A read of an unknown address returns unknown; a write to an unknown address changes no word; we unknown writes nothing.
    Power-up (INIT_ZERO = 1, the default and the setting of every SRAM of this chip): every word is 0 and rdata is 0.
    INIT_ZERO = 0 makes both unknown instead.
    There is no reset pin: the contents are kept while the rest of the chip is reset.
```

Initial contents: every word of every SRAM is 0 at power-up, and every SRAM read-data output `sram<k>_rdata` is 0 at power-up (all ten SRAMs use `INIT_ZERO = 1`). `sram0` shows 0 until its first rising edge with `sram0_re = 1`; the others take their first read word at the first rising edge of `clk`.

Address range of `sram8`: its words have the addresses 1 to 172 (`BASE = 1`, `WORDS = 172`, 8 address bits). A read of address 0 or of 173 to 255 returns 0; a write to such an address changes nothing. For all other SRAMs, `WORDS = 2^ABITS`, so every address value names a word. A read of an unknown address returns unknown.

## Hidden tests

The hidden tests replay each case open loop on the submitted core; no SRAM model is simulated. All input pins start at 0; after 1 ns, row `k` drives the functional inputs (`clk` included) at `1+25*k` ns and every `sram<k>_rdata` at `2+25*k` ns, 1 ns later, to the value the reference chip's SRAM held in that row. Every core output is sampled at `26+25*k` ns and compared bit by bit; bits printed `x` in the hidden traces are not compared. Because the read data is replayed, a core that issues different reads or writes than the reference receives data that does not match its own requests. `output2`, `output3` and `output0` are masked only when `output4` is a known 0. An SRAM write address (`sram<k>_waddr`) and write data (`sram<k>_wdata`) are masked only when `sram<k>_we` is a known 0; `sram0_addr` is masked only when both `sram0_we` and `sram0_re` are known 0. Otherwise their reference-known bits are compared. Read addresses `sram<k>_raddr` (k = 1 to 7, 9) and `sram8_addr` are always compared, because those SRAMs read at every rising edge.

## Operations, encoding and sampling

Observe the reference through `probe`. `probe info` returns the transport port names, directions, widths and row offsets in the exact input/output encoding order (`ports`), and the interface of the core to submit (`submission`).

Rows are ASCII with a final LF. An input row has 13 characters: `clk`, `rst`, `input1`, `input0`, `input3`, `input2`. An output row has 676 characters: the functional outputs `output1`, `output4`, `output2`, `output3`, `output0`, then for each SRAM `k` from 0 to 9 its request outputs in the order of the outputs table above followed by its read data `sram<k>_rdata`. Each character is from `01xz`. Ports are concatenated in the order returned by `probe info`, most significant bit first within each port. Integers are unsigned; full-width `0b` strings can also contain x/z. The `ports` Python module provides `pack(values, direction)`, `unpack(row, direction)` and `validate_row(row, direction)`, plus JSONL encode/decode operations through its command line.

All input pins initially have value 0. A new model waits 1 ns; input row k is applied at `1+25*k` ns and output is sampled at `26+25*k` ns. Precision is 1 ps. The SRAMs update at rising edges of `clk`, so a row that raises `clk` reports the SRAM read data and requests after that edge, and a row with `clk = 0` reports the requests the SRAMs sample at the next rising edge. Stateful steps continue the same row index and simulation time.

In the output rows, a reference bit that is not compared prints `x`: `output2`, `output3` and `output0` when `output4` is 0; `sram<k>_waddr` and `sram<k>_wdata` when `sram<k>_we` is 0 in the same row; `sram0_addr` when `sram0_we` and `sram0_re` are both 0. Every other bit prints the reference value, where `x` means the reference itself is unknown. The SRAM read data is reported unmasked. A candidate x/z at a reference-defined bit fails.

`probe info` is a complete request. `probe run FILE [-o OUTPUT] [--vcd WAVE]` streams a complete file through a fresh chip. `probe open` returns an opaque token. `probe step TOKEN FILE [-o OUTPUT] [--vcd WAVE]` applies more rows to that chip. `probe sessions` lists open chips; `probe close TOKEN` closes and cancels that chip, including a busy step; `probe close-all` closes all sessions. `probe cancel` cancels a running batch. Closing then opening creates a fresh chip. No operation applies an implicit reset. Output files are replaced only after successful completion. If an operation fails after returning rows, an explicit output target is preserved and those returned rows are saved as `OUTPUT.partial`. VCD is generated from the same returned rows and shows only top-level ports under `dut`.

Exactly one chip can be alive at a time; a batch and an open session share that slot. Info, list, close and cancel remain available while another operation runs. A busy request is rejected without advancing a chip. Sessions have no idle or absolute lifetime limit. There are no cumulative file, sample, query, log, operation, replay, upload or transport idle limits. The overall task limit and deployed memory/disk allocations still apply. Each JSON control request, including its LF, must be at most 16777216 bytes; the row data following it is a separate stream. Invalid requests are rejected before changing an existing chip. A native execution or cleanup failure is reported as an infrastructure failure.

The Unix socket accepts one LF-terminated JSON control object per connection. Metadata requests use `{"op":"info"}`, `{"op":"open"}`, `{"op":"sessions"}`, `{"op":"close-all"}` or `{"op":"cancel"}`. Close uses `{"op":"close","session":"TOKEN"}`. Batch uses `{"op":"run","rows":N}`; step uses `{"op":"step","session":"TOKEN","rows":N}`. N is a positive integer. Successful run/step first returns `{"ok":true,"ready":true}`, then accepts exactly N streamed input rows. It returns N output rows followed by an `ok` JSON status containing the row count; steps also report cumulative `session_rows`. Rejections return `{"ok":false,"code":...,"error":...}`. Disconnecting a batch cancels it; a failed upload does not advance a session. Explicit close reclaims a session. Complete files can be streamed in one operation or split across steps of the same session without resetting it.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
