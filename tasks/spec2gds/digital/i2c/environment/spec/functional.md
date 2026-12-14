# `i2c_master_axil` — functional specification (normative)

An I2C bus master with a memory-mapped host interface. The host side is an
AXI4-Lite slave port exposing four 32-bit registers; the bus side is a two-wire
open-drain I2C interface on which this module is the only master. Commands and
data are queued, so the host can describe a whole bus transaction in a few
register writes and then walk away.

This file specifies **observable behaviour at the module boundary only**: what
appears on the output ports, and when, in response to the input ports. It does
not prescribe internal structure — any state encoding, counter arrangement,
queue implementation or pipeline is acceptable as long as the boundary behaviour
below holds.

The port list, widths and directions are frozen in `interface.md`. Requirement
tags `[Rnnn]` are stable identifiers; they are referenced from the port table in
`interface.md` .

Keywords: **shall** = required; **may** = permitted; **unspecified** = deliberately
outside the contract, may do anything that does not violate another requirement.
Every "unspecified" below names the dimension that is free (a *value*, or a
*time*), so that nothing has to be inferred from the omission.

---

## 1. Overview

* The host writes a **command** (address + start/read/write/write-multiple/stop
  flags) into a command queue, and **data bytes** into a write-data queue.
* The module executes queued commands in order on the I2C bus, generating START,
  repeated START and STOP conditions, sending the 7-bit slave address plus the
  read/write bit, and moving data bytes.
* Bytes read from the bus land in a read-data queue, which the host drains by
  reading the `Data` register.
* Bit timing on the bus is derived from the `Prescale` register **[R059]**; the
  module never uses any clock other than `clk` **[R003]**.
* Status flags (busy, bus state, queue occupancy, error latches) are readable in
  the `Status` register **[R020]**.

---

## 2. Clocking

**[R003]** `clk` is the single clock. Every state change shall be synchronous to
its **rising** edge. No output may be a combinational function of `i2c_scl_i` or
`i2c_sda_i`, and no output may change other than in response to a rising `clk`
edge (after the deassertion of `rst`).

Consequently the module's view of the two bus wires may lag the wires themselves
by a small, fixed number of clock cycles. Every bus timing requirement in §8 is
written as an inequality wide enough to absorb that lag.

---

## 3. Reset

**[R004]** `rst` is **active-high and synchronous**: it takes effect on rising
edges of `clk` at which it is 1. A pulse that does not cover a rising edge need
not be observed. `rst` shall dominate everything else: a host access and a bus
operation in progress are both abandoned, not completed.

**[R005]** On any rising edge at which `rst` is 1, the module shall enter the
following observable state, and shall present it from that edge onward for as
long as `rst` stays 1 and until the inputs cause a documented change:

| output | reset value |
|---|---|
| `s_axil_awready` | `0` |
| `s_axil_wready` | `0` |
| `s_axil_bvalid` | `0` |
| `s_axil_arready` | `0` |
| `s_axil_rvalid` | `0` |
| `s_axil_bresp` | `2'b00` ([R013], constant) |
| `s_axil_rresp` | `2'b00` ([R015], constant) |
| `i2c_scl_o` | `1` (bus released) |
| `i2c_scl_t` | `1` ([R051]) |
| `i2c_sda_o` | `1` (bus released) |
| `i2c_sda_t` | `1` ([R051]) |

and the following internal observables, which become visible through the first
register read after `rst` is deasserted:

| observable | reset value |
|---|---|
| command queue | empty (`cmd_empty` = 1, `cmd_full` = 0) |
| write-data queue | empty (`wr_empty` = 1, `wr_full` = 0) |
| read-data queue | empty (`rd_empty` = 1, `rd_full` = 0) |
| `busy`, `bus_cont`, `bus_act` | `0` |
| `miss_ack`, `cmd_ovf`, `wr_ovf` | `0` |
| `Prescale` register | `DEFAULT_PRESCALE` |

**Therefore a read of `Status` (address `0x00`) issued after reset and before any
other access shall return exactly `32'h0000_4900`** — bits 8, 11 and 14 set
(`cmd_empty`, `wr_empty`, `rd_empty`), every other bit 0. This is the single
value that pins the whole table above, and it is checked.

