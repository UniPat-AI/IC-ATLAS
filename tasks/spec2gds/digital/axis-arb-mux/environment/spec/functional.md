# Functional specification — `axis_arb_mux`

A four-input, one-output AXI4-Stream arbitrated multiplexer. Four independent
byte streams arrive on `s_axis_*` inputs `0` to `3`; one byte stream leaves on
`m_axis_*`. Every frame that the module accepts on an input comes out on the
output, whole and unaltered, and frames are never interleaved with each other.
When more than one input has a frame waiting, input `0` wins, then `1`, then `2`,
then `3`; §6 states exactly when that is required. The port list and the parameter
list are frozen in `/app/spec/interface.md`.

The module comes from a family of stream multiplexers whose parameters switch
optional stream fields on and off and switch the arbitration policy between fixed
priority and round robin. This specification covers exactly one configuration —
the default one, listed in `/app/spec/interface.md`: `tuser` and `tlast` carried,
`tkeep` / `tid` / `tdest` not carried, fixed priority with input `0` highest.
**Nothing below requires round-robin behaviour, `tid` routing, `tkeep` masking, or
any other parameter setting; do not implement them, and do not let a guess about
them change what you do at the default setting.**

Everything here is stated at the ports, on clock edges. Nothing here constrains
how you build the inside.

---

## 1. Conventions

* `clk` is the only clock. Every input is sampled at its rising edge and every
  output changes only at its rising edge.
* "Cycle N" means the interval between rising edge N and rising edge N+1. An
  output "in cycle N" is the value driven by rising edge N and held for the whole
  of cycle N. An input "in cycle N" is the value present at rising edge N+1 —
  that is, the value the design sees at the edge that ends cycle N.
* **Input `i`** means the set of signals belonging to the `i`-th AXI4-Stream
  input: `s_axis_tvalid[i]`, `s_axis_tready[i]`, `s_axis_tlast[i]`,
  `s_axis_tuser[i]`, `s_axis_tkeep[i]`, and the byte `s_axis_tdata[8i+7:8i]`,
  with `s_axis_tid[8i+7:8i]` and `s_axis_tdest[8i+7:8i]`. There are four of them,
  `i = 0, 1, 2, 3`.
* A **beat transfers** on an interface in cycle N when that interface's `tvalid`
  and `tready` are both 1 at the rising edge that ends cycle N. A beat that
  transfers on an input is **accepted**; a beat that transfers on the output is
  **delivered**.
* A **frame** is the run of beats transferred on one interface up to and
  including the beat whose `tlast` is 1. A frame's **length** `K` is its number
  of beats, `K >= 1`. Its **payload** is the sequence of `tdata` bytes of its
  beats, in order, together with the `tuser` bit of each beat.
* An input **offers** a frame in cycle N when it has `tvalid` high in cycle N and
  the beat it is offering is beat `0` of a frame the design has not yet begun to
  deliver.
* An input's frame is **in flight** from the cycle in which its beat `0` is
  accepted until the cycle in which its `tlast` beat is delivered.
* The design is **quiescent** in cycle N when no frame is in flight in cycle N-1
  and `m_axis_tvalid` was 0 in cycles N-1 and N. Arrivals in N cannot defeat it.

## 2. What the four sources and the one sink guarantee

These are AXI4-Stream rules (ARM IHI 0051A) that the peers obey. They are
preconditions. Do not spend logic checking or enforcing them, and do not rely on
anything outside them.

1. A source does not withdraw `tvalid` once asserted until the beat has
   transferred, and holds `tdata`, `tlast` and `tuser` unchanged for that beat
   while it waits (IHI 0051A §2.2.1).
2. A source may leave `tvalid` low for any number of cycles between beats of a
   frame, including between the frame's last two beats. A gap does not end a
   frame; only a transferred beat with `tlast` high does.
3. A source presents the beats of one frame in order, and does not begin a new
   frame on the same input until the previous frame's `tlast` beat has been
   accepted.
4. `tvalid` on one input is independent of `tvalid` on any other input and of
   `m_axis_tready`. Any subset of the four inputs may be offering at once, and
   the sink may raise and lower `m_axis_tready` freely on any cycle, with no
   relation to `tvalid`.
5. Every source holds its `tvalid` low in every cycle in which `rst` is 1.
6. The sink will eventually accept: `m_axis_tready` is not held low forever.

## 3. Reset

