# `sine_dds` — Functional Specification

Companion to `/app/spec/interface.md`, which fixes the module name, the
port list, the widths and the directions. This file fixes the
**behaviour** at that boundary.

---

## 1. Scope

This specification describes **observable behaviour at the module
boundary**: what appears on the output ports, in which clock cycle, as a
function of what was applied to the input ports.

It deliberately does **not** prescribe internal structure. Where a
quantity is named below — the *phase*, the *phase increment*, the *phase
index* — the name refers to a mathematical value in a recurrence, not to
a register you are required to instantiate. Any implementation whose
port behaviour matches sect. 5 through sect. 7 at every clock edge
conforms, regardless of how it is organised inside: how many pipeline
stages it uses and where they sit, whether the trigonometry comes from a
table, from an iterative rotation, from arithmetic identities, or from
some mixture, and how wide its internal datapath is, are all free
choices.

Two things constrain those free choices, and both are stated as
observable properties rather than as structure:

* the numeric accuracy contract (sect. 5.3), and
* the **exact** input-to-output latency, counted in output beats
  (sect. 5.4).

Requirement IDs (`Rnnn`) appear in brackets throughout and are collected
in sect. 11.

## 2. Functional overview and arithmetic

`sine_dds` is a **direct digital synthesiser**. It maintains a phase
value, advances that phase by a programmable increment once per output
sample, and emits the cosine and sine of that phase as a pair of 16-bit
signed samples.

Three quantities matter:

| Quantity | Symbol | Width | Meaning |
|---|---|---|---|
| phase | `PHI` | 32 bits, unsigned | position on the unit circle; the full 32-bit range spans exactly one turn |
| phase increment | `STEP` | 32 bits, unsigned | how far `PHI` advances per output sample |
| phase index | `X` | 18 bits, unsigned | the **top 18 bits** of `PHI`; this is the resolution at which the output is actually evaluated (R026) |

Phase is a **modulo** quantity: all phase arithmetic is performed modulo
`2**32` and wraps silently from `32'hFFFFFFFF` to `32'h00000000`
(R016). Phase never sticks or clamps at either extreme, and no port
reports an out-of-range or error condition (R010).

The output amplitude scale is `2**15 - 1 = 32767` (R009), **not**
`2**15`. Consequently the reachable output range is
`-32767 .. +32767` for the ideal reference function; `-32768` is never
a required ideal output value. An implementation's 16-bit signed output
is governed by R029's componentwise tolerance, not an additional clamp:
for example, `-32768` is permitted when it is within 2 of the ideal value.

`output_sample_i_tdata` carries the **cosine** and
`output_sample_q_tdata` carries the **sine** of the same phase
(R007, R008).

## 3. Configuration semantics

The graded configuration is fixed (R004):

| Name | Value |
|---|---|
| `PHASE_WIDTH` | `32` |
| `OUTPUT_WIDTH` | `16` |
| `INITIAL_PHASE` | `0` |
| `INITIAL_PHASE_STEP` | `0` |

`INITIAL_PHASE` is the value `PHI` takes after reset (R017), and
`INITIAL_PHASE_STEP` is the value `STEP` takes after reset (R018). Both
are zero at the graded configuration, so **after reset the design is
parked**: the phase does not advance until a non-zero phase increment is
written.

The relationship between the widths is not arbitrary, and it is what
makes `X` 18 bits wide: the phase index is `OUTPUT_WIDTH + 2` bits, taken
from the most significant end of the `PHASE_WIDTH`-bit phase. At the
graded configuration that is `16 + 2 = 18` bits out of 32, so

```
X = PHI[31:14]          i.e.   X = PHI / 2**14, truncated       (R026)
```

The low 14 bits of `PHI` are accumulated but never observable in the
output; they carry sub-index phase that only shows up once accumulation
carries into bit 14.

## 4. Reset

`rst` is **active high** and **synchronous** (R003).

* Reset takes effect on a rising `clk` edge at which `rst` is high, and
  therefore requires at least one such edge to be observed. Holding
  `rst` high with no clock has no effect (R020). A single rising edge
  with `rst` high is sufficient.
* The contrapositive is normative too: an interval in which `rst` is
  high but which contains **no** rising `clk` edge leaves `PHI`,
  `STEP` and the sample data completely unchanged (R020). A `rst` pulse
  that begins after one rising edge and ends before the next one is not
  a reset and must be ignored.