**[R006]** Reset does **not** define the following **values**; every *response*
is fully specified, so each read completes exactly as [R014] requires:

* `Command`'s two fields — `cmd_address` (bits `[6:0]`) and the five command
  flags (bits `[12:8]`) — until the first write to `Command` that enables the
  byte lane gating that field ([R012]). `Command[7]`, `[15:13]` and `[31:16]`
  are not fields: they read 0 at all times, including before that write ([R016]).
* In a read of `Data` (address `0x08`), bits `[7:0]` (`data`) and bit `9`
  (`data_last`), whenever bit `8` (`data_valid`) reads 0. When `data_valid`
  reads 1 they are fully specified by [R022].
* `s_axil_rdata`, in any cycle in which `s_axil_rvalid` is 0.

Nothing in this file depends on those values, and no check reads them.

**[R007]** After `rst` returns to 0, the module shall accept a host access on the
next rising edge that satisfies [R010] or [R014] — there is no additional
initialisation delay, and no bus activity shall be generated until a command has
been queued.

---

## 4. AXI4-Lite host port

The five channels behave as an AXI4-Lite slave with a 4-bit address and a 32-bit
data path. There is no burst, no exclusive access and no protection checking.

**[R010] Write acceptance.** A write is accepted on the first rising `clk` edge
at which `s_axil_awvalid` is 1, `s_axil_wvalid` is 1 and `s_axil_bvalid` is 0. At
that edge, and only at that edge, the addressed register's write side effects
(§5, §6, §7) take effect. `s_axil_awready` and `s_axil_wready` shall both be 1
during the cycle that begins at the accepting edge, and shall be 0 in every cycle
in which no write is being accepted; the module shall never assert one of the two
without the other. `s_axil_bvalid` shall become 1 at the accepting edge and remain
1 until a rising edge at which `s_axil_bready` is 1, at which it returns to 0.
While `s_axil_bvalid` is 1 no further write is accepted, so a host that holds
`s_axil_bready` high sees one write response per write.

**[R011] Address decode.** Both address buses are 4 bits wide and the register
file is word-granular, so **address bits `[1:0]` are ignored** on both channels:

| address bits `[3:2]` | byte addresses | register |
|---|---|---|
| `2'b00` | `0x0`–`0x3` | `Status` |
| `2'b01` | `0x4`–`0x7` | `Command` |
| `2'b10` | `0x8`–`0xB` | `Data` |
| `2'b11` | `0xC`–`0xF` | `Prescale` |

A write to `0x0E` is a write to `Prescale`, and a read of `0x09` is a read of
`Data` — including its side effect ([R042]). There is no unmapped address and no
error response.

**[R012] Byte enables.** `s_axil_wstrb` gates the write side effects per byte
lane. `s_axil_wstrb[2]` and `s_axil_wstrb[3]` have no effect on any register,
because no register has a writable field above bit 15. The complete table:

| register | `wstrb[0]` gates | `wstrb[1]` gates |
|---|---|---|
| `Status` | clearing `miss_ack` (`wdata[3]`) | clearing `cmd_ovf` (`wdata[10]`) and `wr_ovf` (`wdata[13]`) |
| `Command` | `cmd_address` ← `wdata[6:0]` | the five command flags **and** the queue push ([R040]) |
| `Data` | `data` ← `wdata[7:0]` **and** the queue push ([R041]) | `data_last` ← `wdata[9]`, *only in combination with* `wstrb[0]`; with `wstrb[0]` alone the byte is pushed with `data_last` = 0 |
| `Prescale` | `prescale[7:0]` ← `wdata[7:0]` | `prescale[15:8]` ← `wdata[15:8]` |

A write whose strobe bit for a field is 0 shall leave that field, and any side
effect attached to it, completely unchanged, except where §5 states a rule for
one specific field: that rule governs, and `data_last` (§5.3) is the only field
for which one exists. A write to `Command` with `wstrb[1]` = 0 updates
`cmd_address` and pushes nothing; a `Data` write with `wstrb[0]` = 0 does nothing.