`rst` is synchronous and active high. It is sampled at the rising edge of `clk`
like any other input.

**R-R1.** One rising edge with `rst` high is enough. In the cycle following any
rising edge at which `rst` was 1, `m_axis_tvalid` must be 0.

**R-R2.** A reset discards state, it does not pause it. After a reset, every
frame that was in flight or buffered is gone: no beat of it may ever be delivered,
and every input must be ready to take a fresh frame starting at its beat `0`. A
partially delivered frame is simply truncated — nothing is required to mark the
truncation, and no `tlast` is owed for it.

**R-R3.** Reset may be applied at any time, including in the middle of a frame on
any input and in the middle of delivering a frame, and it must have the effect of
R-R1 and R-R2 in every such case.

**R-R4.** Correct behaviour after reset must not depend on the power-up value of
any register. Registers come up unknown on real hardware. One `rst` pulse of one
cycle, with the inputs idle as §2 rule 5 guarantees, must be enough to put every
output into a defined state.

**R-R5.** Once a reset has been applied, every output must hold a defined `0` or
`1` on every bit, in every cycle, for the rest of the run — including
`s_axis_tready` while the design is idle, and including `m_axis_tvalid`,
`m_axis_tkeep`, `m_axis_tid` and `m_axis_tdest` when nothing is being delivered.
An output that is left undriven, or that depends on an unreset register, does not
meet this.

*(In RTL simulation a purely combinational output can read as `x` before the very
first transition of any input, because no event has yet triggered the block that
drives it. That is a simulation artefact and not what R-R5 is about; the
requirement is checked from a point at which input activity has already
occurred.)*

## 4. The input side

**R-I1.** `s_axis_tready[i]` high in cycle N means the beat that input `i` is
presenting in cycle N is accepted at the rising edge that ends cycle N. Nothing
else is signalled by it. `s_axis_tready[i]` may be high in a cycle in which
input `i` is offering nothing; the design must not treat that as a transfer.

**R-I2.** `s_axis_tready[i]` may be raised and lowered freely; there is no
requirement to keep it high once asserted, and no requirement that it be high in
any particular cycle beyond the progress requirements of §6 and §7.

**R-I3.** `s_axis_tkeep`, `s_axis_tid` and `s_axis_tdest` are ignored inputs at
this configuration. They carry no information the output conveys (see R-D5), and
they may take any value at any time, including changing on a cycle in which a
beat is being offered and held. No behaviour anywhere in this specification may
depend on them. Reading them is harmless; letting them change anything is a
defect.

**R-I4.** A gap on an input (§2 rule 2) does not end a frame and does not release
the input's claim on the output. Which means, together with R-D4: an input that
has begun a frame and then stalls holds up the output until it continues. That is
permitted and expected. Do not "skip ahead" to another input to fill the gap.

## 5. What comes out

**R-D1.** Every frame accepted on an input is delivered on the output exactly
once. No frame is dropped, duplicated, reordered with respect to other frames of
the same input, merged with another frame, or split. The only exception is a
reset, which discards frames under R-R2.

**R-D2.** A delivered frame's payload is byte-for-byte the payload of the frame
that was accepted: beat `j` of the delivered frame carries the `tdata` byte and
the `tuser` bit of beat `j` of the accepted frame, for every `j`.

**R-D3.** `m_axis_tlast` is 1 on exactly the last beat of each delivered frame
and 0 on every other delivered beat. A delivered frame therefore has the same
length `K` as the accepted frame it came from.

**R-D4.** Frames are not interleaved. From the beat that begins a delivered frame
to the beat that carries its `tlast`, every beat delivered belongs to that frame.
Equivalently: once the first beat of a frame has been delivered, no beat of any
other frame may be delivered until that frame's `tlast` beat has been delivered.

**R-D5.** On every delivered beat:

| Output | Required value |
|---|---|
| `m_axis_tkeep` | `1'b1` |
| `m_axis_tid` | `10'd0` |
| `m_axis_tdest` | `8'd0` |

These three are constants at this configuration, because `KEEP_ENABLE`,
`ID_ENABLE` and `DEST_ENABLE` are all 0. `m_axis_tkeep` is 1 rather than 0
because a beat that carries no `tkeep` information carries a full data word.
Under R-R5 all three must be defined in cycles that deliver no beat too, and
their value there is free — except that R-D8 holds `m_axis_tkeep` in a stall.

**R-D6.** Frames from the same input are delivered in the order they were
accepted on that input. Frames from different inputs are ordered by §6.

