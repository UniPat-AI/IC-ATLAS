# `uart` — functional specification (normative)

A full-duplex asynchronous serial transceiver ("UART") with an AXI4-Stream byte
interface on the parallel side and one transmit and one receive wire on the
serial side. The parallel side hands characters in and out; the serial side
frames them.

This file specifies **observable behaviour at the module boundary only**: what
appears on the output ports, and when, in response to the input ports. It does
not prescribe internal structure — any state encoding, counter arrangement or
pipeline is acceptable as long as the boundary behaviour below holds.

The port list, widths and directions are frozen in `interface.md`. Requirement
tags `[Rnnn]` are stable identifiers; they are referenced from the port table
.

Keywords: **shall** = required; **may** = permitted; **unspecified** = deliberately
outside the contract, may do anything that does not violate another requirement.

---

## 1. Overview

* Transmit path: a byte arriving on the AXI4-Stream input is serialised onto
  `txd` as one asynchronous character frame.
* Receive path: a character frame arriving on `rxd` is deserialised and presented
  as a byte on the AXI4-Stream output.
* Both paths run concurrently and independently **[R050]**. Neither direction may
  stall, corrupt or delay the other, and activity in one direction shall not
  disturb the other's status or error outputs.
* Both paths take their bit rate from the same `prescale` input **[R023]**.
* `DATA_WIDTH` (default 8) is both the parallel data width and the number of data
  bits in a frame **[R002]**. Everything below is written for the general case;
  all checks use the default value 8.

---

## 2. Clocking

**[R003]** `clk` is the single clock. Every state change shall be synchronous to
its **rising** edge. No output may be a combinational function of `rxd`, and no
output may change other than in response to a rising `clk` edge (after the
deassertion of `rst`).

**[R030]** `rxd` is asynchronous to `clk`. It shall be registered before it is
used to make any decision; the implementation shall not use it combinationally.
Consequently the receiver's view of the line may lag the wire by a small, fixed
number of clock cycles, and every timing requirement in §6 is expressed as a
tolerance window wide enough to absorb that lag.

---

## 3. Reset

**[R004]** `rst` is **active-high and synchronous**: it takes effect on rising
edges of `clk` at which it is 1. A pulse that does not cover a rising edge need
not be observed.

**[R005]** On any rising edge at which `rst` is 1, the module shall enter the
following observable state, and shall present it from that edge onward for as
long as `rst` remains 1:

| output | value during and immediately after reset |
|---|---|
| `txd` | `1` (line idle) |
| `s_axis_tready` | `0` |
| `m_axis_tvalid` | `0` |
| `m_axis_tdata` | all zeros |
| `tx_busy` | `0` |
| `rx_busy` | `0` |
| `rx_overrun_error` | `0` |
| `rx_frame_error` | `0` |

**[R007]** Reset dominates every other input. While `rst` is 1:

* no character shall be started on `txd`, whatever `s_axis_tvalid` is doing;
* no character shall be assembled from `rxd`, whatever the line is doing — in
  particular a low `rxd` during reset shall not be latched as a start bit, and
  `rx_busy` shall stay 0;
* any character in progress in either direction is abandoned. Nothing about it is
  retained: the transmitter does not resume it and no error is reported for it.

**[R006]** After the last rising edge at which `rst` is 1 ("reset deassertion"),
`s_axis_tready` shall be 1 no later than **2 clock cycles** later, and `txd`
shall be 1 throughout. The first legal transaction after reset is an input
handshake as described in §5.1; it needs no priming sequence, no configuration
write and no idle delay beyond those 2 cycles.

---

## 4. Bit rate: `prescale`

**[R023]** One bit time on the wire — the *bit period* — is

```
B = 8 * prescale        clock cycles
```

so `prescale = f_clk / (baud * 8)`. `prescale` is a 16-bit unsigned input, not a
parameter, so the bit rate is changeable at run time.

* `prescale` is **not buffered**. It shall be treated as continuously live: the
  implementation is not required to latch it at the start of a character.
* The driver shall hold `prescale` constant while `tx_busy` or `rx_busy` is 1, and
  for at least one bit period before a character starts in either direction.
* `prescale` shall be at least 1 **[R060]**. `prescale = 0` is unspecified.
* Behaviour when `prescale` changes while a character is in flight is
  **unspecified** **[R063]**.

Throughout this document `B` means `8 * prescale` clock cycles, evaluated with
the (constant) `prescale` value in force for the character under discussion.

---

## 5. Transmit path

### 5.1 Input handshake

**[R010]** `s_axis_tdata`/`s_axis_tvalid`/`s_axis_tready` form a standard
AXI4-Stream interface. A byte is **accepted** on a rising `clk` edge at which
`s_axis_tvalid` and `s_axis_tready` are both 1; that edge is the *acceptance
edge*. Rules:

* The source may assert `s_axis_tvalid` before, at the same time as, or after
  `s_axis_tready`; the module shall not require any particular order.