**[R013]** `s_axil_bresp` shall be `2'b00` (`OKAY`) at all times. It is a
constant, not a computed response.

**[R014] Read acceptance.** A read is accepted on the first rising `clk` edge at
which `s_axil_arvalid` is 1 and `s_axil_rvalid` is 0. At that edge the addressed
register is sampled into `s_axil_rdata`, `s_axil_arready` becomes 1 for the one
cycle that begins at that edge, and `s_axil_rvalid` becomes 1 and remains 1 until
a rising edge at which `s_axil_rready` is 1, at which it returns to 0.
`s_axil_rdata` shall be stable for as long as `s_axil_rvalid` is 1. While
`s_axil_rvalid` is 1 no further read is accepted.

**[R015]** `s_axil_rresp` shall be `2'b00` (`OKAY`) at all times.

**[R016] Read data is zero-filled.** While `s_axil_rvalid` is 1, every bit of
`s_axil_rdata` that §5 does not list as a field of the addressed register reads
0: bits `[31:16]` of all four registers, `Status[7:4]`, `Command[15:13]`,
`Command[7]` and `Data[31:10]`. Fields are governed by §5 and [R006], not here.

**[R017] The two directions are independent.** A read and a write may be accepted
on the same rising edge; neither shall be delayed, dropped or altered by the
other. When a read of `Status` and a write that clears a latched flag ([R030]–
[R032]) are accepted on the same edge, the read returns the value the flag had
*before* that edge and the clear still takes effect — the read sees the old value
and the write wins the flag.

**[R018]** `s_axil_awprot` and `s_axil_arprot` are accepted and ignored. No
behaviour anywhere in this file depends on them; every protection encoding is
treated identically.

---

## 5. Register map

Four 32-bit registers. All fields are shown at their bit positions; unnamed bits
obey [R016].

### 5.1 `Status` — `0x00`, read/write-1-to-clear

| bit | name | meaning on read |
|---|---|---|
| 0 | `busy` | the module is performing an I2C operation ([R080]) |
| 1 | `bus_cont` | the module has control of the active bus ([R082]) |
| 2 | `bus_act` | the bus is active ([R081]) |
| 3 | `miss_ack` | an acknowledge was missed ([R030], write 1 to clear) |
| 8 | `cmd_empty` | command queue empty ([R043]) |
| 9 | `cmd_full` | command queue full ([R043]) |
| 10 | `cmd_ovf` | command queue overflow ([R031], write 1 to clear) |
| 11 | `wr_empty` | write-data queue empty ([R043]) |
| 12 | `wr_full` | write-data queue full ([R043]) |
| 13 | `wr_ovf` | write-data queue overflow ([R032], write 1 to clear) |
| 14 | `rd_empty` | read-data queue empty ([R043]) |
| 15 | `rd_full` | read-data queue full ([R043]) |

**[R020]** A read of `Status` returns the twelve fields above, sampled at the
accepting edge of [R014], with every other bit 0. A read of `Status` has **no**
side effect: it does not clear a latched flag, does not pop a queue and does not
disturb a bus operation.

### 5.2 `Command` — `0x04`, read/write

| bits | name |
|---|---|
| `[6:0]` | `cmd_address` — 7-bit I2C slave address |
| 8 | `cmd_start` |
| 9 | `cmd_read` |
| 10 | `cmd_write` |
| 11 | `cmd_write_multiple` |
| 12 | `cmd_stop` |

**[R021]** A read of `Command` returns the six fields as they were last written
(subject to [R006] before the first write). Writing `Command` updates the fields
its strobes enable ([R012]) and, when `wstrb[1]` is set, pushes a command onto the
command queue ([R040]). The register keeps the written value after the push, so a
host may push several identical commands by repeating the write, and reading
`Command` back never reflects the queue's state — only the last value written.

### 5.3 `Data` — `0x08`, read/write

| bits | name |
|---|---|
| `[7:0]` | `data` |
| 8 | `data_valid` (read only) |
| 9 | `data_last` |