* At every rising edge with `rst` high: `PHI` is set to `0` (R017) and
  `STEP` is set to `0` (R018). This holds whatever the input ports are
  doing — a phase or phase-increment write presented while `rst` is high
  is discarded, not queued.
* Reset applied mid-stream has exactly the same effect as reset applied
  at time zero: `PHI` and `STEP` return to `0`, and sect. 5.4 beat
  numbering restarts from `1` at the first **beat** (`rst` low *and*
  `output_sample_tready` high, R014) after `rst` returns low (R021).

Status of the handshake outputs during reset:

* `output_sample_tvalid` is **high while `rst` is high** (R011). It is a
  constant, not a data-valid: see sect. 7.
* `input_phase_step_tready` is high while `rst` is high (R013).
* `input_phase_tready` continues to follow `output_sample_tready`
  while `rst` is high (R012).

Status of the sample data during and just after reset:

* While `rst` is high, the **value** on `output_sample_i_tdata` and
  `output_sample_q_tdata` is **unspecified** (R019). Reset is not
  required to force either port to any particular value. Their *timing*
  is not free: they still change only at a rising `clk` edge (sect. 5.5).
* After `rst` returns low, the first **five** beats (beats 1 through 5 in
  the numbering of sect. 5.4) also carry **unspecified** sample data
  (R031). Sample data is specified from beat 6 onwards.

R019 and R031 are permissive about value, not about timing: zeros loaded
at a rising edge, the value for phase `0`, or whatever was left over from
before, are all acceptable in those cycles and beats. Moving the pair
*between* two rising `clk` edges is not acceptable (R015).

## 5. Normative output sequence

### 5.1 Beats

Almost everything in this design is indexed by **beats**, not by clock
cycles.

> A **beat** is a rising `clk` edge at which `rst` is low and
> `output_sample_tready` is high (R014).

Beats are numbered `n = 1, 2, 3, ...`, counting from the first such edge
after `rst` returns low (R021).

A rising edge at which `rst` is low but `output_sample_tready` is low is
**not** a beat. At such an edge:

* `PHI` does not change (R025),
* the sample data ports do not change (R015),
* a phase offered on `input_phase_tdata` / `input_phase_tvalid` is
  **not** accepted and must not be captured (R025),
* but `STEP` *can* change — see sect. 6.2 (R022).

### 5.2 Phase sequence

Let `PHI[0]` be the phase after reset, i.e. `PHI[0] = 0` (R017), and let
`PHI[n]` be the phase **after** beat `n`. Let `STEP_pre(n)` be the phase
increment in effect during the cycle whose rising edge is beat `n`, that
is, its value before that edge is applied (sect. 6.2, R023).

For each beat `n >= 1` (R024, R016):

```
if (input_phase_tvalid is high at beat n)
      PHI[n] = input_phase_tdata sampled at beat n
else
      PHI[n] = (PHI[n-1] + STEP_pre(n))  mod 2**32
```

A phase load **replaces** the phase. The increment is not also applied
at a beat where a load is accepted (R024).

The phase index sequence is then

```
X[m] = PHI[m][31:14]        for m = 0, 1, 2, ...        (R026)
```

with `X[0] = 0`.

### 5.3 Sample function and accuracy

For an 18-bit phase index `x` in `0 .. 262143`, define the angle

```
theta(x) = 2*pi * (x - 128) / 2**18                              (R027)
```

and the reference sample pair

```
Iref(x) = trunc_toward_zero( cos(theta(x)) * 32767.0 )
Qref(x) = trunc_toward_zero( sin(theta(x)) * 32767.0 )           (R028)
```

`trunc_toward_zero` is truncation of a real number toward zero: Verilog
`$rtoi`, C `(int)`, Python `int()`. `2*pi` is the mathematical constant,
evaluated in double precision.

The **`- 128` offset is normative** (R027). It is a constant offset of
`128` phase-index steps — that is, `2**7` out of the `2**18` index range,
or `-2*pi*128/2**18` radians — applied to every sample, and it is part
of the contract. It is not a rounding artefact and it may not be dropped:
at `x = 0` the required output is close to `(32766, -100)`, not to
`(32767, 0)`. The phase index at which the output is exactly
`(32767, 0)` is `x = 128`.