**R-D7.** `m_axis_tvalid` must be 0 in every cycle in which the design has no
beat to deliver. In particular, a quiescent design with all four inputs idle
holds `m_axis_tvalid` low.

**R-D8.** The design may not wait for `m_axis_tready` before asserting
`m_axis_tvalid`: in every cycle in which it has a beat available to deliver,
`m_axis_tvalid` is 1, whatever `m_axis_tready` does. And a beat once offered must
not change or vanish before it is accepted: if `m_axis_tvalid` is 1 and
`m_axis_tready` is 0 in cycle N, then in cycle N+1 `m_axis_tvalid` is still 1 and
`m_axis_tdata`, `m_axis_tlast`, `m_axis_tkeep` and `m_axis_tuser` still hold
their cycle-N values. Both halves are IHI 0051A §2.2.1 for the design as source.

## 6. Arbitration

At this configuration arbitration is a **fixed priority**: input `0` is the
highest and input `3` the lowest.

**R-A1 — arrival together, from idle.** If the design is quiescent in cycle N and
two or more inputs all begin offering the first beat of a frame in cycle N, those
frames are delivered in increasing input order relative to each other: a lower
input arriving later may be delivered in between them but may not reorder them.

**R-A2 — waiting through a hand-over.** A frame is **waiting** in cycle N if
its beat `0` was offered at its input in cycle N or earlier and the design has
not begun to deliver it, whether beat `0` is still at the pin or has already been
accepted into the design. For a delivered frame `F`, let `A` be the cycle in which
`F`'s `tlast` beat was accepted at its input and `D` the cycle in which that beat
is delivered. If some frame other than `F` is waiting in every cycle from `A - 3`
to `D`, the frame delivered next after `F` is on that frame's input or a lower one.

**R-A3 — no preemption.** R-D4 applies to arbitration as well as to the datapath:
a frame that has begun delivery is never preempted. A frame offered on input `0`
waits for a frame from input `3` that is already being delivered, however long
that frame is.

**R-A4 — no fairness.** There is no fairness requirement and starvation is
allowed. If input `0` offers frames back to back forever, inputs `1`, `2` and `3`
may be served never. Do not add a rotating or ageing mechanism: a design that
rotates priority after serving an input will deliver waiting frames in the wrong
order under R-A2, which is what separates this configuration from round robin.

**R-A5 — progress.** Every frame offered on an input is eventually delivered,
provided `m_axis_tready` is eventually high (§2 rule 6) and no higher-priority
input keeps offering. The design may not deadlock, and it may not need an idle
cycle inserted by the sources or the sink in order to make progress.

R-A2's window reaches three cycles back from `A` because an implementation is
allowed to register its arbitration decision, and forward to `D` because the cycle
in which a design commits to the next frame is not observable at the ports — it may
be anywhere in that span. A frame that starts waiting inside the window, or stops
waiting inside it, is therefore not covered by R-A2. What R-A2 does require is that
a frame waiting across the whole window is never passed over for a higher input.

## 7. Latency and throughput

The definitions in this section govern the operation timing measured by the grader.

* A frame is **timed** when it is delivered in a timed section: a section in
  which exactly one input port is used, `m_axis_tready` is held high for the
  whole section, the testbench never pauses between beats, and the design is
  quiescent — §1's definition, the only one this contract has — in the cycle in
  which beat `0` of the frame is first offered. Frames delivered in any other
  section are checked for correctness but are not timed and contribute nothing
  to the cycle totals.
* For a timed frame `f`, `O(f)` is the cycle in which the testbench first asserts
  `s_axis_tvalid` for beat `0` of `f`, `D(f)` is the cycle in which the beat
  carrying `tlast` of `f` transfers on `m_axis_*`, and the latency is

  ```
  L(f) = D(f) - O(f) + 1
  ```

  counted inclusively at both ends. One **op** is one timed frame, whatever its
  length.

**R-L1.** For every timed frame of length `K`:

```
K + 1  <=  L  <=  K + 3
```

**R-L2.** The lower bound is not reachable at `L = K`: a beat accepted at the
rising edge that ends cycle N may be delivered at the rising edge that ends cycle
N+1 at the earliest, never at the same edge. The output is a registered boundary,
not a wire.

