# `sha256` — interface specification (normative, frozen)

This file freezes the module boundary. Names, directions and widths below are exact
and must be reproduced character-for-character in the implementation; the
module is instantiated by port name.

## 1. Module

```verilog
module sha256(
              input  wire          clk,
              input  wire          reset_n,
              input  wire          cs,
              input  wire          we,
              input  wire  [7 : 0] address,
              input  wire  [31 : 0] write_data,
              output wire  [31 : 0] read_data,
              output wire          error
             );
```

Top module name: **`sha256`**. Clock port: **`clk`**. There are no parameters and no
other ports. Do not add ports, do not rename ports, do not change widths.

## 2. Port table

| # | port | direction | width | semantics |
|---|---|---|---|---|
| 1 | `clk` | input | 1 | Single clock. All sequential state updates on the **rising** edge. There is no second clock domain. |
| 2 | `reset_n` | input | 1 | **Active-low, asynchronous** reset. Asserting it (driving 0) forces the observable reset state immediately, without a clock edge. See `functional.md` §3. |
| 3 | `cs` | input | 1 | Chip select. A bus cycle is present only while `cs = 1`. When `cs = 0` the module performs no register access and `read_data` reads `32'h00000000`. |
| 4 | `we` | input | 1 | Write enable, qualified by `cs`. `cs=1, we=1` is a write cycle; `cs=1, we=0` is a read cycle. |
| 5 | `address` | input | 8 | Register address for the current bus cycle. Map in §3. |
| 6 | `write_data` | input | 32 | Write data, sampled on a write cycle. |
| 7 | `read_data` | output | 32 | Read data. **Combinational** in `cs`, `we` and `address` **[R033]**: during a read cycle `read_data` presents the addressed register's current value in the same cycle, with no wait state and no pipeline delay. Reads `32'h00000000` whenever `cs = 0` or `we = 1`. |
| 8 | `error` | output | 1 | Access-error flag. **This design never reports an error: `error` is tied to constant `1'b0`.** No address, no access pattern and no command sequence may assert it. |

No port is tri-state; `read_data` and `error` are always driven.

## 3. Register map

`address` is compared as an 8-bit unsigned value. `BLOCK` and `DIGEST` are
**address ranges**, decoded by range compare.

| address | name | access | width used | contents |
|---|---|---|---|---|
| `0x00` | `NAME0` | read-only | 32 | constant `32'h73686132` (ASCII `"sha2"`) |
| `0x01` | `NAME1` | read-only | 32 | constant `32'h2d323536` (ASCII `"-256"`) |
| `0x02` | `VERSION` | read-only | 32 | constant `32'h312e3830` (ASCII `"1.80"`) |
| `0x08` | `CTRL` | read/write | 3 | write: command. read: `{29'h0, mode, next, init}` |
| `0x09` | `STATUS` | read-only | 2 | `{30'h0, valid, ready}` |
| `0x10` … `0x1f` | `BLOCK0` … `BLOCK15` | read/write | 32 each | the 512-bit message block, 16 words |
| `0x20` … `0x27` | `DIGEST0` … `DIGEST7` | read-only | 32 each | the 256-bit digest / chaining value, 8 words |
| everything else | — | — | — | reads return `32'h00000000`; writes are ignored |

Unmapped addresses explicitly include `0x03`–`0x07`, `0x0a`–`0x0f`, and `0x28`–`0xff`.
A read there returns `32'h00000000`. A write there has no effect on any register and
does **not** assert `error`.

Writes to `NAME0`, `NAME1`, `VERSION`, `STATUS` and the `DIGEST` range are silently
ignored: they change nothing and do not assert `error`.

### 3.1 `CTRL` (`0x08`) bit layout

| bit | name | on write | on read |
|---|---|---|---|
| 0 | `init` | start a **new** message: compress `BLOCK` starting from the mode's initial hash value | reads back `0` on every cycle after cycle 0 (`functional.md` [R020]; cycle numbering per `functional.md` §5.2) |
| 1 | `next` | **continue** the current message: compress `BLOCK` starting from the chaining value produced by the preceding accepted command (`functional.md` [R021]; issuing it with no preceding command is out of contract, [R038]) | reads back `0` on every cycle after cycle 0 (`functional.md` [R020]) |
| 2 | `mode` | select the hash function: `0` = SHA-224, `1` = SHA-256 | reads back the currently selected mode |
| 31:3 | — | ignored | read as `0` |