Accuracy contract, per sample and per component (R029):

```
| i - Iref(x) | <= 2        and        | q - Qref(x) | <= 2
```

where `i` and `q` are the observed 16-bit values interpreted as
two's-complement signed integers. Two least-significant bits of slack on each
component is the whole of the accuracy contract: no separate spectral,
harmonic-distortion or monotonicity requirement, no requirement that the error
have any particular sign or shape, and no constraint on internal rounding (R010).

### 5.4 Latency

The latency from phase to sample is **exactly six beats** (R030):

> For every beat `n >= 6`, at any time after beat `n` and before beat
> `n + 1`, the sample data ports satisfy
>
> ```
> | output_sample_i_tdata - Iref( X[n-6] ) | <= 2
> | output_sample_q_tdata - Qref( X[n-6] ) | <= 2
> ```

Read that carefully:

* Six **beats**, not six clock cycles. Cycles in which
  `output_sample_tready` is low do not advance this pipeline and do not
  count (R015, R025).
* `PHI[n-6]` is the phase *after* beat `n - 6`. Equivalently: a phase
  value that becomes `PHI` at the end of some beat `m` first appears on
  the output ports after beat `m + 6`, and stays there until the next
  beat.
* Six is **exact**, not a lower bound (R030). Five beats is
  non-conforming and seven beats is non-conforming. Latency is part of
  the observable contract here, and an implementation that gets every
  sample value right but presents it one beat early or one beat late does
  not conform.
* At `n = 6` the required sample is `Iref(X[0]) = Iref(0)`,
  `Qref(X[0]) = Qref(0)`, using the post-reset phase. Beats 1 through 5
  are unspecified (R031) precisely because there is no `X[-1] .. X[-5]`
  to refer to.

### 5.5 Data hold

The pair `output_sample_i_tdata` / `output_sample_q_tdata` changes only
**at a rising `clk` edge**, never between two of them (R015). While `rst`
is low and `output_sample_tready` is low it does not change at all: it
changes only at a beat. Combined with `output_sample_tvalid` constantly
high (R011), no sample being offered is ever withdrawn or mutated.

## 6. Phase state: increment and load semantics

### 6.1 Phase load

The phase-load stream (`input_phase_tdata` / `tvalid` / `tready`) writes
`PHI` directly.

* It is accepted **only at a beat**, because `input_phase_tready` equals
  `output_sample_tready` (R012). A phase offered while
  `output_sample_tready` is low is not accepted, and `input_phase_tvalid`
  may be dropped again without the phase ever having changed (R025).
* When accepted at beat `n`, the written value becomes `PHI[n]` exactly:
  it replaces the phase and the increment for that beat is skipped
  (R024).
* The written value is used at full 32-bit resolution, including the low
  14 bits that `X` discards (R026): those bits are retained in `PHI` and
  affect later accumulation.

### 6.2 Phase increment write

The phase-increment stream (`input_phase_step_tdata` / `tvalid` /
`tready`) writes `STEP`.

* `input_phase_step_tready` is constantly high (R013), so the write is
  accepted on **every** rising edge at which `rst` is low and
  `input_phase_step_tvalid` is high. In particular it is accepted at
  edges that are **not** beats — this stream is not gated by
  `output_sample_tready` (R022).
* A write presented during cycle `c` is in effect from cycle `c + 1`
  onwards. It does **not** affect the increment applied at the rising
  edge that ends cycle `c` (R023). Formally, `STEP_pre(n)` in sect. 5.2
  is the value `STEP` had before beat `n`'s own edge.
* If `input_phase_step_tvalid` is held high across several cycles, each
  cycle's `input_phase_step_tdata` is written; `STEP_pre(n)` is the last
  such value written in a cycle ending strictly before beat `n`'s edge.
* There is no way to read `STEP` back, and no phase-increment write is
  ever rejected or lost other than by being overwritten by a later one,
  or by reset (R018).

## 7. Handshake and flow control

Three streams share one clock. Their handshakes are **not** independent,
and two of the three `ready`/`valid` signals are constants.