* Once `s_axis_tvalid` is asserted, the source keeps it asserted with
  `s_axis_tdata` unchanged until an acceptance edge occurs.
* `s_axis_tready` shall not depend on `s_axis_tvalid` in a way that creates a
  combinational loop; asserting `s_axis_tready` while `s_axis_tvalid` is 0 is
  normal and shall not by itself start a character.
* `s_axis_tready = 1` is a commitment: if `s_axis_tvalid` is 1 at the next rising
  edge, the byte is taken at that edge.

**[R011]** `s_axis_tready` shall be 0 for the whole time the transmitter cannot
take another byte, and shall be 1 again no later than **`4 * prescale` clock
cycles** after the end of that character's stop-bit period (§5.2). It shall not
be asserted at a moment when a byte offered on that edge would be lost.

**[R012]** Every accepted byte produces **exactly one** character on `txd`. No
accepted byte is dropped, duplicated, reordered or merged with another. If
`s_axis_tvalid` is held high continuously with a new byte, characters shall be
emitted back to back at the earliest moment allowed by [R011] and §5.2.

**[R024]** `txd` shall be 1 (idle) whenever no character is being transmitted. In
particular, an idle `s_axis_tvalid` shall never produce a start bit, and no
spurious edge shall appear on `txd` between characters.

### 5.2 Character frame on `txd`

**[R020]** One character on the wire consists of, in order:

| slot k | contents | duration |
|---|---|---|
| 0 | **start bit**, level `0` | exactly `B` cycles **[R021]** |
| 1 … `DATA_WIDTH` | **data bits**, `s_axis_tdata[0]` first (LSB first) | exactly `B` cycles each **[R021]** |
| `DATA_WIDTH+1` | **stop bit**, level `1` | at least `B` cycles **[R022]** |

There is no parity bit and no second stop bit. After the stop bit the line stays
at `1` until the next start bit.

**[R021]** The start bit and each data bit shall occupy exactly `B = 8 * prescale`
clock cycles on `txd`. Slot boundaries are therefore at `t_fall + k*B` where
`t_fall` is the rising `clk` edge on which `txd` goes low for the start bit.
In particular, the value of `txd` at the centre of slot `k` is the value listed in
the table above, for every `k` in `0 … DATA_WIDTH+1`.

**[R022]** The stop bit holds `txd` at `1` for **at least** `B` cycles. An
implementation may extend the inter-character gap; it may not shorten it.

**[R025]** The start bit shall begin no later than **4 clock cycles** after the
acceptance edge.

### 5.3 `tx_busy`

**[R040]** `tx_busy` shall be

* `1` from no later than **1 clock cycle** after the acceptance edge, continuously
  through at least the centre of the stop-bit slot;
* `0` once the transmitter is idle — specifically, by `4 * prescale` cycles after
  the end of the stop-bit period, provided no further byte has been accepted;
* `0` whenever no character is in flight, including immediately after reset.

`tx_busy` is a level, not a strobe.

---

## 6. Receive path

### 6.1 Framing and sampling

The receiver watches the registered `rxd` line, which is idle high.

**[R031] Start detection and validation.** A high-to-low transition on `rxd` is a
candidate start bit. The receiver shall re-examine the line once more, at a point
**no earlier than `B/4` and no later than `3B/4`** after the falling edge:

* if the line is **low** there, the start bit is accepted and the frame proceeds;
* if the line is **high** there, the candidate is abandoned. No character is
  produced, **no error strobe is emitted**, and the receiver returns to watching
  for a falling edge. This is how noise and pulses shorter than about a quarter of
  a bit period are rejected.

**[R032] Data sampling.** Each data bit shall be sampled once, at a point within
the **middle half** of its slot — that is, in `[t_fall + k*B + B/4,
t_fall + k*B + 3B/4]` for slot `k` — and the bits shall be assembled LSB first:
the first data bit received becomes `m_axis_tdata[0]`.

**[R033] Stop bit.** The stop-bit slot is sampled by the same rule. If it reads
`1`, the character is complete and valid; see §6.2. If it reads `0`, see §6.3.

The receiver shall accept characters whose bit period is `B = 8 * prescale`
cycles, with slots delimited exactly as in §5.2. It shall accept **back-to-back
characters with no idle gap** — a start bit beginning immediately at the end of
the previous character's stop-bit period **[R039]**.

### 6.2 Output handshake

**[R034]** On completion of a valid character:

* `m_axis_tdata` shall present the received character and `m_axis_tvalid` shall be
  1, **no later than the end of the stop-bit period**;
* `m_axis_tvalid` shall stay 1 and `m_axis_tdata` shall stay unchanged until a
  rising edge at which `m_axis_tready` is also 1 (the *pop edge*), or until a new
  character overwrites it per §6.4;
* at the pop edge the character is consumed: `m_axis_tvalid` shall be 0 from that
  edge onward, unless a new character completes on the same edge or later;
