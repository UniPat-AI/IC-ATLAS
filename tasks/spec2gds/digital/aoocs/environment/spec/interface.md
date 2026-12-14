# Interface — `ocs_audio`

This file freezes the module name and the port list. It is normative: the
synthesized top module must match it name for name, direction for direction,
and bit for bit — including the two ports whose ranges do not start at zero.
`/app/spec/functional.md` gives the behaviour.

## Top module

```
ocs_audio
```

One Verilog module named `ocs_audio` is the top. You may add as many submodules
as you like; the top module's name and ports may not change.

## Parameters

There are none. The module is not parameterized and must not become
parameterized: nothing outside it supplies an override, and the graded
configuration is the one described here.

## Ports

29 ports, 207 port bits. `CLK_I` is the only clock. `reset_n` is the only
reset and it is asynchronous.

| Port | Dir | Width | Semantics |
|---|---|---|---|
| `CLK_I` | input | 1 | Clock. Every input is sampled and every registered output changes on the rising edge. |
| `reset_n` | input | 1 | Reset, active low, **asynchronous**. See `/app/spec/functional.md` §3. |
| `CYC_O` | output | 1 | Wishbone master cycle. Asserted for the duration of a fetch cycle. |
| `STB_O` | output | 1 | Wishbone master strobe. Asserted to request one transfer. |
| `WE_O` | output | 1 | Wishbone master write enable. This module only ever reads. |
| `ADR_O` | output | `[31:2]` (30) | Wishbone master address, **declared `[31:2]`, not `[29:0]`**. It is a 32-bit byte address with the two low bits omitted, i.e. a word address that carries its own bit numbering. |
| `SEL_O` | output | `[3:0]` (4) | Wishbone master byte selects. Bit `i` selects the byte in `master_DAT_I[8i+7:8i]`. |
| `master_DAT_I` | input | `[31:0]` (32) | Wishbone master read data: the 32-bit word at `ADR_O`. Big-endian halfwords, see `/app/spec/functional.md` §8.4. |
| `ACK_I` | input | 1 | Wishbone master acknowledge, from the fetch peer. |
| `CYC_I` | input | 1 | Wishbone slave cycle, from the register-writing peer. |
| `STB_I` | input | 1 | Wishbone slave strobe, from the register-writing peer. |
| `WE_I` | input | 1 | Wishbone slave write enable. 1 = write, 0 = read. |
| `ADR_I` | input | `[8:2]` (7) | Wishbone slave address, **declared `[8:2]`, not `[6:0]`**. The 9-bit byte address of the addressed register word is `{ADR_I, 2'b00}`; bits above 8 are not brought into the module and are decoded outside it. |
| `SEL_I` | input | `[3:0]` (4) | Wishbone slave byte selects. Bit `i` selects the byte in `slave_DAT_I[8i+7:8i]`. |
| `slave_DAT_I` | input | `[31:0]` (32) | Wishbone slave write data. Big-endian byte lanes, see `/app/spec/functional.md` §5.1. |
| `ACK_O` | output | 1 | Wishbone slave acknowledge. |
| `pulse_color` | input | 1 | One-cycle-wide enable pulse marking one colour-clock period. It is the only thing that advances audio time; see `/app/spec/functional.md` §7. |
| `line_start` | input | 1 | One-cycle-wide enable pulse marking the start of one video scanline. It is the only thing that starts or refills a DMA block; see `/app/spec/functional.md` §8.1. |
| `dma_con` | input | `[10:0]` (11) | Live copy of the chip's DMA control register. Bit 9 is the global DMA enable; bits 3..0 are the per-channel DMA enables for channels 3..0. Bits 10 and 8..4 are not read by this module. |
| `adk_con` | input | `[14:0]` (15) | Live copy of the chip's audio/disk control register. Bits 3..0 select volume modulation for channels 3..0; bits 7..4 select period modulation for channels 3..0. Bits 14..8 are not read by this module. |
| `audio_irq` | output | `[3:0]` (4) | One interrupt request line per channel, bit `c` for channel `c`. Each is a single-cycle pulse; see `/app/spec/functional.md` §9. |
| `volume0` | output | `[5:0]` (6) | Channel 0 volume presented to the sound driver, 0..63. See `/app/spec/functional.md` §10. |
| `volume1` | output | `[5:0]` (6) | Channel 1 volume presented to the sound driver, 0..63. |
| `volume2` | output | `[5:0]` (6) | Channel 2 volume presented to the sound driver, 0..63. |
| `volume3` | output | `[5:0]` (6) | Channel 3 volume presented to the sound driver, 0..63. |
| `sample0` | output | `[7:0]` (8) | Channel 0 current 8-bit sample presented to the sound driver. See `/app/spec/functional.md` §7.2. |
| `sample1` | output | `[7:0]` (8) | Channel 1 current 8-bit sample presented to the sound driver. |
| `sample2` | output | `[7:0]` (8) | Channel 2 current 8-bit sample presented to the sound driver. |
| `sample3` | output | `[7:0]` (8) | Channel 3 current 8-bit sample presented to the sound driver. |

### Declaration order

The port list is frozen in this order, which is the order of the table above:

```
CLK_I, reset_n,
CYC_O, STB_O, WE_O, ADR_O, SEL_O, master_DAT_I, ACK_I,
CYC_I, STB_I, WE_I, ADR_I, SEL_I, slave_DAT_I, ACK_O,
pulse_color, line_start, dma_con, adk_con, audio_irq,
volume0, volume1, volume2, volume3,
sample0, sample1, sample2, sample3
```

Nothing that instantiates the module in the graded flow relies on positional
association, but the order is part of the frozen interface and changing it is a
change to the interface.

### Two interfaces, two roles

`CYC_O STB_O WE_O ADR_O SEL_O master_DAT_I ACK_I` is a Wishbone **master**
interface: this module drives it to fetch sample data out of memory. `WE_O` is
an output because this module decides the direction, and it always reads.

`CYC_I STB_I WE_I ADR_I SEL_I slave_DAT_I ACK_O` is a Wishbone **slave**
interface: an external bus master drives it to write this module's registers.

The `master_` and `slave_` prefixes on the two data inputs say which interface
the port belongs to, not which direction the data travels; both are inputs
because the module reads on one interface and is written on the other.

### There is no read-data output

The slave interface has no `DAT_O`. The registers of this module are
write-only, and a read transaction on the slave interface is acknowledged
without returning anything. This is not an omission from this file — no such
port exists and none may be added. `/app/spec/functional.md` §5.4 states what a
read must do.

### Constant outputs

`WE_O` and `SEL_O` are outputs, but no input can change them: `WE_O` is 0 and
`SEL_O` is `4'b1111` at every instant, including while `reset_n` is low.
`/app/spec/functional.md` §3 and §8.2 restate this as behaviour.