**[R022]** A read of `Data` returns the head of the read-data queue: bit 8 is 1
if and only if the queue is non-empty at the accepting edge; when bit 8 is 1,
bits `[7:0]` are the oldest byte received from the bus and not yet returned, and
bit 9 is 1 if and only if the read command that received that byte set `cmd_stop`
([R076]). A read of `Data` also pops the queue ([R042]).

A write of `Data` pushes `wdata[7:0]` onto the write-data queue ([R041]); bit 9
is the block-write terminator and is only captured on an atomic 16-bit write,
i.e. with both `wstrb[0]` and `wstrb[1]` set ([R012]). Writing `Data` with
`wstrb[0]` set and `wstrb[1]` clear pushes the byte with `data_last` = 0.
`data_valid` is not writable; `wdata[8]` is ignored.

### 5.4 `Prescale` — `0x0C`, read/write

| bits | name |
|---|---|
| `[15:0]` | `prescale` |

**[R023]** A read of `Prescale` returns the 16-bit register zero-extended to 32
bits. A write updates the byte lanes its strobes enable ([R012]) when
`FIXED_PRESCALE` is 0; when `FIXED_PRESCALE` is non-zero the register is
read-only and a write to it has no effect. The register's meaning is fixed by
[R059]. After reset it holds `DEFAULT_PRESCALE` ([R005]).

Writing `Prescale` while `busy` is 1 is out of contract ([R091]).

---

## 6. Latched error flags

Three `Status` bits are latches cleared by writing 1 to the same bit position.
All three are **sticky**: once set they stay set until explicitly cleared or
until `rst`.

**[R030] `miss_ack` (`Status[3]`).** Set at any rising edge at which the module
samples a **1** on `i2c_sda_i` in the acknowledge window of a byte it
transmitted ([R057]) — that is, whenever a slave failed to acknowledge an address
byte or a written data byte. Cleared by a write to `Status` with `wstrb[0]` = 1
and `wdata[3]` = 1. A clear that coincides with a new missed acknowledge leaves
the flag **set** — the newer event overrides the clear.

**[R031] `cmd_ovf` (`Status[10]`).** Set when a command push ([R040]) is
attempted while the command queue cannot accept it. Cleared by a write to
`Status` with `wstrb[1]` = 1 and `wdata[10]` = 1.

**[R032] `wr_ovf` (`Status[13]`).** Set when a write-data push ([R041]) is
attempted while the write-data queue cannot accept it. Cleared by a write to
`Status` with `wstrb[1]` = 1 and `wdata[13]` = 1.

`rd_empty` / `rd_full` and the four other queue flags are **not** latches: they
report the queues' present occupancy and change on their own.

---

## 7. Queues

**[R040] Command queue.** A write to `Command` with `wstrb[1]` = 1 pushes one
command — the `cmd_address` value in force at the accepting edge together with
the five flags written at that edge — onto the command queue, **unless all five
flags are 0**, in which case nothing is pushed and no overflow is recorded.
Commands are executed strictly in the order pushed ([R070]).

**[R041] Write-data queue.** A write to `Data` with `wstrb[0]` = 1 pushes one
byte and its `data_last` bit onto the write-data queue. Bytes are transmitted in
the order pushed.

**[R042] Read-data queue, read-to-pop.** A read of `Data` pops the head of the
read-data queue if and only if the queue was non-empty at the accepting edge of
[R014] — i.e. if and only if the same read returns `data_valid` = 1. A read that
returns `data_valid` = 0 pops nothing. Bytes are returned in the order received
from the bus. There is no other way to drain the queue.

**[R043] Occupancy flags.** For each queue, `*_empty` shall read 1 exactly when
the queue holds no entry the host can retrieve or the module can execute, and
`*_full` shall read 1 exactly when a further push would be refused (and would
therefore set the matching overflow latch, for the two queues that have one).
`cmd_empty` and `cmd_full` are not required to be mutually exclusive complements:
both are 0 for a partially filled queue, and a queue cannot be simultaneously
empty and full.

**[R044] Capacity.** Each queue shall accept at least **32** pushes issued
back-to-back while the module is unable to drain it, without refusing one and
without setting an overflow latch. More capacity is permitted.

