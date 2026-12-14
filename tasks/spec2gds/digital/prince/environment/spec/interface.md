# `prince` — Interface Specification

This file freezes the module boundary and the register map. The behaviour behind
that boundary is specified in `/app/spec/functional.md`. Where the two files
both mention something, they say the same thing; neither overrides the other.

Requirement tags `[Rnnn]` are referenced from `/app/spec/functional.md`.

---

## 1. Top module

**[R001]** The top-level module is named exactly `prince`. Nothing else about
the module hierarchy is constrained: submodules, their names, their number and
their contents are yours to choose.

**[R002]** The module is parameterless. It must elaborate with no parameter
overrides and no compile-time defines.

---

## 2. Port list

**[R003]** The port list is exactly the following seven ports — no more, no
fewer, with these exact names, directions and widths.

| Port         | Dir | Width | Semantics |
|--------------|-----|-------|-----------|
| `clk`        | in  | 1     | Single clock. Every sequential element in the design is clocked from this port. All synchronous behaviour is on the **rising** edge. |
| `reset_n`    | in  | 1     | **Active-low asynchronous** reset. See [R030]–[R035]. |
| `cs`         | in  | 1     | Chip select. A bus cycle is present only while `cs` is high. |
| `we`         | in  | 1     | Write enable. With `cs` high: `we` high is a write cycle, `we` low is a read cycle. Ignored while `cs` is low. |
| `address`    | in  | 8     | Register address, `address[7:0]`. |
| `write_data` | in  | 32    | Write data, valid on a write cycle. |
| `read_data`  | out | 32    | Read data. Combinational function of `cs`, `we` and `address` together with the current register state — see [R020]–[R023]. |

**[R004]** There is no `error`, `ready`, `irq`, `valid` or any other status
**port**. Completion is reported only through the STATUS register ([R015]), read
over the same bus.

**[R005]** There are no bidirectional or tri-state ports, and `read_data` is
always driven to a definite 0/1 value once `reset_n` has been deasserted.

**[R006]** A conforming declaration is:

```verilog
module prince(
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
the names, directions and widths above are.

---

## 3. Register map

The interface is a word-addressed register file. One bus cycle accesses one
32-bit register; there are no burst, wait-state or multi-cycle transfers.

**[R010]** The complete map:

| Address | Name    | Access | Width used | Meaning |
|---------|---------|--------|-----------|---------|
| `0x00`  | NAME0   | R      | 32        | Identity word 0, constant [R011] |
| `0x01`  | NAME1   | R      | 32        | Identity word 1, constant [R012] |
| `0x02`  | VERSION | R      | 32        | Version word, constant [R013] |
| `0x08`  | CTRL    | W      | bit 0     | Start an operation [R014] |
| `0x09`  | STATUS  | R      | bit 0     | `ready` [R015] |
| `0x0a`  | CONFIG  | W      | bit 0     | `encdec`: 1 = encrypt, 0 = decrypt [R016] |
| `0x10`  | KEY0    | W      | 32        | Key word 0 [R017] |
| `0x11`  | KEY1    | W      | 32        | Key word 1 [R017] |
| `0x12`  | KEY2    | W      | 32        | Key word 2 [R017] |
| `0x13`  | KEY3    | W      | 32        | Key word 3 [R017] |
| `0x20`  | BLOCK0  | W      | 32        | Input block word 0 [R018] |
| `0x21`  | BLOCK1  | W      | 32        | Input block word 1 [R018] |
| `0x30`  | RESULT0 | R      | 32        | Result word 0 [R019] |
| `0x31`  | RESULT1 | R      | 32        | Result word 1 [R019] |

Every address not listed above is unmapped. `R` means read-only, `W` means
write-only; there is no read/write register in this map.

### 3.1 Constants

**[R011]** `NAME0` reads `32'h7072696e` (the ASCII bytes `"prin"`, most
significant byte first).

**[R012]** `NAME1` reads `32'h63652020` (the ASCII bytes `"ce  "` — `c`, `e`,
space, space).

**[R013]** `VERSION` reads `32'h302e3130` (the ASCII bytes `"0.10"`).

These three are constants: they read the same value in every cycle in which they
are read, including the first cycle after reset is deasserted, and no write can
change them ([R025]).

### 3.2 Control and status bits