| Requirement | Rule |
|---|---|
| R011 | `output_sample_tvalid` is **constantly `1'b1`**, at every clock cycle, including while `rst` is high and including during the unspecified beats 1..5. |
| R012 | `input_phase_tready` is **combinationally equal to `output_sample_tready`** in the same cycle, at every clock cycle, including while `rst` is high. |
| R013 | `input_phase_step_tready` is **constantly `1'b1`**, at every clock cycle, including while `rst` is high. |

R012 requires a combinational path from the input port
`output_sample_tready` to the output port `input_phase_tready`. That is
deliberate. A registered version of `input_phase_tready`, or an
`input_phase_tready` tied to `1'b1`, is non-conforming even if every
sample value is correct.

`output_sample_tready` is therefore the **single flow-control input** of
the whole design. When it is high the design advances one beat; when it
is low the design is frozen apart from `STEP` (sect. 6.2). No second
flow-control mechanism is observable at the boundary: throughput is
exactly one sample per beat (R032), always, with no start-up ramp beyond
the six-beat latency and no bubble insertion.

## 8. What this contract does not say

Several readings of sect. 5 through sect. 7 are possible. The following
statements are the intended ones; each is the negation of a different
alternative reading.

1. `X` is the **top** 18 bits of `PHI` (`PHI[31:14]`), not the top 16
   and not the low 18 (R026).
2. The `-128` in `theta` is in units of the **18-bit phase index**, not
   of the 32-bit phase, not of degrees, and not of radians (R027).
3. `output_sample_tvalid` is a constant, not a data-valid or a
   pipeline-valid. It does not go low during reset, it does not go low
   during the unspecified start-up beats, and it does not go low when
   `output_sample_tready` is low (R011).
4. `input_phase_tready` is neither constant nor registered: it tracks
   `output_sample_tready` combinationally (R012).
5. `input_phase_step_tready` **is** constant, and unlike the phase-load
   stream the phase-increment stream is accepted on non-beat cycles too
   (R013, R022).
6. A phase load replaces `PHI`; the increment for that beat is skipped
   rather than added on top (R024).
7. The latency is six **beats** and is **exact** in both directions
   (R030). It is not six clock cycles, and it is not a minimum.
8. `output_sample_i_tdata` is the **cosine** and
   `output_sample_q_tdata` is the **sine** (R007, R008). Swapping them
   is non-conforming, and the two are distinguishable: at phase index
   `128` the pair is `(32767, 0)`.
9. The amplitude scale is `32767`, not `32768` (R009).
10. A phase-increment write does not affect the increment applied by the
    very edge during whose cycle it is presented (R023).

## 9. Worked examples

All values below are computed from R026 through R029. They are the
required values within the `+/- 2` tolerance of R029; the tolerance
applies to every entry in every table.

### 9.1 Eight-point constellation (static phase)

Load `PHI` once at some beat `m` with the value in column 1, hold
`STEP = 0` and `input_phase_tvalid` low afterwards, and hold
`output_sample_tready` high. From beat `m + 6` onwards the output pair
is constant at:

| `input_phase_tdata` | `X = PHI[31:14]` | angle | `Iref` | `Qref` |
|---|---|---|---|---|
| `32'h00200000` | 128 | 0 | `32767` | `0` |
| `32'h20200000` | 32896 | 45 deg | `23169` | `23169` |
| `32'h40200000` | 65664 | 90 deg | `0` | `32767` |
| `32'h60200000` | 98432 | 135 deg | `-23169` | `23169` |
| `32'h80200000` | 131200 | 180 deg | `-32767` | `0` |
| `32'hA0200000` | 163968 | 225 deg | `-23169` | `-23169` |
| `32'hC0200000` | 196736 | 270 deg | `0` | `-32767` |
| `32'hE0200000` | 229504 | 315 deg | `23169` | `-23169` |
| `32'h00000000` | 0 | `-2*pi*128/2**18` | `32766` | `-100` |
| `32'hFFFFC000` | 262143 | `-2*pi*129/2**18` | `32766` | `-101` |

The two bottom rows are the ones that distinguish a design that
implements the `-128` offset of R027 from one that does not: without the
offset both would read `(32767, 0)` and `(32767, -1)`.

### 9.2 Free-running ramp

Sequence: release `rst`; during the cycle whose rising edge is beat 1,
drive `input_phase_step_tvalid = 1` with
`input_phase_step_tdata = 32'h01000000`, then drop it; hold
`output_sample_tready = 1` throughout and `input_phase_tvalid = 0`
throughout.