**[R045] Overflow discards.** A push refused because the queue is full shall
discard that push entirely — it shall not overwrite an entry already queued, and
it shall not corrupt the queue's order or occupancy — and shall set the matching
latch ([R031], [R032]). The write itself still completes normally on the AXI4-Lite
side ([R010], [R013]): overflow is reported in `Status`, never as a bus error.

---

## 8. I2C bus signalling

### 8.1 Wire encoding

**[R050] Open drain.** Each of the two bus wires is driven low or released, never
driven high. For `scl`: the module releases the wire when `i2c_scl_o` is 1 and
pulls it low when `i2c_scl_o` is 0. `i2c_scl_i` carries the resulting value of the
wire, which is the logical AND of what every device on the bus drives. `sda`
works the same way with `i2c_sda_o` / `i2c_sda_i`. Below, *SCL* and *SDA* mean the
wire values as seen on `i2c_scl_i` / `i2c_sda_i`.

**[R051] Output enable.** `i2c_scl_t` shall equal `i2c_scl_o` and `i2c_sda_t`
shall equal `i2c_sda_o`, in every cycle, including during and after reset. The
`*_t` outputs exist so the module can drive a tri-state pad whose enable is
active-low (`0` = drive the value on `*_o`, `1` = high-Z); because the value
driven is only ever 0, the enable and the value are the same signal. An
implementation shall not invert either one, and shall not leave `*_t` constant.

**[R052] Idle.** Whenever no transaction is in progress, the module shall release
both wires (`i2c_scl_o` = `i2c_sda_o` = 1). It shall not drive either wire low
except as part of a START, a STOP, a clock pulse or a data/acknowledge bit
described below.

### 8.2 Conditions and frames

**[R053] START.** The module begins a transaction by driving SDA low while SCL is
high, and then driving SCL low. SDA shall stay low for at least `prescale` clock
cycles between that falling edge and the edge on which SCL is driven low.

**[R054] STOP.** The module ends a transaction by releasing SCL while SDA is low,
and then releasing SDA. Both wires shall be released for at least `prescale`
clock cycles before the next START.

**[R055] Repeated START.** Between two phases of the same transaction the module
may issue a repeated START without an intervening STOP: it releases SDA while SCL
is low, releases SCL, then drives SDA low while SCL is high, then drives SCL low.
The bus shall never be released to idle between the two phases.

**[R056] Byte frame.** Every byte on the bus is nine bit slots: eight data slots
**most-significant bit first**, then one acknowledge slot. Each slot is one SCL
pulse. The first byte after a START is the **address byte**:
`{cmd_address[6:0], rw}`, i.e. `cmd_address[6]` in the first slot and the
read/write bit in the eighth, where `rw` is 1 for a read command and 0 for a
write command.

**[R057] Acknowledge.** In the ninth slot of a byte the *receiver* of that byte
drives SDA. When the module transmitted the byte (address byte, or a data byte it
wrote), it shall release SDA for that slot and sample SDA while SCL is high; a
sampled 0 is an acknowledge and a sampled 1 is a missed acknowledge ([R030]).
When the module received the byte, it shall drive the acknowledge slot itself
([R074]).

**[R058] SDA stability.** Outside a START, a STOP and a repeated START, the module
shall change `i2c_sda_o` only while SCL is low, and shall hold it stable for at
least `prescale` clock cycles before SCL rises and until at least `prescale`
clock cycles after SCL falls. A slave sampling SDA anywhere in the SCL-high
window therefore sees the intended bit.

### 8.3 Bit rate

**[R059] The `prescale` law.** With `prescale` = *P* (see [R023]) the module shall
generate every SCL pulse of every byte, and every START and STOP, so that, in
`clk` cycles counted on rising edges:

* SCL is high for **at least 2·*P*** cycles in each pulse;
* SCL is low for **at least 2·*P*** cycles between pulses;
* consecutive SCL rising edges are **at most 4·*P* + 32** cycles apart, unless a
  *wait interval* falls between them.

