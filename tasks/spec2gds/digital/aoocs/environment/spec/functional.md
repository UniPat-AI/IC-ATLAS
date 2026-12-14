# Functional specification — `ocs_audio`

`/app/spec/interface.md` freezes the module name and the ports. This file says
what the ports must do. Everything here is stated at the ports, on clock edges.
Nothing here constrains how you build the inside.

The block is the four-channel audio subsystem of a 1985 Amiga OCS chipset
re-implementation. It owns four independent sample channels. Each channel has a
small register file written over a Wishbone slave port, fetches its sample data
out of memory over a Wishbone master port, and presents an 8-bit sample and a
6-bit volume to an external sound driver. The published register set it
implements is the Amiga `AUD0`–`AUD3` group at chip addresses `0A0`–`0DB`.

---

## 1. Conventions

**Clock and sampling.** `CLK_I` is the only clock. "At edge *N*" means at the
*N*-th rising edge of `CLK_I` after reset is released. The value an input *has
at* an edge is the value it held immediately before that edge. A registered
output that *changes on* an edge holds its new value from immediately after
that edge until the next edge changes it. Unless a rule says "combinational",
every output is registered.

**Cycle *N*.** The interval that begins immediately after edge *N* and ends at
edge *N+1*.

**Notation.** `x[a:b]` is a bit range. `{a, b}` is concatenation, most
significant part first. `0xNNN` is hexadecimal. `:=` is an update that takes
effect on the edge being described. Register names in `SMALL CAPS`-style
monospace, like `AUD0LEN`, are the published Amiga names for the fields; they
are documentation, not ports.

**Channels.** `c` ranges over `0, 1, 2, 3`. `channel c` is the channel whose
outputs are `sample{c}` and `volume{c}` and whose interrupt is `audio_irq[c]`.

**The abstract model.** §4–§11 define an abstract state machine. Its only
purpose is to fix the sequences of values that appear on the output ports for a
given sequence of values on the input ports. **Any implementation whose ports
behave identically conforms.** You are not required to have these state
elements, this many of them, or this factoring; you are required to produce
these outputs. Where a rule names an internal element, it names it so that a
later rule can refer to it, not to require that it exist.

**Ordered rules.** The per-edge behaviour is given as four numbered rule groups,
G1 through G4, applied in that order to the state as it stood *before* the edge.
Every condition in every group reads pre-edge values. If two groups assign the
same state element on the same edge, **the later group's assignment wins for
exactly the bits it assigns**, and any bit the later group does not assign keeps
the earlier group's value. Overriding is bit-lane granular, not element granular.
This is load-bearing; §11.3 lists every case in which it decides an output.

**Op, for the throughput metric.** One *op* is one accepted slave write
transaction, defined in §13. Its latency `L` is defined there too. Both quantities are measured by the hidden evaluator.

---

## 2. What the two bus ports assume of their peers

These are preconditions on the environment, not behaviour required of you. The
graded stimulus honours every one of them, so you may rely on them; nothing is
required of the module when one is broken.

- **E1 — reset.** `reset_n` is held low across at least one full clock period
  before the first use of the module. Its falling and rising transitions may
  occur at any time relative to `CLK_I`; see §3.
- **E2 — `ACK_I` only against an outstanding fetch.** `ACK_I` is 1 at an edge
  only if `CYC_O` and `STB_O` are both 1 at that edge. A fetch peer never
  acknowledges a cycle the module did not issue.
- **E3 — `line_start` never lands inside a fetch.** `line_start` is not 1 at any
  edge at which `CYC_O` and `STB_O` are both 1. In the surrounding chip
  `line_start` fires once per video scanline, hundreds of clocks apart, and a
  memory fetch completes in a few clocks, so this holds by construction. §8.3
  explains what it buys.
- **E4 — a slave request is withdrawn on acknowledge.** If `CYC_I & STB_I` is 1
  at edge *N* and `ACK_O` is 1 at edge *N+1*, then `CYC_I & STB_I` is 0 at edge
  *N+2*. §5.3 explains what happens without this.
- **E5 — the two timing inputs are pulses.** `pulse_color` and `line_start` are
  each 1 for at most one clock period at a time. Each pulse means exactly one
  event.
- **E6 — no other clock domain.** `dma_con`, `adk_con`, `pulse_color` and
  `line_start` are already synchronous to `CLK_I`; the module does no
  synchronising and none is required.

`dma_con` and `adk_con` may change at any edge, including in the middle of
playback, and every rule below reads them as they stand at the edge.

---

## 3. Reset

`reset_n` is **asynchronous** and active low.

- **R1.** While `reset_n` is 0, every output listed in the table below holds its
  reset value, regardless of `CLK_I` and regardless of every other input. The
  outputs reach these values within a propagation delay of the falling edge of
  `reset_n`, not at the next clock edge.
- **R2.** All internal state named in §4 is 0 (with `state[c] = IDLE`, which is
  encoded 0) while `reset_n` is 0.