By R023 the increment applied at beat 1 is still `0`, so
`PHI[1] = 0` and `PHI[n] = (n - 1) * 32'h01000000` for `n >= 1`. Since
`32'h01000000 / 2**14 = 1024`, the phase index advances by exactly 1024
per beat.

Sample data observed after each beat:

| beat `n` | `PHI[n-6]` | `X[n-6]` | `Iref` | `Qref` |
|---|---|---|---|---|
| 1..5 | — | — | unspecified (R031) | unspecified |
| 6 | `32'h00000000` | 0 | `32766` | `-100` |
| 7 | `32'h00000000` | 0 | `32766` | `-100` |
| 8 | `32'h01000000` | 1024 | `32759` | `703` |
| 9 | `32'h02000000` | 2048 | `32732` | `1507` |
| 10 | `32'h03000000` | 3072 | `32685` | `2310` |
| 11 | `32'h04000000` | 4096 | `32618` | `3111` |
| 12 | `32'h05000000` | 5120 | `32532` | `3911` |
| 13 | `32'h06000000` | 6144 | `32426` | `4708` |
| 14 | `32'h07000000` | 7168 | `32301` | `5502` |

Note beats 6 and 7 carry the same value: `PHI[0]` and `PHI[1]` are both
`0` because of R023.

### 9.3 Accumulator wrap

Continue from a state where the phase increment is `32'h00010000` (so
`X` advances by 4 per beat) and a phase of `32'hFFFF0000` was loaded at
beat 4. Then `PHI[m] = 32'hFFFF0000 + (m - 4) * 32'h00010000` modulo
`2**32`, which wraps to `32'h00000000` at `m = 5`.

| beat `n` | `PHI[n-6]` | `X[n-6]` | `Iref` | `Qref` |
|---|---|---|---|---|
| 10 | `32'hFFFF0000` | 262140 | `32766` | `-103` |
| 11 | `32'h00000000` | 0 | `32766` | `-100` |
| 12 | `32'h00010000` | 4 | `32766` | `-97` |
| 13 | `32'h00020000` | 8 | `32766` | `-94` |
| 14 | `32'h00030000` | 12 | `32766` | `-91` |
| 15 | `32'h00040000` | 16 | `32766` | `-87` |

The wrap is silent: no flag, no saturation, and no discontinuity in the
sample stream beyond the one the sine itself has.

### 9.4 Back-pressure

Take the sequence of sect. 9.2, but hold `output_sample_tready` low for
three cycles between beat 8 and beat 9. During those three cycles:

| Signal | Behaviour |
|---|---|
| `output_sample_tvalid` | stays `1'b1` (R011) |
| `input_phase_tready` | is low, all three cycles (R012) |
| `input_phase_step_tready` | stays `1'b1` (R013) |
| `output_sample_i_tdata` | holds `32759` (R015) |
| `output_sample_q_tdata` | holds `703` (R015) |
| `PHI` | unchanged (R025) |

When `output_sample_tready` returns high, the next rising edge is beat 9
and the table of sect. 9.2 resumes exactly where it left off. The three
skipped cycles do not appear anywhere in the sample sequence.

### 9.5 Phase-increment write while stalled

Take the same stall, and drive `input_phase_step_tvalid = 1` with a new
increment during the *second* of the three stalled cycles. The write is
accepted at that (non-beat) rising edge (R013, R022). The new increment
is in effect from the following cycle, so beat 9's increment — the first
beat after the stall — is already the new value.

This is the one piece of state in the design that a low
`output_sample_tready` does not freeze.

## 10. Throughput window and cycle measurement

Two counters describe cycle cost. They exist so that the cost of a
design in clock cycles is measured the same way for every design.

Measurement window, on a design that has been reset and then given a
non-zero phase increment:

* `output_sample_tready` is held high continuously for the whole window.
* `input_phase_tvalid` is held low for the whole window.
* The window begins at beat 8 and covers `THROUGHPUT_SAMPLES = 256`
  consecutive output transfers.

Counters:

| Counter | Definition |
|---|---|
| `op_count` | number of output transfers in the window, i.e. rising edges at which `output_sample_tvalid` and `output_sample_tready` are both high |
| `total_op_cycles` | number of clock cycles from the cycle containing the first counted transfer through the cycle containing the last counted transfer, inclusive |