The first two bounds hold the bus frequency at or below `f_clk / (4 · P)`, which is
what [R023]'s *prescale* means; the third keeps it from falling arbitrarily far
below that ceiling. A **wait interval** is one in which the module holds SCL low
because it is waiting on the host or the slave: for a command or data byte not yet
pushed ([R071]–[R073]), for room in the read-data queue ([R042]), for the
acknowledge decision of [R074], or for a stretched SCL ([R060]). Such an interval
is unbounded; the third bound binds every other edge pair within a transaction.

*P* = 0 is out of contract ([R090]).

**[R060] Clock stretching.** After releasing SCL (`i2c_scl_o` = 1) the module
shall wait until `i2c_scl_i` actually reads 1 before it starts timing the
SCL-high interval of [R059], and it shall not drive SCL low again until it has
seen SCL high for the full interval. A slave that holds SCL low therefore stalls
the transfer without losing a bit, and the transfer resumes correctly when the
slave releases the wire. The module shall not abandon, restart or corrupt a
transaction because of clock stretching, and shall not impose any upper limit on
how long a slave may stretch.

---

## 9. Command execution

**[R070] Command validity.** The module takes commands from the head of the
command queue, in order. A command is a **transfer command** when exactly one of
`cmd_read` and (`cmd_write` or `cmd_write_multiple`) is set. Otherwise:

* If `cmd_stop` is set and none of `cmd_read`, `cmd_write`, `cmd_write_multiple`
  is set, the command is a **stop command** ([R075]).
* In every other case — in particular when `cmd_read` is set together with
  `cmd_write` or `cmd_write_multiple` — the command is **ignored**: it is removed
  from the queue and produces no bus activity and no flag change. Setting read and
  write at the same time is not a way to do both.

Setting more than one of the remaining bits is allowed. Within one command the
order of effects on the bus is: START or repeated START first, then the read or
write, then STOP.

**[R071] Implied START.** A transfer command issues a START (when the bus is
idle) or a repeated START (when this module already holds the bus) if **any** of
the following is true:

* `cmd_start` is set; or
* the bus is not currently held by this module; or
* `cmd_address` differs from the address of the transfer in progress; or
* the direction differs from the transfer in progress.

Otherwise — same address, same direction, `cmd_start` clear — the command
continues the transfer in progress with no repeated START and no second address
byte. A host can therefore stream bytes to one slave with several commands, and
`cmd_start` is only needed to force a repeated START that the rules above would
not produce. One combination is out of contract: see [R097].

If the bus is active but held by another device, the module shall wait for the bus
to become idle and shall then issue a START ([R081]).

The *time* at which that START appears is fixed by this one rule. When the module
does not already hold the bus, the delay from the rising edge that accepts the
`Command` write ([R010]) to the START condition on the wires is an unspecified
*time*: no requirement bounds it above, and [R059]'s edge-pair bound cannot,
because that bound is measured between two SCL rising edges of one transaction
and a transaction's first START has no earlier one. When the module does already
hold the bus, the repeated START falls **inside** a transaction, and its own SCL
release ([R055]) is itself a rising edge of that transaction, so [R059]'s third
bound binds two pairs, at most 4·*P* + 32 clock cycles each: from the previous
phase's last rising edge to that release edge, and from that release edge to the
new phase's first bit-slot rising edge. Either pair is instead unbounded if an
[R059] wait interval falls in it — the module waiting for the next command, whose
contents decide the repeated START and, after a read, [R074]'s acknowledge slot.

**[R072] Write.** A transfer command with `cmd_write` set and
`cmd_write_multiple` clear transmits **exactly one** data byte, taken from the
head of the write-data queue. If the queue is empty the module shall wait, with
SCL low, until a byte is pushed — a wait interval of [R059] — and shall neither
transmit a placeholder nor abandon the transaction. If `cmd_stop` is set, a STOP
follows that byte's acknowledge slot.

**[R073] Write multiple.** A transfer command with `cmd_write_multiple` set
transmits data bytes from the write-data queue until it has transmitted one whose
`data_last` bit ([R041]) is 1; that byte is the last of the block. If `cmd_stop`
is set, a STOP follows the last byte's acknowledge slot. `cmd_write` set together
with `cmd_write_multiple` behaves as `cmd_write_multiple`.