- **R3.** After `reset_n` rises, edge 1 is the first edge at which any rule of
  §5–§11 may change anything.

| Output | Value while `reset_n` is 0 |
|---|---|
| `CYC_O` | `1'b0` |
| `STB_O` | `1'b0` |
| `WE_O` | `1'b0` |
| `ADR_O` | `30'd0` |
| `SEL_O` | `4'b1111` |
| `ACK_O` | `1'b0` |
| `audio_irq` | `4'b0000` |
| `volume0` … `volume3` | `6'd0` |
| `sample0` … `sample3` | `8'd0` |

`WE_O` and `SEL_O` are not reset — they are constants, and they hold these same
values at every instant the module is powered, in reset or out of it (§8.2).
`ADR_O` is `30'd0` in reset because it is a combinational function of state that
is all zero (§8.3); `volume{c}` is `6'd0` for the same reason (§10).

**The first legal transaction after reset.** The module is ready at edge 1. A
slave write whose request is first sampled at edge 1 is accepted and
acknowledged exactly as §5 describes; there is no warm-up interval and no
ready-style output to wait on.

---

## 4. Per-channel state

Each channel `c` has the state below. Widths are normative wherever a rule
depends on wrapping or truncation.

| Element | Width | Role |
|---|---|---|
| `location[c]` | 32 | Start address of the sample block. Written by the register file. |
| `length[c]` | 16 | Block length **in 16-bit words**. Written by the register file. |
| `period[c]` | 16 | Sample period, in `pulse_color` ticks. Written by the register file, and by period modulation (§11). |
| `volume_reg[c]` | 7 | Raw volume field, 0..127 as written. Written by the register file, and by volume modulation (§11). |
| `data[c]` | 16 | The word currently being played out as two samples. |
| `data2[c]` | 16 | The one-deep prefetch behind `data[c]`. |
| `length_left[c]` | 17 | Samples (bytes) remaining in the block. **17 bits**, because it is loaded with `2 × length[c]`. |
| `period_left[c]` | 16 | Ticks remaining before the next sample. |
| `even_word[c]` | 1 | Which half of a modulator's word pair comes next. |
| `avail[c]` | 2 | Number of fetched words buffered and not yet played, 0..2. |
| `state[c]` | 2 | `IDLE` = 0, `DIRECT` = 1, `DMA` = 2. The value 3 is unreachable. |
| `dma_req[c]` | 1 | This channel wants a fetch. |
| `dma_address[c]` | 32 | Byte address of the next fetch. |
| `irq[c]` | 1 | Drives `audio_irq[c]` directly. |
| `sample_reg[c]` | 8 | Drives `sample{c}` directly. |
| `data_update[c]` | 2 | This channel's modulation event for channel `c+1`, this cycle. `2'b00` = none. |

Four shorthands used throughout, all evaluated on pre-edge values:

- `dma_ena[c]` = `dma_con[9] & dma_con[c]` — this channel's DMA is enabled.
- `is_mod[c]` = `adk_con[c] | adk_con[c+4]` — this channel is a *modulator*: it
  produces no audio and instead writes channel `c+1`'s registers (§11).
- `granted` = the lowest-numbered `c` with `dma_req[c]` = 1, or `3` if there is
  none (§8.3).
- `dma_done[c]` = (`granted` == `c`) `& ACK_I`.

---

## 5. Slave port: writing the registers

### 5.1 Address decode

Let `A` = `{ADR_I, 2'b00}`, a 9-bit byte address, and `base(c)` = `0x0A0 + 16·c`,
so `base(0..3)` = `0x0A0, 0x0B0, 0x0C0, 0x0D0`.

- **W1.** `ext_write[c]` is 1 at an edge iff `CYC_I`, `STB_I` and `WE_I` are all
  1 at that edge **and** `A` equals `base(c)`, `base(c)+4` or `base(c)+8`.
- **W2.** Twelve word addresses are decoded, and no others. In particular
  `base(c)+12` (`0x0AC`, `0x0BC`, `0x0CC`, `0x0DC`) is **not** decoded, and no
  address outside `0x0A0`–`0x0DB` is decoded. A write to an undecoded address
  changes nothing and is **not** acknowledged (§5.4).
- **W3.** `A` selects the *word offset* `w` within the channel: `w = 0` for
  `base(c)`, `w = 1` for `base(c)+4`, `w = 2` for `base(c)+8`.

Each decoded 32-bit word carries two of the published 16-bit Amiga registers:
the lower-addressed one in `slave_DAT_I[31:16]`, the higher-addressed one in
`slave_DAT_I[15:0]`. The byte lanes are big-endian: `SEL_I[3]` gates
`slave_DAT_I[31:24]`, `SEL_I[2]` gates `[23:16]`, `SEL_I[1]` gates `[15:8]`,
`SEL_I[0]` gates `[7:0]`.

| `A` | `w` | `slave_DAT_I[31:16]` | `slave_DAT_I[15:0]` |
|---|---|---|---|
| `base(c)+0` | 0 | `AUDxLCH` → `location[c][31:16]` | `AUDxLCL` → `location[c][15:0]` |
| `base(c)+4` | 1 | `AUDxLEN` → `length[c]` | `AUDxPER` → `period[c]` |
| `base(c)+8` | 2 | `AUDxVOL` → `volume_reg[c]`, low 7 bits only | `AUDxDAT` → `data[c]` |

### 5.2 The write itself

- **W4.** The byte-lane assignments below are the complete list. A lane whose
  `SEL_I` bit is 0 changes nothing.

| `w` | `SEL_I` bit | assignment |
|---|---|---|
| 0 | `[0]` | `location[c][7:0]  := slave_DAT_I[7:0]` |
| 0 | `[1]` | `location[c][15:8] := slave_DAT_I[15:8]` |
| 0 | `[2]` | `location[c][23:16] := slave_DAT_I[23:16]` |
| 0 | `[3]` | `location[c][31:24] := slave_DAT_I[31:24]` |
| 1 | `[0]` | `period[c][7:0]  := slave_DAT_I[7:0]` |
| 1 | `[1]` | `period[c][15:8] := slave_DAT_I[15:8]` |
| 1 | `[2]` | `length[c][7:0]  := slave_DAT_I[23:16]` |
| 1 | `[3]` | `length[c][15:8] := slave_DAT_I[31:24]` |
| 2 | `[0]` | `data[c][7:0]  := slave_DAT_I[7:0]` |
| 2 | `[1]` | `data[c][15:8] := slave_DAT_I[15:8]` |
| 2 | `[2]` | `volume_reg[c] := slave_DAT_I[22:16]` |
| 2 | `[3]` | *nothing* |

- **W5.** `slave_DAT_I[23]` is discarded even when `SEL_I[2]` is 1: only seven
  bits of the `AUDxVOL` byte reach `volume_reg[c]`. `SEL_I[3]` on `w = 2`
  writes nothing at all, because the upper byte of `AUDxVOL` is unused in the
  published register. These two are the only lanes in the table that drop data.
- **W6.** `length[c]` is written from `slave_DAT_I[31:16]` but is byte-enabled by
  `SEL_I[3:2]`, and `period[c]` from `slave_DAT_I[15:0]` byte-enabled by
  `SEL_I[1:0]`. The lane-to-field crossing in the `w = 1` row of the table is
  intentional and is what makes the mapping consistently big-endian.

### 5.3 Acknowledge

- **W7.** `ACK_O` changes on every edge according to exactly this rule, applied
  before anything in §6–§11:
  - if `ACK_O` = 1 → `ACK_O := 0`;
  - else if any `ext_write[c]` = 1, **or** `CYC_I & STB_I & ~WE_I` = 1 →
    `ACK_O := 1`;
  - else `ACK_O` is unchanged.
- **W8.** So an accepted request first sampled at edge *N* is acknowledged by
  `ACK_O` = 1 throughout cycle *N*, which the requesting master samples at edge
  *N+1*, and `ACK_O` returns to 0 immediately after edge *N+1*. `ACK_O` is 1 for
  exactly one clock period per accepted request. There is no wait-state
  mechanism and `ACK_O` never stays high for two consecutive cycles.
- **W9.** The register write of §5.2 happens at **every** edge at which
  `ext_write[c]` is 1 — it is not gated by `ACK_O`. A request held asserted for
  *k* consecutive edges performs the write *k* times and makes `ACK_O` alternate
  `1, 0, 1, 0, …` starting in the first cycle. Precondition E4 exists so that
  this never happens in a conforming system; the behaviour is specified because
  it is observable, not because it is useful.

### 5.4 Reads, and undecoded addresses

- **W10.** A read request — `CYC_I & STB_I & ~WE_I` = 1 — is acknowledged by
  `ACK_O` exactly as W7/W8 describe, **at any `ADR_I` value whatsoever**,
  decoded or not. The registers are write-only and there is no `DAT_O` port
  (`/app/spec/interface.md`), so a read returns no data and changes no state.
  Acknowledging it keeps the surrounding bus from hanging.
- **W11.** A *write* to an address W1 does not decode is **not** acknowledged and
  changes nothing. `ACK_O` stays 0. Note the asymmetry with W10: address decode
  gates writes and does not gate reads.

---

## 6. Channel modes

`state[c]` is `IDLE`, `DIRECT` (a one-shot triggered by a register write) or
`DMA` (a block streamed from memory).

**Rule group G2**, per channel, evaluated on pre-edge values. **At most one
clause fires**: the first one whose condition holds.

- **G2a — enter `DIRECT`.** If `state[c]` = `IDLE` **and** `dma_ena[c]` = 0
  **and** the channel is being written this edge with `w = 2` and
  `SEL_I[1:0] ≠ 2'b00` (i.e. at least one byte of `AUDxDAT`), then:
  `state[c] := DIRECT`, `length_left[c] := 17'd2`,
  `period_left[c] := period[c]`, `even_word[c] := 0`, `avail[c] := 0`.
  A write that touches only `AUDxVOL` (`SEL_I[1:0]` = 0) does **not** start a
  one-shot. §11.2 says which modulation writes can trigger G2a.
- **G2b — leave the current mode.** Else if (`state[c]` = `DIRECT` and
  `dma_ena[c]` = 1) or (`state[c]` = `DMA` and `dma_ena[c]` = 0), then
  `state[c] := IDLE`. **Nothing else is touched — in particular `dma_req[c]` is
  not cleared.** See §8.5.
- **G2c — start a DMA block.** Else if `state[c]` = `IDLE` **and**
  `dma_ena[c]` = 1 **and** `line_start` = 1 **and** `length[c] ≠ 0`, then:
  `state[c] := DMA`, `dma_address[c] := location[c]`,
  `length_left[c] := {length[c], 1'b0}`, `period_left[c] := period[c]`,
  `irq[c] := 1`, `even_word[c] := 0`, `avail[c] := 0`, `dma_req[c] := 1`.
- **G2d — refill.** Else if `state[c]` = `DMA` **and** `line_start` = 1 **and**
  `avail[c] < 2`, then `dma_req[c] := 1`.
- **G2e — fetch completed.** Else if `state[c]` = `DMA` **and** `dma_done[c]` = 1,
  then `dma_req[c] := 0`, `avail[c] := avail[c] + 1`,
  `dma_address[c] := dma_address[c] + 32'd2`.

Consequences worth stating outright:

- **M1.** `DIRECT` requires DMA to be *disabled* for that channel, and a channel
  in `DIRECT` is thrown back to `IDLE` the moment `dma_ena[c]` rises. A channel
  in `DMA` is thrown back to `IDLE` the moment `dma_ena[c]` falls.
- **M2.** A DMA block starts only on a `line_start` edge, never on a register
  write, and never if `length[c]` is 0. `length[c]` = 0 makes the channel
  permanently silent in DMA mode; it is not treated as 65536.
- **M3.** At most one fetch per channel is outstanding, and `dma_req[c]` rises
  only on a `line_start` edge (G2c or G2d). Whether a channel is limited to one
  word per scanline is settled by §8.5 B13 — normative, and it says it is not.
- **M4.** G2 is a first-match chain, so a `line_start` that coincides with
  `dma_done` runs G2d (request again) and **not** G2e: `avail[c]` is not
  incremented and `dma_address[c]` does not advance, so the completed fetch's
  data is captured by G4 (§8.4) into the same slot it would have gone to
  anyway, and the next fetch reissues the *same* address. Precondition E3 makes
  this state unreachable in a conforming system.

---

## 7. Audio time: `pulse_color`, the period counter, and `sample{c}`

**Rule group G3**, per channel. It fires only if `state[c]` is `DIRECT` or `DMA`
**and** `pulse_color` = 1 at the edge. `pulse_color` is the only thing that
advances audio time; the clock alone does not.

### 7.1 Counting down

- **T1.** If `period_left[c] > 1` then `period_left[c] := period_left[c] - 1`
  and **nothing else in G3 happens**.
- **T2.** Otherwise — `period_left[c]` is 0 or 1 — the period *expires* and
  every rule in §7.2–§7.4 applies on this edge, starting with
  `period_left[c] := period[c]`.
- **T3.** `period[c]` = 0 therefore expires on every `pulse_color`: `period_left`
  is reloaded with 0, which is not `> 1`, so the next tick expires again. A
  period of 0 and a period of 1 both give one sample per `pulse_color`. This is
  not an error condition.

### 7.2 The sample

- **T4.** On expiry, `sample_reg[c] := data[c][15:8]` if `length_left[c][0]` = 0,
  and `sample_reg[c] := data[c][7:0]` if `length_left[c][0]` = 1. `sample{c}`
  shows this from immediately after the edge until the next expiry.
  A 16-bit word is therefore played high byte first, then low byte.
- **T5.** The samples are the bytes of `data[c]` as it stood *before* the edge.
  A word arriving into `data[c]` on the same edge (§8.4) is played from the
  *next* expiry onward.

### 7.3 Consuming the prefetch

- **T6.** On expiry, if `avail[c] > 0` **and** (`is_mod[c]` = 1 **or**
  `length_left[c][0]` = 1), then `avail[c] := avail[c] - 1`, and additionally
  `data[c] := data2[c]` **if and only if** `avail[c]` = 2.
- **T7.** So a normal (non-modulator) channel consumes one buffered word every
  *second* sample — after the low byte, which is when `length_left` is odd — and
  a modulator channel consumes one every sample (§11.1: a modulator plays one
  word per period, not two bytes).
- **T8.** When `avail[c]` = 1, `data[c]` is **not** reloaded, because the word
  that made `avail` 1 was written straight into `data[c]` when it arrived
  (§8.4). `data2[c]` is only ever moved into `data[c]` from `avail` = 2.

### 7.4 Running out

- **T9.** On expiry, if (`is_mod[c]` = 1 and `length_left[c] ≤ 2`) **or**
  `length_left[c] ≤ 1`, then `length_left[c] := 0` and `state[c] := IDLE`, and
  if the channel was in `DIRECT` *before this edge* then also `irq[c] := 1`.
  A channel ending a `DMA` block gets **no** interrupt here (§9).
- **T10.** Otherwise `length_left[c] := length_left[c] - 2` if `is_mod[c]` = 1,
  and `length_left[c] := length_left[c] - 1` if not.
- **T11.** A `DIRECT` one-shot with `is_mod[c]` = 0 therefore emits exactly two
  samples: the high byte of `data[c]` at the first expiry (`length_left` = 2),
  the low byte at the second, which also returns to `IDLE` and pulses
  `audio_irq[c]`. With `is_mod[c]` = 1, T9 instead fires at the **first** expiry:
  one sample only (the high byte), `IDLE` and `audio_irq[c]` on that same edge.
- **T12.** `state[c] := IDLE` from T9 overrides whatever G2 assigned to
  `state[c]` on the same edge, because G3 is later (§1). §11.3 lists every such
  case.

---

## 8. Master port: fetching sample data

### 8.1 What triggers a fetch

Only G2c and G2d, both of which require `line_start` = 1. See M3.

### 8.2 The two constants

- **B1.** `WE_O` = `1'b0` always. The module never writes memory.
- **B2.** `SEL_O` = `4'b1111` always. Every fetch is a full 32-bit read, even
  though only 16 bits of it are used (§8.4).

Both hold in reset and out of it, and no input changes either.

### 8.3 Arbitration and the cycle

- **B3.** `granted` is combinational: the lowest-numbered channel with
  `dma_req` = 1, or 3 if no channel is requesting. Channel 0 has the highest
  priority and channel 3 the lowest. There is no round-robin and no ageing.
- **B4.** `ADR_O` is combinational: `ADR_O = dma_address[granted][31:2]`.
  Note that it is defined at every instant, including when nothing is
  requesting, where it reads out `dma_address[3][31:2]`. **`ADR_O` is only
  constrained while `CYC_O` and `STB_O` are both 1**; at any other time its
  value is whatever B4 computes and no consumer may rely on it.
- **B5.** `CYC_O` and `STB_O` change together, on every edge, by exactly this
  rule:
  - if `CYC_O` = 0 and `STB_O` = 0 and any `dma_req[c]` = 1 → both `:= 1`;
  - else if `CYC_O` = 1 and `STB_O` = 1 and `ACK_I` = 1 → both `:= 0`;
  - else both unchanged.
- **B6.** So a request pending at edge *N* raises `CYC_O` and `STB_O` for cycle
  *N*; the peer's `ACK_I`, sampled at some edge *M ≥ N+1*, drops them
  immediately after edge *M*. The minimum fetch cycle is one clock period long.
  The module never holds `STB_O` low while `CYC_O` is high, and never pipelines:
  there is exactly one outstanding transfer.
- **B7.** Because `granted` is combinational over `dma_req`, `ADR_O` would move
  mid-cycle if the set of requesters changed while a fetch were outstanding.
  Under precondition E3 that cannot happen: `dma_req` only *rises* on a
  `line_start` edge, which E3 excludes from every outstanding fetch, and it only
  *falls* on the same edge that drops `CYC_O`/`STB_O` (G2e and B5 both fire on
  the `ACK_I` edge). `ADR_O` is therefore stable from the edge that raises
  `CYC_O` to the edge that drops it, for every fetch.

### 8.4 Capturing the data

Half of **rule group G4**, per channel: it applies when the channel is *not*
being written this edge (§5.2 and §11 take priority — see G4 in §11.3).

- **B8.** If `dma_done[c]` = 1 and channel `c` is not being written this edge,
  then let `h` = `master_DAT_I[31:16]` if `dma_address[c][1]` = 0, else
  `master_DAT_I[15:0]`. If `avail[c]` = 0 then `data[c] := h`, otherwise
  `data2[c] := h`.
- **B9.** The 32-bit word is read whole and one half of it is kept. Which half,
  and when `ADR_O` advances, follows from B4 and B8 over `dma_address[c]` and
  from nothing else — for a block with `location[c][1]` = 0 that is the **same**
  `ADR_O` twice, high half then low; an odd word start, and §8.5, give other
  traces from those same two rules. Do not collapse the repeated address.
- **B10.** `location[c][0]` never reaches the bus and never selects a half: only
  `dma_address[c][31:1]` is used, by B4 and B8. An odd `location` behaves as the
  even address below it.
- **B11.** B8 is not conditioned on `state[c]`. A fetch that completes while the
  channel is no longer in `DMA` still overwrites `data[c]` or `data2[c]`.
  §8.5 is the reachable case.
- **B12.** A register write to channel `c` on the same edge as `dma_done[c]`
  **discards the fetched halfword entirely** — G4 does one or the other, never
  both, and the write wins. `avail[c]` still advances by G2e, so the buffer
  counts a word it never received; `data[c]` and `data2[c]` end up holding
  whatever W4 put there, which for a write to `w = 0` or `w = 1` is their
  previous contents. This is observable at `sample{c}` a few expiries later and
  is specified behaviour.

### 8.5 A dropped DMA enable latches `dma_req`

- **B13.** G2b returns the channel to `IDLE` without clearing `dma_req[c]`, and
  G2e — the only rule that clears it — requires `state[c]` = `DMA`. So if
  `dma_ena[c]` falls while `dma_req[c]` is 1, `dma_req[c]` **stays 1
  indefinitely**: the module keeps issuing back-to-back fetch cycles at the
  unchanging `dma_address[c]`, and every completion lands per B8's `avail[c]`
  test: `data[c]` if `avail[c]` = 0, else `data2[c]` (B11).
- **B13a.** `dma_req[c]` is the **only** element this condition latches;
  `avail[c]` is **not** frozen. `avail[c]` keeps its ordinary rules (§11.3):
  its one increment (G2e) needs `state[c]` = `DMA`, so it cannot rise, and for
  as long as the channel stays in `IDLE` it does not change at all and the
  fetches keep hitting the same halfword. But `dma_ena[c]` = 0 is also G2a's
  precondition, so a `w = 2` write with `SEL_I[1:0] ≠ 2'b00` starts a `DIRECT`
  one-shot from inside this very condition: G2a sets `avail[c] := 0` while
  `dma_req[c]` survives (B14), so later completions land in `data[c]` again
  (B8), and `avail[c]`, still 0, gives T6 nothing to consume.
- **B14.** The latch clears when the channel next enters `DMA` (G2c reloads
  `dma_address[c]` from `location[c]`, normal service resumes) or on `reset_n`.
- **B15.** While a channel is in this condition it wins arbitration over every
  lower-priority channel (B3), so channel 0 stuck this way starves channels 1–3.

Clearing `DMAEN` or a channel enable in `dma_con` in the middle of a block is an
ordinary driver action, so this is specified because it is observable.

---

## 9. Interrupts

- **I1.** `audio_irq[c]` is `irq[c]` presented directly at the port. **Rule
  group G1**, per channel, runs *before* G2 and G3: if `irq[c]` = 1 then
  `irq[c] := 0`. An assertion of `audio_irq[c]` lasts one clock period unless
  a later group sets it again on the clearing edge, as specified by I4.
  There is nothing to acknowledge.
- **I2.** `irq[c] := 1` from exactly two places: **G2c**, when the channel
  *starts* a DMA block (the pulse marks the start, not the end), and **T9**,
  when a `DIRECT` one-shot *finishes*.
- **I3.** A DMA block finishing produces no interrupt. A DMA block looping —
  `length_left` running out under T9, then G2c firing on a later `line_start`
  because `dma_ena[c]` is still 1 — produces one pulse per restart, i.e. one
  per loop iteration.
- **I4.** If G1 clears `irq[c]` and G2c or T9 sets it on the same edge, the later
  group wins and `audio_irq[c]` stays 1 for another cycle (§11.3).

---

## 10. `volume{c}`

- **V1.** `volume{c}` is **combinational**, not registered: if `is_mod[c]` = 1 →
  `volume{c}` = `6'd0`; else if `volume_reg[c][6]` = 1 → `6'b111111`; else
  `volume_reg[c][5:0]`.
- **V2.** So the published range 0..64 is clamped into the 6-bit port: the clamp
  reads bit 6 only, so any `volume_reg` of 64..127 appears as 63 at the port.
- **V3.** A modulator channel presents volume 0 the instant its `adk_con` bit is
  set, with no clock edge in between, and returns to showing `volume_reg` the
  instant the bit clears. `volume_reg[c]` itself is untouched by this.
- **V4.** `volume{c}` reacts to `adk_con` combinationally while `sample{c}` does
  not react at all; the ports are not aligned in time and not required to be.

---

## 11. Modulation

`adk_con[c]` requests **volume** modulation and `adk_con[c+4]` requests
**period** modulation. Either one makes channel `c` a *modulator*
(`is_mod[c]` = 1), which means channel `c` stops producing audio and instead
writes registers of **channel `c+1`**. Channel 3 has no successor: `adk_con[3]`
and `adk_con[7]` still make channel 3 a modulator — silencing it under V1 and
changing its sample cadence under T7 and T10 — but its updates go nowhere.

### 11.1 What a modulator emits

- **X1.** Every channel's expiry (T2) sets `data_update[c]` in addition to the
  ordinary sample step of T4/T6 (X3), not instead of it: `is_mod[c]` = 0 →
  `data_update[c] := 2'b01`; `is_mod[c]` = 1 and `even_word[c]` = 0 → `2'b10`;
  `is_mod[c]` = 1 and `even_word[c]` = 1 → `2'b11`. When `is_mod[c]` = 1 it
  also assigns `even_word[c] := ~even_word[c]`.
- **X2.** G1 clears `data_update[c]` to `2'b00` on the following edge, so it is
  one clock period wide, exactly like `irq[c]`.
- **X3.** `sample_reg[c]` and `avail[c]` are updated by T4 and T6 for a modulator
  too — a modulator's `sample{c}` output keeps moving. It is `volume{c}` = 0
  (V1) that silences it, not the sample port.
- **X4.** `2'b01` (a non-modulator's update) never causes a write to the next
  channel: X5 only reacts to `2'b10` and `2'b11`.

### 11.2 What the next channel does with it

- **X5.** For `c ≥ 1`, channel `c` is written at an edge if `ext_write[c]` = 1
  (§5) **or** if `is_mod[c-1]` = 1 and `data_update[c-1]` ∈ {`2'b10`, `2'b11`}.
  Channel 0 is written only by `ext_write[0]`.
- **X6.** When both apply at the same edge, `ext_write[c]` wins completely: the
  word offset, the byte lanes and the data are all the slave port's.
- **X7.** When only the modulation write applies, let `m = c-1`. The word offset
  and byte lanes are:

  | `adk_con[m]` | `adk_con[m+4]` | condition | `w` | lanes |
  |---|---|---|---|---|
  | 1 | 0 | volume modulation only | 2 | `4'b1100` |
  | 0 | 1 | period modulation only | 1 | `4'b0011` |
  | 1 | 1 | `data_update[m]` = `2'b10` | 2 | `4'b1100` |
  | 1 | 1 | `data_update[m]` = `2'b11` | 1 | `4'b0011` |

  and the 32-bit write data is `{16'd0, data[m]}` — the modulator's current
  16-bit word in the **low** halfword, zero in the high halfword.
- **X8.** With both bits set, the modulator alternates: `even_word` = 0 produces
  `2'b10`, which lands on the volume word, and `even_word` = 1 produces `2'b11`,
  which lands on the period word. Two consecutive modulator periods therefore
  deliver one volume update and one period update, in that order after every
  reset or block start (`even_word` is cleared by G2a and G2c).
- **X9.** Applying W4 to X7 gives the two normative outcomes:
  - **Period modulation** (`w = 1`, lanes `4'b0011`) writes
    `period[c] := data[m]`, the modulator's full 16-bit word. This is what the
    published register description asks for.
  - **Volume modulation** (`w = 2`, lanes `4'b1100`) writes
    `volume_reg[c] := slave_DAT_I[22:16]` — and the modulation write data has
    zero in `[31:16]`, so **`volume_reg[c] := 7'd0`**. Lane `SEL_I[3]` writes
    nothing (W5), so the whole update is a clear.
- **X10.** Volume modulation is therefore, at the ports, a *mute* of the
  modulated channel: `volume_reg[c]` is cleared and does **not** carry the
  modulator's data word. *Which* expiries do this is X7/X8's lane table —
  period-only modulation never writes the volume word — and *when* is X5 over
  X1/X2 read pre-edge (§1): the clear lands on the edge after the expiry edge.
  Both of those rules are required of your implementation. The published Amiga
  description says the low seven bits become the volume; §12 A3 records it.
- **X11.** A modulation write with `w = 2` sets `SEL_I[1:0]` = `2'b00`, so it can
  never satisfy G2a and never starts a `DIRECT` one-shot on the modulated
  channel. A modulation write with `w = 1` has `w ≠ 2`, so it cannot either.
  Modulation never starts playback.
- **X12.** Because W4 is the only write path, a modulation write to channel `c`
  also blocks that channel's DMA capture on the same edge, exactly as B12
  describes.

### 11.3 Where rule order decides an output

The following are the cases in which "the later group wins" (§1) changes an
output. They are normative.

| Element | Earlier | Later, and it wins |
|---|---|---|
| `irq[c]` | G1 clears it | G2c or T9 sets it → the pulse extends by one cycle |
| `data_update[c]` | G1 clears it | X1 sets it → the pulse extends by one cycle |
| `state[c]` | G2a/G2b/G2c assign | T9 assigns `IDLE` |
| `period_left[c]` | G2a/G2c load `period[c]` | T1 or T2 assign |
| `avail[c]` | G2a/G2c load 0; G2e increments | T6 decrements |
| `length_left[c]` | G2a loads 2, G2c loads `2·length` | T9/T10 assign |
| `even_word[c]` | G2a/G2c clear | X1 toggles |
| `data[c][7:0]` / `data[c][15:8]` | T6 moves both lanes of `data2[c]` in | G4 assigns, per lane: W4 only the lanes `SEL_I[1:0]` selects (§5.2), B8 both. A lane G4 leaves alone keeps `data2[c]`'s. |

Everything else is assigned by at most one group per edge.

---

## 12. Assumptions, gaps and known divergences

- **A1 — unreachable encoding.** `state[c]` = 3 is unreachable from reset by any
  input sequence. No behaviour is required of it.
- **A2 — no X-propagation contract.** Nothing here says what any output does
  when an input is `x` or `z`. Every rule is stated over 0/1 inputs and the
  graded stimulus drives only 0/1.
- **A3 — divergence from the published register description.** X9/X10: volume
  modulation clears the modulated channel's volume rather than setting it from
  the modulator's data word. The observable contract in this file is normative
  and the published description is not; where they disagree, this file wins.
  This is the only place they disagree.
- **A4 — `dma_con` and `adk_con` bits that are not read.** `dma_con[10]` and
  `dma_con[8:4]` and `adk_con[14:8]` reach the module and are never used. No
  output may depend on them.
- **A5 — `location` bit 0.** B10: never used. No output may depend on it.
- **A6 — the fourth word of each channel.** W2: `base(c)+12` is undecoded.
  Whatever the surrounding chip does with `0x0AC` is not this module's concern.
- **A7 — no interrupt for a DMA block ending.** I3. If you expected a
  completion interrupt, there is none; the pulse marks the start.
- **A8 — 17-bit `length_left`.** `length[c]` = `0xFFFF` loads `length_left` with
  `0x1FFFE`, which does not fit in 16 bits. The width in §4 is normative.
- **A9 — what "colour clock" means numerically.** Nothing. `pulse_color` is an
  input and its rate is the surrounding chip's business. No rule here depends on
  the ratio between `pulse_color` and `CLK_I`, and the graded stimulus varies
  it.
- **A10 — `sample{c}` before the first expiry.** It holds `8'd0` from reset until
  the first period expiry on that channel (T4 is the only writer). A channel
  that never plays never leaves 0.

---

## 13. What is measured

- **P1 — an *op*** is one **accepted slave write transaction**: a request that
  W1 decodes, for which `ACK_O` is observed high. Reads (W10) and undecoded
  writes (W11) are not ops.
- **P2 — its latency `L`** is the number of rising `CLK_I` edges from the first
  edge at which the module samples the asserted request, through the edge at
  which the requester samples `ACK_O` = 1, **counting both**. From W8, a
  conforming implementation gives `L = 2` for every op, with no exceptions and
  no dependence on which register, which channel, or what else is going on.
- **P3.** `L = 2` is a requirement, not a measurement of the reference. An
  implementation that acknowledges faster violates W8 just as much as one that
  acknowledges slower.
- **P4.** The hidden evaluator reports four counters with these definitions:
  - `pass_count` — output observations that matched.
  - `total_count` — output observations attempted.
  - `total_op_cycles` — the sum of `L` over all ops.
  - `op_count` — the number of ops.
- **P5.** Apply the edge-counting rule in P2. `total_op_cycles / op_count` is 2
  for a conforming implementation, and the ratio is not something an
  implementation can improve.

Since `L` is fixed by this specification, the only speed an implementation
controls is the clock period the placed and routed design closes at, and the
only size it controls is the area that design occupies.

---

## 14. Checklist

An implementation is complete when all of the following are true.

1. The module is named `ocs_audio` and its ports match
   `/app/spec/interface.md` exactly, including `ADR_O`'s `[31:2]` and `ADR_I`'s
   `[8:2]` ranges.
2. `reset_n` is asynchronous and produces the §3 table without a clock edge.
3. `WE_O` = 0 and `SEL_O` = `4'b1111` at all times.
4. The twelve decoded word addresses of W1/W2, and no others, accept writes; the
   byte-lane table W4 is implemented exactly, including the two lanes that drop
   data (W5).
5. `ACK_O` follows W7 — one cycle wide, one clock after the request, for
   decoded writes and for reads at any address, and never for an undecoded
   write.
6. Each channel implements G2, G3 and G4 with the group ordering of §1 and the
   overrides of §11.3.
7. Fixed priority 0 > 1 > 2 > 3, one outstanding fetch, `ADR_O` from
   `dma_address[granted][31:2]`, halfword selected by `dma_address[granted][1]`,
   `dma_address` advancing by 2.
8. `audio_irq[c]` pulses one cycle at DMA block start and at `DIRECT`
   completion, and at no other time.
9. `volume{c}` is combinational with the modulator-zero and bit-6 clamp of V1.
10. Modulation follows §11 — including X9/X10, where volume modulation clears
    the modulated channel's volume.
11. The dropped-enable behaviour of §8.5 is reproduced.