An "operation" is **one output sample transfer** — one `(i, q)` pair
handed to the consumer.

Because `output_sample_tvalid` is constantly high (R011) and the design
advances exactly one sample per beat (R032), a conforming design in this
window has

```
op_count        = 256
total_op_cycles = 256
total_op_cycles / op_count = 1.0
```

The ratio being anything other than `1.0` means the design is not
transferring one sample per beat, which is a conformance failure rather
than a slow-but-correct result.

## 11. Requirement list

### Identity and configuration

| ID | Requirement |
|---|---|
| R001 | The top-level module is named `sine_dds`. |
| R002 | There is a single clock `clk`; all state updates occur on its rising edge. No second clock domain, no gated clock, no negative-edge-triggered state. |
| R003 | `rst` is active high and synchronous. |
| R004 | The graded configuration is `PHASE_WIDTH = 32`, `OUTPUT_WIDTH = 16`, `INITIAL_PHASE = 0`, `INITIAL_PHASE_STEP = 0`. The testbench applies no parameter overrides. |
| R033 | No stream has `tlast`, `tkeep`, `tuser`, `tstrb` or `tid`, and there are no ports beyond the table in `/app/spec/interface.md` sect. 2. |

### Data types

| ID | Requirement |
|---|---|
| R005 | `input_phase_tdata` is a 32-bit unsigned phase. |
| R006 | `input_phase_step_tdata` is a 32-bit unsigned phase increment. |
| R007 | `output_sample_i_tdata` is a 16-bit two's-complement signed sample carrying the **cosine**. |
| R008 | `output_sample_q_tdata` is a 16-bit two's-complement signed sample carrying the **sine**. |
| R009 | The ideal reference amplitude scale is `2**15 - 1 = 32767`, with ideal range `-32767 .. +32767`. Implementation outputs obey the 16-bit signed representation and R029, with no additional clamping requirement. |
| R010 | Phase wraps rather than clamping (R016), the output traverses its full range indefinitely, and no port reports an error or out-of-range condition (R033). The internal rounding convention is unconstrained: any convention conforms provided R029 holds. |

### Handshake

| ID | Requirement |
|---|---|
| R011 | `output_sample_tvalid` is constantly `1'b1`, in every cycle, including while `rst` is high. |
| R012 | `input_phase_tready` equals `output_sample_tready` combinationally, in the same cycle, in every cycle, including while `rst` is high. |
| R013 | `input_phase_step_tready` is constantly `1'b1`, in every cycle, including while `rst` is high. |
| R014 | A **beat** is a rising `clk` edge at which `rst` is low and `output_sample_tready` is high. Beats are numbered from 1 after each reset. |
| R015 | The pair `output_sample_i_tdata` / `output_sample_q_tdata` changes only at a rising `clk` edge, never between two rising edges. While `rst` is low it changes only at a beat, so it holds while `output_sample_tready` is low. |
| R032 | Throughput is exactly one output sample transfer per beat. No bubbles, no start-up ramp beyond the latency of R030. |

### Phase state

| ID | Requirement |
|---|---|
| R016 | All phase arithmetic is modulo `2**32` and wraps silently. |
| R017 | At every rising edge with `rst` high, `PHI` is set to `INITIAL_PHASE = 0`. `PHI[0] = 0`. |
| R018 | At every rising edge with `rst` high, `STEP` is set to `INITIAL_PHASE_STEP = 0`. |
| R019 | While `rst` is high, the *value* of the two sample data ports is unspecified. Their timing is not: R015 still holds, so the value may move only at a rising `clk` edge. |
| R020 | Reset is synchronous: it requires at least one rising `clk` edge with `rst` high, and one such edge is sufficient. |
| R021 | Reset applied mid-stream is equivalent to reset at time zero: `PHI` and `STEP` return to `0` and beat numbering restarts at 1. |
| R022 | A phase-increment write is accepted at every rising edge with `rst` low and `input_phase_step_tvalid` high, whether or not that edge is a beat. |
| R023 | A phase-increment write presented during cycle `c` is in effect from cycle `c + 1`. It does not affect the increment applied at the edge ending cycle `c`. |
| R024 | At a beat, an accepted phase load replaces `PHI`; the increment is not applied at that beat. Load has priority over increment. |
| R025 | At a rising edge that is not a beat, `PHI` does not change and a phase offered on the phase-load stream is not accepted. |

