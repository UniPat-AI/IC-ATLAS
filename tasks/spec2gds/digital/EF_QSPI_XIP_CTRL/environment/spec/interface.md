# `EF_QSPI_XIP_CTRL` — Interface Specification

This file freezes the module boundary. The behaviour behind that boundary is
specified in `/app/spec/functional.md`. Where the two files both mention
something, they say the same thing; neither overrides the other.

Requirement tags `[Rnnn]` are referenced from `/app/spec/functional.md`.

---

## 1. What the module is

**[R001]** The design is a **Quad I/O SPI flash read controller**. It sits
between a synchronous host and an external SQI (quad-I/O) serial flash memory.
On request it fetches one **16-byte line** starting at the requested byte address and presents it
to the host in parallel.

It is a read-only master. It never programs, erases or writes the flash, it
carries no cache and no bus interface: the host request is a single-cycle
`rd`/`addr` pulse and the answer is a 128-bit output word plus a completion
strobe.

---

## 2. Top module

**[R002]** The top-level module is named exactly `EF_QSPI_XIP_CTRL`. Nothing
else about the module hierarchy is constrained: submodules, their names, their
number and their contents are yours to choose.

**[R003]** The module must elaborate with **no parameter overrides and no
compile-time defines**. Declaring no parameters at all is the simplest way to
satisfy this. Declaring parameters is also acceptable, provided every one of them
already defaults to the value the deliverable is meant to have — in particular a
line size of 16 bytes ([R010]) — because nothing outside the module will pass a
value in.

---

## 3. Port list

**[R004]** The port list is exactly the following eleven ports — no more, no
fewer, with these exact names, directions and widths.

| Port     | Dir | Width | Semantics |
|----------|-----|-------|-----------|
| `clk`    | in  | 1     | Single clock. Every sequential element in the design is clocked from this port, and all synchronous behaviour is on the **rising** edge. |
| `rst_n`  | in  | 1     | **Active-low** reset. See [R030]–[R034]. |
| `addr`   | in  | 24    | Byte address of the line to fetch, `addr[23:0]`. See [R011] and [R041]. |
| `rd`     | in  | 1     | Read request. See [R040]–[R044]. |
| `done`   | out | 1     | Completion strobe for the requested fetch. See [R045]–[R047]. |
| `line`   | out | 128   | The fetched 16-byte line. See [R010] and [R073]. |
| `sck`    | out | 1     | Serial clock to the flash. See [R050]–[R052]. |
| `ce_n`   | out | 1     | **Active-low** chip enable to the flash. See [R053]–[R055]. |
| `din`    | in  | 4     | The four SIO lines as seen by the controller, `din[3:0]`. Input path only. |
| `dout`   | out | 4     | The four SIO lines as driven by the controller, `dout[3:0]`. |
| `douten` | out | 1     | **Active-high, single-bit** output enable for `dout[3:0]`. High means the controller is driving all four SIO lines; low means it has released them. See [R056]–[R058]. |

**[R005]** There is no `busy`, `ready`, `valid`, `error` or `irq` port, and no
bus interface of any kind. Completion is reported only through `done`.

**[R006]** There are no bidirectional or tri-state ports. `dout` and `douten`
are ordinary outputs; the tri-state buffer that turns them into a bidirectional
SIO bus lives outside this module. `din` is an ordinary input and is legal to
sample at any time.

**[R007]** `douten` is **one bit wide and active high**, and it enables all four
SIO lines together. There is no per-line enable, and there is no polarity
inversion: `douten` high means driving.

**[R008]** A conforming declaration is:

```verilog
module EF_QSPI_XIP_CTRL (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [23:0]  addr,
    input  wire         rd,
    output wire         done,
    output wire [127:0] line,
    output wire         sck,
    output wire         ce_n,
    input  wire [3:0]   din,
    output wire [3:0]   dout,
    output wire         douten
);
```

Port *order* is not part of the contract (everything connects by name), but the
names, directions and widths above are.

---

## 4. The line

**[R010]** `line` is 128 bits, i.e. exactly **16 bytes**. Byte *k* of the line,
for `k = 0 .. 15`, occupies `line[8*k+7 : 8*k]`. Byte 0 is therefore in the
least significant byte of `line`.

**[R011]** `addr` is a **byte** address into the flash array, 24 bits, so the
whole 16 MiB address space is addressable. The controller does not align it and
does not mask it: the line it returns starts at exactly the byte `addr` names and
continues upward through `addr + 15` ([R073]). A host that wants aligned lines
zeroes the low four bits itself. Address arithmetic is modulo 2^24: byte *k* of
the line is the flash byte at `(addr + k) mod 2^24` for every `k = 0 .. 15`, so a
fetch that starts within 15 bytes of the top of the array continues at byte 0.

---

## 5. Clocking and reset

**[R030]** `clk` is the only clock **port**: there is no second clock input, no
gated or divided clock arrives from outside, and every sequential element in the
design is therefore clocked from `clk`. The whole design is one synchronous domain
on the **rising** edge of `clk`. The host-side inputs `rst_n`, `rd` and `addr`
change around **falling** `clk` edges, and `done` and `line` are read there, so a
falling-edge design would sample those inputs in the half cycle in which they
change. `din`, `dout` and `douten` are timed against `sck` — see [R052], [R062].

**[R031]** `rst_n` is active low. While `rst_n` is low the module must drive its
reset state, defined as:

| Output   | Reset value |
|----------|-------------|
| `ce_n`   | `1` — the flash is deselected |
| `sck`    | `0` |
| `done`   | `0` |

**[R032]** The reset state must be reached no later than the **first rising edge
of `clk` at which `rst_n` is low**, and must persist for as long as `rst_n`
stays low. Whether the reset path is asynchronous or synchronous to `clk` is
free, as is the reset value of every state element that is not listed in [R031].

**[R033]** `line` has **no specified reset value** and is unconstrained in value
until the first fetch completes. `dout` and `douten` have no specified reset value
either; `dout` is unconstrained in value wherever the controller does not source
the bus — `ce_n` high, the dummy periods, the data phase — and `douten` per [R058].

**[R034]** After `rst_n` is deasserted the module must be idle: `ce_n` high,
`sck` low, `done` low, no flash activity of any kind, until the host makes the
first request ([R040]). `rst_n` is deasserted once and is not asserted again
during a fetch; behaviour when `rst_n` is asserted in the middle of a flash
transaction is not specified.

---

## 6. Handshake summary

The full protocol is in `/app/spec/functional.md`; this is the shape of it.

**[R040]** A request is made by driving `addr` and holding `rd` high across one
rising `clk` edge while the controller is idle. That edge is the **accepting
edge**.

**[R045]** Completion is signalled by `done` going high for a bounded number of
cycles ([R046]) and then low again. `line` is valid from the cycle in which
`done` returns low ([R047]).

There is no way for the host to abort a fetch, and no way for the controller to
report an error: every accepted request eventually completes.