**Every write to `CTRL` updates bit 2.** There is no separate enable for the mode
bit: the value written into bit 2 becomes the selected mode, whether or not `init` or
`next` is also set. A write of `32'h00000000` to `CTRL` therefore selects SHA-224 and
issues no command.

Consequently the command values are:

| write to `CTRL` | effect |
|---|---|
| `0x00000001` | start a new **SHA-224** message |
| `0x00000005` | start a new **SHA-256** message |
| `0x00000002` | continue the current message in **SHA-224** mode |
| `0x00000006` | continue the current message in **SHA-256** mode |
| `0x00000004` | select SHA-256, issue no command |
| `0x00000000` | select SHA-224, issue no command |
| bits 0 and 1 both set | **not a legal command** — see `functional.md` §5.5 |

`init` and `next` are **single-cycle commands**, not sticky mode bits: one write to
`CTRL` produces exactly one command. They are not level-held and must not be
re-triggered by a subsequent unrelated bus cycle.

A `CTRL` write that sets `init` or `next` while a command is still in flight is a legal
bus access, and it always updates bit 2, but whether it counts as a command depends on
when it lands: in cycles 0 .. 3 of the command in flight it is ignored as a command
(`functional.md` §5.3 [R037]), and from cycle 4 to cycle `L - 1` this contract does not
define whether it issues one ([R039]). A host issues its next command at or after `L`
([R026]).

### 3.2 `STATUS` (`0x09`) bit layout

| bit | name | meaning |
|---|---|---|
| 0 | `ready` | `1` when the design is idle and will accept a command |
| 1 | `valid` | `1` when the `DIGEST` registers hold the completed result of the most recent command |
| 31:2 | — | read as `0` |

`STATUS` is read-only. The timing contract that governs when these bits may and must
change is in `functional.md` §5.

### 3.3 `BLOCK` word order

`BLOCK0` (`0x10`) holds the **most significant** 32 bits of the 512-bit message
block, `BLOCK15` (`0x1f`) the least significant. In FIPS 180-4 terms, if the block is
the byte string `M[0..63]` (`M[0]` first on the wire), then

```
BLOCK0  = { M[0],  M[1],  M[2],  M[3]  }   // M[0] is the most significant byte
BLOCK1  = { M[4],  M[5],  M[6],  M[7]  }
...
BLOCK15 = { M[60], M[61], M[62], M[63] }
```

i.e. `BLOCKi` is the big-endian 32-bit word `W_i` of the message schedule.

`BLOCK0..15` are ordinary read/write registers: a word written there reads back
unchanged, and reading them is side-effect free.

### 3.4 `DIGEST` word order

`DIGEST0` (`0x20`) holds the **most significant** 32 bits of the 256-bit digest,
`DIGEST7` (`0x27`) the least significant. In FIPS 180-4 terms `DIGESTi = H_i`.

The SHA-256 result is `DIGEST0` ‖ `DIGEST1` ‖ … ‖ `DIGEST7` read in that order.

The SHA-224 result is `DIGEST0` ‖ `DIGEST1` ‖ … ‖ `DIGEST6` — seven words, 224 bits.
**The value a read of `DIGEST7` returns is unspecified in SHA-224 mode**; any value may
appear there and that readback word is not part of the contract. This is a freedom in
the readback path only: the chaining value's eighth word `H_7` is still fully
determined, and a following `next` must continue from the true `H_7` of the previous
block whatever `DIGEST7` reads. (`functional.md` §6, [R032]; §5.1, [R021].)

The mode in this readback rule belongs to the accepted command that produced
the digest. It is not the current CTRL.MODE, which software may update early
without changing the in-flight result or its DIGEST7 readback requirements.

## 4. Bus cycle timing

One bus cycle occupies one clock period.

* Inputs `cs`, `we`, `address`, `write_data` are sampled by the design on the
  **rising** edge of `clk` for the purpose of write effects and command capture.
* **[R033]** On a read cycle (`cs=1, we=0`), `read_data` is valid **combinationally**, before
  that rising edge: a host that drives `address` and `cs` and samples `read_data` in
  the same cycle, ahead of the edge, must observe the addressed register's value for
  that cycle. There is no read latency to absorb.
* `cs` and `we` need not return to 0 between accesses; back-to-back cycles with
  `cs` held high are legal, one access per clock period.
* `read_data` is `32'h00000000` on any cycle with `cs = 0`, and on any cycle with
  `we = 1` (a write cycle presents no read data).