### Output function

| ID | Requirement |
|---|---|
| R026 | The phase index is `X = PHI[31:14]`, the top 18 bits of the 32-bit phase. |
| R027 | `theta(x) = 2*pi*(x - 128) / 2**18`. The `-128` offset, in units of the 18-bit phase index, is normative. |
| R028 | `Iref(x) = trunc_toward_zero(cos(theta(x)) * 32767.0)`, `Qref(x) = trunc_toward_zero(sin(theta(x)) * 32767.0)`. |
| R029 | For every specified beat, `abs(i - Iref) <= 2` and `abs(q - Qref) <= 2`, componentwise. This is the entire accuracy contract. |
| R030 | Latency is exactly six beats: after beat `n` (for `n >= 6`) the sample data ports carry the pair for `X[n-6]`. Not five, not seven, and counted in beats rather than clock cycles. |
| R031 | Beats 1 through 5 after each reset carry unspecified sample data. |

## 12. Specification decisions

Everything in sect. 5 through sect. 7 is a requirement. The items below
are the places where this specification had to **decide** something that
the mathematics of a direct digital synthesiser does not decide by
itself. They are listed so that no reader has to guess which parts are
forced and which parts are choices, and so that a reader who expected a
different convention can find it here rather than infer it from a
failure.

| ID | Decision | Why it is stated rather than left open |
|---|---|---|
| A1 | The graded configuration is exactly the four values in sect. 3, and the testbench applies no parameter overrides. | A generic DDS is parameterised. Grading needs one configuration, and gate-level netlists carry no parameters at all, so the configuration is pinned rather than swept. |
| A2 | The `-128` phase-index offset (R027) is part of the contract, not a tolerable implementation detail. | The offset is a systematic `-2*pi*128/2**18` rotation of the whole output. It is well outside the `+/- 2` LSB accuracy window of R029, so it has to be either required or forbidden; this specification requires it. |
| A3 | The accuracy contract is `+/- 2` LSB per component against a truncate-toward-zero reference, and nothing else. | An accuracy contract needs a bound and a comparison value; both are pinned here so that two implementations of equal quality cannot disagree about whether they pass. The rounding convention pinned is the *reference's*, not the implementation's — R010 leaves the latter free. No spectral requirement is imposed. |
| A4 | The six-beat latency (R030) is exact rather than a minimum. | Latency is either observable or it is not. Making it exact makes the output sequence a function of the input sequence alone, which is what lets the specification be checked at all; a "minimum" reading would leave the sample index at a given beat undetermined. |
| A5 | Beats 1..5 after reset, and the sample ports while `rst` is high, are unspecified **in value** (R019, R031) rather than pinned. The freedom is value-only; R015 still times them. | Reset in this design clears the phase state, not the sample-generating arithmetic. Pinning those values would demand more reset logic than the behaviour needs; leaving them free means a design that also clears the sample path at a rising edge and one that does not both conform. The timing is *not* left free, because a pair that moves between two rising edges is unobservable to a consumer clocked on `clk` and would make R015 untestable. |
| A6 | The sample data ports hold their value while `output_sample_tready` is low (R015). | With `output_sample_tvalid` constantly high, a sample that changed while un-accepted would be a sample silently lost by the consumer. R015 is stated so the hold is testable rather than incidental. |
| A7 | `output_sample_tvalid` is required to be high even while `rst` is high (R011). | "Valid during reset" is unusual for a stream interface, so it is called out explicitly. It follows from `output_sample_tvalid` being a constant rather than a status flag. |
| A8 | A phase load offered while `output_sample_tready` is low is dropped, not captured and not queued (R025). | R012 makes `input_phase_tready` low in exactly those cycles, so under the handshake rules no transfer occurs. Stating it separately removes the reading in which the phase-load port is a simple write port that ignores its own `tready`. |
| A9 | The measurement window of sect. 10 begins at beat 8 and covers 256 transfers. | The window has to start inside the specified region (R031, hence beat 6 or later) and has to be the same for every design for the cycle counts to be comparable. Both numbers are conventions of this specification, not properties of a DDS. |