* `m_axis_tready` may be held high permanently. The receiver shall not require
  `m_axis_tready` to be low at any time.

The value of `m_axis_tdata` while `m_axis_tvalid` is 0 is not part of the
contract, except immediately after reset, where it is zero **[R005]**.

### 6.3 Framing error

**[R035]** If the stop-bit slot reads `0`, the character is a framing error:

* `rx_frame_error` is pulsed for exactly one clock cycle, within the stop-bit
  period **[R037]**;
* the character is **discarded**: `m_axis_tvalid` is not asserted for it and
  `m_axis_tdata` is not modified. Any character already held in the output
  register is untouched and still poppable;
* `rx_overrun_error` is **not** asserted for a framing error.

**Unspecified [R061]:** what the receiver does with the line between the framing
error and the moment `rxd` has been continuously high for one full bit period. It
may look for a new start bit in the still-low line, or wait for the line to go
idle first. Once `rxd` has been idle high for one bit period, the receiver shall
be back in the state described by [R038] (`rx_busy = 0`) and shall correctly
receive the next character.

### 6.4 Overrun

**[R036]** If a character completes while `m_axis_tvalid` is still 1 — the
previously received character has not yet been popped — then:

* `rx_overrun_error` is pulsed for exactly one clock cycle **[R037]**;
* `m_axis_tdata` is **overwritten** with the newly completed character and
  `m_axis_tvalid` stays 1. **The previously held, unread character is lost.**

The newest character always wins. This is the only circumstance in which a
character that reached the output register is discarded without being popped.

**Unspecified [R062]:** the case where a character completes on the *same* rising
edge as the pop edge of the character already held. An implementation may or may
not report an overrun for that edge.

### 6.5 Error strobes

**[R037]** `rx_overrun_error` and `rx_frame_error` are **single-cycle strobes**,
not sticky flags: each is asserted for exactly one clock cycle per event and is 0
in every other cycle. They are never asserted while `rst` is 1, and neither is
asserted for a rejected start bit per [R031]. There is no way to clear them and
nothing to clear.

### 6.6 `rx_busy`

**[R038]** `rx_busy` shall be

* `1` from no later than `B/4` after the falling edge of a candidate start bit;
* `1` continuously while a character is being assembled;
* `0` no later than `B/4` after the end of the stop-bit period of a character
  (valid, overrun or framing error alike), and no later than `B` after a start
  candidate is abandoned per [R031];
* `0` whenever the receiver is idle, including immediately after reset.

`rx_busy` is a level, not a strobe. It says nothing about whether a character is
waiting in the output register — that is `m_axis_tvalid`.

---

## 7. Loopback

**[R051]** The two paths are consistent with each other: if `txd` is wired
directly to `rxd` with the same `prescale`, every byte accepted on the input
stream shall reappear, unchanged, on the output stream, with no framing error and
no overrun (given a sink that pops each character before the next completes).
This follows from §5.2 and §6.1 and is stated so it can be relied on.

---

## 8. Throughput

The character time on the wire is fixed by the protocol: `DATA_WIDTH + 2` bit
periods, i.e. `8 * prescale * (DATA_WIDTH + 2)` clock cycles. An implementation
cannot make a character shorter without violating §5.2.

**[R070]** The only latency an implementation controls is the turnaround between
characters, and [R011] bounds it: `s_axis_tready` returns within `4 * prescale`
cycles of the end of the stop-bit period. The observable per-character latency is
therefore the number of clock cycles from the acceptance edge to the edge after
which `s_axis_tready` reads 1 again, and it lies in

```
[ 8 * prescale * (DATA_WIDTH + 2) , 8 * prescale * (DATA_WIDTH + 3) ]
```

The hidden evaluator reports that quantity summed over
the characters it sends, as `total_op_cycles` over `op_count`; one "op" there is
one transmitted character. Because the count is protocol-bound, it is reported
for information and is not something an implementation can trade away.

---

## 9. Out-of-contract summary

Collected here so nothing has to be inferred. Behaviour in these situations is
**unspecified** and is not exercised:

| tag | situation |
|---|---|
| [R060] | `prescale = 0`. |
| [R063] | `prescale` changes while `tx_busy` or `rx_busy` is 1. |
| [R061] | Receiver activity between a framing error and `rxd` having been idle high for one bit period. |
| [R062] | A character completing on the same rising edge as the pop edge of the character already held. |
| — | `s_axis_tvalid` asserted with `s_axis_tdata` changing before an acceptance edge (violates [R010]). |
| — | `rxd` frames whose bit period is not `8 * prescale` cycles, or which carry a different number of data bits than `DATA_WIDTH`. |
| — | `DATA_WIDTH` other than 8 (permitted, never required — see `interface.md` §2). |

Everything not listed here is specified above, and the reset state in §3 plus the
frame layout in §5.2 and §6.1 make the module's behaviour fully determined from
power-up: assert `rst` for at least one rising edge, deassert it, and the module
is in a known state.