**[R074] Read.** A transfer command with `cmd_read` set receives **exactly one**
data byte, which is pushed onto the read-data queue ([R042]). The module drives
that byte's acknowledge slot as follows:

* **not acknowledged** (SDA released, so the slave reads 1) when the byte is the
  last one the module reads from that slave in this transaction — i.e. when the
  read command sets `cmd_stop`, or when the next command in the queue causes a
  repeated START by [R071];
* **acknowledged** (SDA driven low) when the next command continues reading from
  the same address.

The *time* at which the acknowledge slot is transmitted is unspecified, because
which of the two cases applies is not known until the next command is available:
the module may hold SCL low after the eighth slot until it can decide, which is a
wait interval of [R059] and is therefore unbounded. What is specified is that the
acknowledge slot shall be transmitted before any further bus activity, and that
its value shall be the one listed above. Pushing the received byte onto the
read-data queue shall not be deferred until then — a read command's byte becomes
visible in `Data` without the host having to queue another command.

If `cmd_stop` is set, a STOP follows the acknowledge slot, and the byte is marked
`data_last` ([R076]).

**[R075] Stop.** A stop command issues a STOP if this module is holding the bus,
and is ignored if it is not. When the module is in the middle of a read
transaction, the pending acknowledge slot of [R074] is transmitted as a
not-acknowledge first, then the STOP.

**[R076] `data_last`.** A byte pushed onto the read-data queue carries
`data_last` = 1 if and only if the read command that received it set `cmd_stop`.
Every other received byte carries `data_last` = 0 — including the last byte of a
transaction that a stop command ([R075]), not a read with `cmd_stop`, ends.

**[R077] Missed acknowledge does not abort.** A missed acknowledge sets
`miss_ack` ([R030]) and changes nothing else: the module continues to execute the
command it is running and the commands queued behind it, exactly as if the
acknowledge had been received. A write to a slave that is not present therefore
still puts the data byte on the bus and still issues the STOP its command asked
for.

---

## 10. Status observables

**[R080] `busy` (`Status[0]`).** 1 while the module is carrying out any part of a
command: from the first bus activity a command causes until that command's last
bit slot, STOP included, has been completed. It shall read 0 when the module is
idle with an empty command queue and the bus released, and it shall read 1 while
the module is waiting for a data byte inside a write ([R072]) or being stretched
by a slave ([R060]).

Between the rising edge that accepts a `Command` write ([R010]) and the first bus
activity that command causes, `busy` is an unspecified *value*: that delay is
itself a free *time* ([R071]), so a host that needs to know a command has been
taken up polls `busy` until it reads 1 rather than reading it once.

**[R081] `bus_act` (`Status[2]`).** 1 while the bus is **active**, whoever holds
it: set when a START condition is observed on the wires — SDA falling while SCL is
high — and cleared when a STOP condition is observed — SDA rising while SCL is
high. Because it follows the wires and not this module's intent, an externally
generated START sets it and an externally generated STOP clears it. It reads 0
after reset ([R005]).

**[R082] `bus_cont` (`Status[1]`).** 1 while **this module** holds the active bus:
set once the module has completed a START it generated, cleared once it has
completed a STOP it generated. `bus_cont` = 1 implies `bus_act` = 1; the converse
does not hold, and `bus_cont` shall read 0 for a bus made active by another
device.

---

## 11. Throughput and the measured transaction

The protocol and `prescale` put a **lower** bound on the time a transaction
occupies the bus, and no upper bound. A transaction that addresses a slave and
moves *N* data bytes is `N + 1` byte frames of nine bit slots each, and [R059]
pins each slot at no fewer than `4 * prescale` clock cycles, so the transaction
cannot be made shorter than `9 * (N + 1) * 4 * prescale` clock cycles, plus the
START and STOP conditions.

Nothing bounds it from above. [R059]'s `4 * prescale + 32` binds every pair of
consecutive SCL rising edges of a transaction alike — inside a byte, across a
byte boundary, on each side of a repeated START's own SCL release ([R071]),
before the STOP — but exempts a wait interval, and a module waiting for a queued
command or data byte holds SCL low, so length is implementation-dependent too.

