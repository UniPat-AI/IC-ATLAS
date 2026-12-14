# `aes` — Interface Specification

This file freezes the module boundary and the register map. The behaviour behind
that boundary is specified in `/app/spec/functional.md`. Where the two files both
mention something, they say the same thing; neither overrides the other.

Requirement tags `[Rnnn]` are referenced from `/app/spec/functional.md`.

---

## 1. Top module

**[R001]** The top-level module is named exactly `aes`. Nothing else about the
module hierarchy is constrained: submodules, their names, their number and their
contents are yours to choose.

**[R002]** The module is parameterless. It must elaborate with no parameter
overrides and no compile-time defines. Declaring no parameters is the simplest
way to satisfy this; declaring parameters is also acceptable as long as every one
of them already defaults to the value the deliverable is meant to have.

---

## 2. Port list

**[R003]** The port list is exactly the following seven ports — no more, no
fewer, with these exact names, directions and widths.

| Port         | Dir | Width | Semantics |
|--------------|-----|-------|-----------|
| `clk`        | in  | 1     | Single clock. Every sequential element in the design is clocked from this port. All synchronous behaviour is on the **rising** edge. |
| `reset_n`    | in  | 1     | **Active-low** reset. See [R030]–[R035]. |
| `cs`         | in  | 1     | Chip select. A bus cycle is present only while `cs` is high. |
| `we`         | in  | 1     | Write enable. With `cs` high: `we` high is a write cycle, `we` low is a read cycle. Ignored while `cs` is low. |
| `address`    | in  | 8     | Register address, `address[7:0]`. |
| `write_data` | in  | 32    | Write data, valid on a write cycle. |
| `read_data`  | out | 32    | Read data. Combinational function of `cs`, `we` and `address` together with the current register state — see [R020]–[R024]. |

**[R004]** There is no `error`, `ready`, `valid`, `irq` or any other status
**port**. Completion is reported only through the STATUS register ([R015]), read
over the same bus. `read_data` is the entire output surface of the module.

**[R005]** There are no bidirectional or tri-state ports, and `read_data` is
driven to a definite 0/1 value on every bit once `reset_n` has been deasserted.

**[R006]** A conforming declaration is:

```verilog
module aes(
           input  wire          clk,
           input  wire          reset_n,
           input  wire          cs,
           input  wire          we,
           input  wire  [7 : 0] address,
           input  wire  [31 : 0] write_data,
           output wire  [31 : 0] read_data
          );
```

Port *order* is not part of the contract (the testbench connects by name), but
the names, directions and widths above are. `output wire` versus `output reg` for
`read_data` is free.

**[R007]** There is no write-acknowledge and no wait-state mechanism. Every bus
cycle completes in the cycle in which it is presented; the design may never stall
the bus, not even while an operation is in progress.

---

## 3. Register map

The interface is a word-addressed register file. One bus cycle accesses one
32-bit register; there are no burst, wait-state or multi-cycle transfers.

**[R010]** The complete map:

| Address       | Name      | Access | Width used   | Meaning |
|---------------|-----------|--------|--------------|---------|
| `0x00`        | NAME0     | R      | 32           | Identity word 0, constant [R011] |
| `0x01`        | NAME1     | R      | 32           | Identity word 1, constant [R012] |
| `0x02`        | VERSION   | R      | 32           | Version word, constant [R013] |
| `0x08`        | CTRL      | W      | bits 1:0     | Command: bit 0 = INIT, bit 1 = NEXT [R014] |
| `0x09`        | STATUS    | R      | bits 1:0     | bit 0 = READY, bit 1 = VALID [R015] |
| `0x0a`        | CONFIG    | W      | bits 1:0     | bit 0 = ENCDEC, bit 1 = KEYLEN [R016] |
| `0x10`–`0x17` | KEY0–KEY7 | W      | 32 each      | Key words [R017] |
| `0x20`–`0x23` | BLOCK0–BLOCK3 | W  | 32 each      | Input block words [R018] |
| `0x30`–`0x33` | RESULT0–RESULT3 | R | 32 each     | Result words [R019] |

Every address not listed above is unmapped. `R` means read-only, `W` means
write-only; there is no read/write register in this map.

### 3.1 Constants

**[R011]** `NAME0` reads `32'h61657320` (the ASCII bytes `"aes "` — `a`, `e`,
`s`, space — most significant byte first).

**[R012]** `NAME1` reads `32'h20202020` (four ASCII spaces).

**[R013]** `VERSION` reads `32'h302e3630` (the ASCII bytes `"0.60"`).

These three are constants: they read the same value in every cycle in which they
are read, including the first cycle after reset is deasserted and every cycle of
an operation in progress, and no write can change them ([R025]).

### 3.2 Command, status and configuration bits

**[R014]** `CTRL` (`0x08`) is the command register. On a write cycle to `0x08`:

* `write_data[0]` = 1 requests **INIT** — expand the key currently held in the
  key registers.
* `write_data[1]` = 1 requests **NEXT** — transform the block currently held in
  the block registers.
* `write_data[31:2]` is ignored. A write of `32'hfffffffc` to `0x08` requests
  nothing at all; a write of `32'hffffffff` requests both bits.
* A write to `0x08` with `write_data[1:0]` = `2'b00` is not a command: it starts
  nothing, and it does not cancel, restart or otherwise disturb anything
  ([R042]).

What INIT and NEXT do is specified in `/app/spec/functional.md` §4, which also
says that a write with both bits set is defined to be neither of them.

**[R015]** `STATUS` (`0x09`) reports progress. Bit 0 is **READY**: it reads 1
when the design is idle and 0 while an operation is in progress. Bit 1 is
**VALID**: it reads 1 once a NEXT has completed and 0 after an INIT, and it is
not cleared by a CONFIG write. `STATUS[31:2]` reads 0, so a read of `0x09` returns one of
`32'h00000000`, `32'h00000001`, `32'h00000002` or `32'h00000003`. The exact
conditions are [R036], [R050]–[R053].