**[R014]** `CTRL` bit 0 is the start bit. A write cycle to `0x08` that is
accepted ([R040]) and whose `write_data[0]` is 1 starts one cipher operation. A
write to `0x08` whose `write_data[0]` is 0 does nothing at all — it is not a
start, and it does not cancel or otherwise disturb anything.

**[R014a]** `write_data[31:1]` on a write to `0x08` is ignored. A write of
`32'hfffffffe` to `0x08` is not a start; a write of `32'hffffffff` is.

**[R015]** `STATUS` bit 0 is `ready`. It reads 1 when the design is able to
accept a new operation and the result of the previous operation (if any) is
valid, and 0 while an operation is in progress. `STATUS[31:1]` reads 0. A read
of `0x09` therefore returns exactly `32'h00000001` or `32'h00000000`.

**[R016]** `CONFIG` bit 0 is `encdec`: 1 selects encryption, 0 selects
decryption. `write_data[31:1]` on a write to `0x0a` is ignored. `encdec` is a
register: it holds its value until the next accepted write to `0x0a` or until
reset, and it is *not* cleared by starting or completing an operation ([R036]).

### 3.3 Word ordering

The cipher operates on a 128-bit key and 64-bit blocks. The bus is 32 bits
wide, so those values are split into words. **The low-numbered register holds
the least significant word.**

**[R017]** Key, assembling `key[127:0]`:

| Register | Bits of `key` |
|----------|---------------|
| KEY0 `0x10` | `key[31:0]` |
| KEY1 `0x11` | `key[63:32]` |
| KEY2 `0x12` | `key[95:64]` |
| KEY3 `0x13` | `key[127:96]` |

`/app/spec/functional.md` splits `key[127:0]` further into the two halves the
cipher uses.

**[R018]** Input block, assembling `block[63:0]`:

| Register | Bits of `block` |
|----------|-----------------|
| BLOCK0 `0x20` | `block[31:0]` |
| BLOCK1 `0x21` | `block[63:32]` |

**[R019]** Result, presenting `result[63:0]`:

| Register | Bits of `result` |
|----------|------------------|
| RESULT0 `0x30` | `result[31:0]` |
| RESULT1 `0x31` | `result[63:32]` |

**[R019a]** The four key registers, the two block registers and the two result
registers are each independently addressable. Writing KEY2 must not disturb
KEY0, KEY1 or KEY3; writing BLOCK1 must not disturb BLOCK0.

---

## 4. Read behaviour

**[R020]** A read is combinational within the cycle. In a cycle in which
`cs` is high and `we` is low, `read_data` presents the value of the register
selected by `address` in that same cycle. There is no read pipeline stage and no
read-data valid signal.

**[R021]** In any cycle in which `cs` is low, `read_data` is `32'h00000000`,
whatever `address` happens to be. `read_data` is not held from the previous
cycle.

**[R022]** In a cycle in which `cs` is high and `we` is high (a write cycle),
`read_data` is `32'h00000000`.

**[R023]** The readable set is exactly

```
0x00 NAME0    0x01 NAME1    0x02 VERSION
0x09 STATUS   0x30 RESULT0  0x31 RESULT1
```

A read of **any** other address — including `0x08` CTRL, `0x0a` CONFIG, the
four KEY registers, the two BLOCK registers, and every unmapped address in
`0x00`–`0xff` — returns `32'h00000000`. In particular the write-only registers
do **not** read back what was written to them; there is no shadow copy to read.

**[R024]** Reads have no side effects. Reading STATUS or RESULT any number of
times, in any order, does not start, stop or alter anything.

---

## 5. Write behaviour

**[R025]** A write cycle addressing a read-only register (`0x00`, `0x01`,
`0x02`, `0x09`) is silently discarded. It is not an error and there is no error
indication anywhere in this interface.

**[R026]** A write cycle addressing an unmapped address is silently discarded.
The mapped ranges are exact: `0x10`–`0x13` for KEY and `0x20`–`0x21` for BLOCK.
A write to `0x0f`, `0x14`, `0x1f`, `0x22`, or any address in `0x03`–`0x07`,
`0x0b`–`0x0f`, `0x14`–`0x1f`, `0x22`–`0x2f`, `0x32`–`0xff` changes no state.

**[R027]** In any cycle in which `cs` is low, no write occurs, whatever `we`,
`address` and `write_data` are.

**[R028]** Whether a write is accepted at all also depends on `ready` — see
[R040] in `/app/spec/functional.md`.

---

## 6. Checking your interface

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