**[R085] The measured transaction.** One *op* is one I2C transaction on the bus:
the interval from the rising `clk` edge at which a START condition is observed on
the bus — `sda` falling while `scl` is high — to the rising `clk` edge at which
the matching STOP condition is observed — `sda` rising while `scl` is high. A
repeated START ([R055]) does **not** end an op, so a transaction with several
phases is one op. The quantity reported as `total_op_cycles` is the sum of those
intervals, counted in rising `clk` edges; `op_count` is the number of completed
intervals. Both are read off the two bus wires only, so they do not depend on any
internal signal.

The hidden evaluator reports that pair. It is reported
for information; §8's bounds are what constrain it, and nothing in this file asks
an implementation to make it larger or smaller than those bounds allow.

---

## 12. Out-of-contract summary

Collected here so nothing has to be inferred. Behaviour in these situations is
**unspecified** and is not exercised:

| tag | situation |
|---|---|
| [R090] | `prescale` = 0. |
| [R091] | A write to `Prescale` accepted while `busy` is 1. |
| [R092] | A second master arbitrating for the bus: any device driving SDA low during a bit slot the module is transmitting, or driving SCL low other than to stretch it ([R060]). |
| [R093] | A slave that stretches SCL while SDA is being changed, or that drives SDA outside its acknowledge slot and its read-data slots. |
| [R094] | The 7-bit addresses reserved by the I2C specification (`0000xxx`, `1111xxx`): they are transmitted as written, with no special meaning. |
| [R095] | Parameter values other than the defaults in `interface.md` §2 — including `CMD_FIFO`, `WRITE_FIFO` or `READ_FIFO` set to 0, and `FIXED_PRESCALE` non-zero. Only the defaults are exercised. |
| [R096] | 10-bit addressing, general-call handling, SMBus timeouts, and any slave-mode operation: this module is a master only, and none of these is implemented. |
| [R097] | A command with `cmd_write_multiple` set, `cmd_write` clear and `cmd_start` clear whose `cmd_address` equals the address of a read transfer this module already has in progress: whether it begins a write behind a repeated START ([R071]) or continues the read is unspecified. Setting `cmd_start`, or setting `cmd_write` as well, makes the intent explicit and is fully specified. |
| — | `s_axil_awvalid` / `s_axil_wvalid` asserted with `s_axil_awaddr`, `s_axil_wdata` or `s_axil_wstrb` changing before an accepting edge (violates [R010]). |
| — | The `Command` register's field bits before the first `Command` write that enables their byte lane, and `Data[9:0]`'s data bits when `data_valid` reads 0 — both named in [R006]. |

Everything not listed here is specified above. The reset state in §3, the decode
in §4 and the frame layout in §8 make the module's behaviour fully determined
from power-up: assert `rst` for at least one rising edge, deassert it, write
`Prescale`, push a command, and the module is in a known state doing a known
thing.

---

## 13. Fixed-payload performance measurement

Performance is effective payload bytes per nanosecond over a fixed workload:
a three-byte write followed by a one-byte read, with one START and STOP for
each transaction. The numerator is four validated data bytes, excluding address
and acknowledge bits. The denominator runs continuously from the first START
through the final STOP, including transaction gaps, host polling and all waits.
The slave acknowledges writes and supplies reads without clock stretching.
The host uses the same command/data sequence and handshake rules for every design.

This separate gate-level replay uses the achieved effective clock period rounded
up to an even number of picoseconds. Its prescale is
`max(1, ceil(20 ns / replay_period))`, within the nonzero 16-bit register range.
The observed clock must match this period; observed SCL high and low intervals
must each satisfy [R059] and be at least 40 ns. The resulting 12.5 MHz ceiling is
the existing synthetic benchmark's `prescale=2`, 10 ns clock boundary, not a
standard I2C speed-grade declaration. The [R059] upper bound also applies within
each transaction, since the fixed performance workload has no missing write
data, read-queue backpressure or peripheral stretching.

The mean of the two START-to-STOP durations is reported separately as short
transaction latency. It is not the throughput denominator. The complete
functional suites and the fixed-clock activity/energy workload are still run
independently with their original timing and acceptance rules.