**[R016]** `CONFIG` (`0x0a`) selects the mode. Bit 0 is **ENCDEC**: 1 selects
encryption, 0 selects decryption. Bit 1 is **KEYLEN**: 0 selects a 128-bit key,
1 selects a 256-bit key. `write_data[31:2]` on a write to `0x0a` is ignored.
Both bits are registers: they hold their values until the next write to `0x0a`
or until reset, and neither is cleared by starting or completing an operation
([R038]).

### 3.3 Word ordering

The cipher operates on 128-bit blocks and on a 128-bit or 256-bit key. The bus
is 32 bits wide, so those values are split into words. **The low-numbered
register holds the most significant word**, i.e. the first bytes of the value.
`/app/spec/functional.md` §2 gives the byte order inside each word.

**[R017]** Key, assembling `key[255:0]`:

| Register | Bits of `key` |
|----------|---------------|
| KEY0 `0x10` | `key[255:224]` |
| KEY1 `0x11` | `key[223:192]` |
| KEY2 `0x12` | `key[191:160]` |
| KEY3 `0x13` | `key[159:128]` |
| KEY4 `0x14` | `key[127:96]`  |
| KEY5 `0x15` | `key[95:64]`   |
| KEY6 `0x16` | `key[63:32]`   |
| KEY7 `0x17` | `key[31:0]`    |

A 128-bit key is presented in KEY0–KEY3, i.e. in `key[255:128]`; KEY4–KEY7 then
take no part in the cipher ([R049]).

**[R018]** Input block, assembling `block[127:0]`:

| Register | Bits of `block` |
|----------|-----------------|
| BLOCK0 `0x20` | `block[127:96]` |
| BLOCK1 `0x21` | `block[95:64]`  |
| BLOCK2 `0x22` | `block[63:32]`  |
| BLOCK3 `0x23` | `block[31:0]`   |

**[R019]** Result, presenting `result[127:0]`:

| Register | Bits of `result` |
|----------|------------------|
| RESULT0 `0x30` | `result[127:96]` |
| RESULT1 `0x31` | `result[95:64]`  |
| RESULT2 `0x32` | `result[63:32]`  |
| RESULT3 `0x33` | `result[31:0]`   |

**[R019a]** The eight key registers, the four block registers and the four
result registers are each independently addressable. Writing KEY2 must not
disturb any other key register; writing BLOCK1 must not disturb BLOCK0, BLOCK2
or BLOCK3. A write to a KEY or BLOCK address writes all 32 bits of that one
register and nothing else.

---

## 4. Read behaviour

**[R020]** A read is combinational within the cycle. In a cycle in which `cs` is
high and `we` is low, `read_data` presents the value of the register selected by
`address` in that same cycle. There is no read pipeline stage and no read-data
valid signal. A read whose value is only correct in the *following* cycle is a
violation.

**[R021]** In any cycle in which `cs` is low, `read_data` is `32'h00000000`,
whatever `address` and `we` happen to be. `read_data` is not held from the
previous cycle.

**[R022]** The readable set is exactly

```
0x00 NAME0    0x01 NAME1    0x02 VERSION    0x09 STATUS
0x30 RESULT0  0x31 RESULT1  0x32 RESULT2    0x33 RESULT3
```

**[R023]** A read of `0x0a` CONFIG, of any of `0x10`–`0x17` KEY, of any of
`0x20`–`0x23` BLOCK, or of any unmapped address in `0x00`–`0xff` returns
`32'h00000000`. In particular the write-only KEY, BLOCK and CONFIG registers do
**not** read back what was written to them; there is no shadow copy to read. The
mapped ranges are exact, so `0x0f`, `0x18`, `0x1f`, `0x24`, `0x2f`, `0x34` and
everything in `0x03`–`0x07`, `0x0b`–`0x0f`, `0x18`–`0x1f`, `0x24`–`0x2f`,
`0x34`–`0xff` all read `32'h00000000`.

`0x08` CTRL is deliberately absent from both [R022] and [R023]: the value a read
of `0x08` returns is not part of the contract. See `/app/spec/functional.md` §8.

**[R024]** Reads have no side effects whatsoever. Reading STATUS or RESULT any
number of times, in any order, in any cycle, does not start, stop, clear or
alter anything — not a flag, not a pointer, not a result, not an operation
([R055]).

---

## 5. Write behaviour

**[R025]** A write cycle addressing a read-only register (`0x00`, `0x01`,
`0x02`, `0x09`, `0x30`–`0x33`) is silently discarded. It is not an error and
there is no error indication anywhere in this interface.

**[R026]** A write cycle addressing an unmapped address is silently discarded
and changes no state. The mapped write ranges are exact: `0x08` CTRL, `0x0a`
CONFIG, `0x10`–`0x17` KEY, `0x20`–`0x23` BLOCK. A write to `0x0f`, `0x18`,
`0x1f`, `0x24`, `0x2f`, or to any address in `0x03`–`0x07`, `0x0b`–`0x0f`,
`0x18`–`0x1f`, `0x24`–`0x2f`, `0x34`–`0xff`, changes nothing.

**[R027]** In any cycle in which `cs` is low, no write occurs, whatever `we`,
`address` and `write_data` are. In any cycle in which `we` is low, no write
occurs, whatever `cs`, `address` and `write_data` are.

**[R028]** A write cycle is presented for exactly one cycle and is taken by the
rising edge of `clk` at the end of that cycle. Two writes in consecutive cycles
are both taken; there is no minimum gap between bus cycles and no recovery time.

---

## 6. Checking your interface

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