**R-L3.** The upper bound is the throughput requirement, and on a long frame it
is the binding one. Three cycles of slack are allowed for a whole frame, not per
beat: with `m_axis_tready` held high and a source that never pauses, a conforming
design delivers one beat per cycle from the moment delivery starts until `tlast`.
A design that inserts a bubble every few beats will pass §5 and fail R-L1 on a
long timed frame.

**R-L4.** R-L1 must hold for the first timed frame after reset and for every
timed frame after that, whatever traffic, backpressure or reset came before. A
design that meets the bound only from a cold start is not conforming.

Where in the band `K + 1` to `K + 3` your design lands is a design choice, and it
is measured. `L = K + 1` is one registered output boundary; `L = K + 2` is two;
`L = K + 3` is three. All three conform, and each boundary you add costs one cycle
of latency per frame and nothing else — provided the boundary does not also cost
throughput, which R-L3 forbids independently. The deeper pipeline usually buys a
shorter achievable clock period, and the score depends on both, so this is a real
trade-off rather than a free choice — see §10.

## 8. Worked timing example

One 2-beat frame on input `1`, nothing on the other three inputs,
`m_axis_tready` held high, offered from a quiescent design. Payload bytes `A0`,
`A1`, with `tuser` `u0`, `u1`. Two conforming designs are shown: one with a single
registered output boundary (`L = K + 1 = 3`) and one with two (`L = K + 2 = 4`).

| cycle | `s_axis_tvalid[1]` | input beat offered | `s_axis_tready[1]` | `m_axis_tvalid` / `tdata` / `tlast`, `L=K+1` | `m_axis_tvalid` / `tdata` / `tlast`, `L=K+2` |
|---|---|---|---|---|---|
| 2 | 0 | — | any | 0 / — / — | 0 / — / — |
| 3 | 1 | `A0`, last=0 | 1 | 0 / — / — | 0 / — / — |
| 4 | 1 | `A1`, last=1 | 1 | 1 / `A0` / 0 | 0 / — / — |
| 5 | 0 | — | any | 1 / `A1` / 1 | 1 / `A0` / 0 |
| 6 | 0 | — | any | 0 / — / — | 1 / `A1` / 1 |
| 7 | 0 | — | any | 0 / — / — | 0 / — / — |

`O(f) = 3` in both columns: cycle 3 is the first cycle in which `s_axis_tvalid[1]`
is high for beat `0`. Beat `0` is accepted at the edge ending cycle 3, so by R-L2
it cannot be delivered before cycle 4. For the left column `D(f) = 5` and
`L = 5 - 3 + 1 = 3 = K + 1`; for the right column `D(f) = 6` and `L = 4 = K + 2`.
On every delivered beat `m_axis_tkeep = 1`, `m_axis_tid = 0`, `m_axis_tdest = 0`,
and `m_axis_tuser` is `u0` then `u1`.

If the sink had held `m_axis_tready` low in cycle 5 of the left column, R-D8 would
require cycle 6 to still show `m_axis_tvalid = 1` with `tdata = A1` and
`tlast = 1`, unchanged, until the cycle in which `m_axis_tready` is finally high.

## 9. What is not specified

Read these as freedoms, not as gaps to fill by guessing.

* Any parameter setting other than the default (`/app/spec/interface.md`).
* How much you buffer, per input or in total. Accepting a beat from an input that
  is not currently being delivered from is allowed and so is refusing to, and
  neither changes the order §6 requires; `s_axis_tready` is yours within §4–§7.
* The selection order when a frame waits for only part of R-A2's window, starting
  or ending inside it — R-A1 covers arrival from idle and R-A2 waiting across the
  whole window; in between either answer is accepted, and a lower input may cut in.
* Which input, if any, `s_axis_tready` is high for while the design is idle.
* The values of `m_axis_tdata`, `m_axis_tlast`, `m_axis_tuser`, `m_axis_tkeep`,
  `m_axis_tid` and `m_axis_tdest` in cycles in which `m_axis_tvalid` is 0. They
  must be defined (R-R5), not checked; R-D5 and R-D8 govern all other cycles.
* Anything about `s_axis_tkeep`, `s_axis_tid`, `s_axis_tdest` (R-I3), and any
  behaviour conditional on them.
* Any response to a source or sink that breaks §2. Those cases will not be
  presented and nothing is required of the design in them.
* Everything internal: how you arbitrate, how you register, how you encode the
  grant, how many pipeline stages you use, whether you share the datapath mux
  with the buffer. Only §§3–7 at the ports.

## 10. Checking your work

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

