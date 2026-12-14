# `lfsr_crc` — functional specification (normative)

A streaming CRC-32 generator. Octets are handed in one per clock cycle; the
32-bit output continuously carries the CRC of everything handed in since the last
reset. The algorithm is CRC-32/ISO-HDLC — the Ethernet frame-check sequence, the
same function as `gzip`'s and `zlib`'s `crc32`.

This file specifies **observable behaviour at the module boundary only**: what
appears on the output port, and when, in response to the input ports. It does not
prescribe internal structure — any state encoding, table, unrolling or arithmetic
rearrangement is acceptable as long as the boundary behaviour below holds.

The port list, widths and directions are frozen in `interface.md`. Requirement
tags `[Rnnn]` are stable identifiers; they are referenced from the port table and
from this specification.

Keywords: **shall** = required; **may** = permitted; **unspecified** = deliberately
outside the contract, may do anything that does not violate another requirement.

---

## 1. Overview

* The module holds one piece of state: the *message*, i.e. the sequence of octets
  appended since the last reset.
* An octet is appended on any rising `clk` edge at which `rst` is 0 and
  `data_in_valid` is 1 **[R040]**. Such an edge is called an **accepting edge**.
* `crc_out` always reads the CRC of the message as it stands **[R020]**. There is
  no start command, no finish command, no flush and no completion flag: the result
  is simply always there.
* Reset empties the message **[R011]**.

The whole contract is therefore two things: *which function of the octet sequence*
`crc_out` carries (§5), and *at which clock edge* it changes (§6).

---

## 2. Clocking

**[R001]** `clk` is the single clock. Every state change shall be synchronous to
its **rising** edge. No output may change other than in response to a rising `clk`
edge.

**[R002]** There is no second clock domain, no clock division and no gated or
derived clock at the boundary. All five ports of `interface.md` §3 belong to the
`clk` domain and all inputs are synchronous to it: they are guaranteed to be
stable around each rising edge and need no synchroniser.

---

## 3. The result port

**[R003]** `crc_out` is a **registered** output. It is not a combinational
function of `data_in` or `data_in_valid`: within one clock cycle, changing either
input shall not change `crc_out`.

**[R004]** `crc_out` is meaningful in **every** cycle after the first reset edge.
There is no cycle in which it holds an intermediate, partial or otherwise invalid
value that a consumer must avoid. Consequently there is no valid, done or busy
output and none may be added (`interface.md` §1 freezes the port list).

---

## 4. Reset

**[R010]** `rst` is **active-high and synchronous**: it takes effect on rising
edges of `clk` at which it is 1. A pulse that does not cover a rising edge need
not be observed.

**[R011]** On any rising edge at which `rst` is 1, the message shall become
**empty**, and from that edge onward `crc_out` shall read `32'h00000000` — the CRC
of the empty message, see [R034] — for as long as no octet is appended.

**[R012]** `rst` **dominates** `data_in_valid`. On a rising edge at which both are
1, the octet on `data_in` shall **not** be appended; the edge behaves exactly as
[R011] describes. An implementation may not treat that combination as
"reset, then append".

**[R013]** A **single** rising edge with `rst` = 1 is sufficient. Holding `rst`
high for further edges shall change nothing observable: `crc_out` stays at
`32'h00000000` and the message stays empty, however long the assertion lasts.

**[R014]** No priming, warm-up or dead cycle follows the deassertion of `rst`. The
**first** rising edge at which `rst` is 0 may be an accepting edge, and the octet
it carries shall be the first octet of the new message. In particular, the very
first octet of a message never needs a special sequence on the input ports.

**[R015]** The value of `crc_out` **before the first rising edge at which `rst` is
1** is unspecified. The reset in [R011] is the only way to reach a defined state;
a power-up initial value is permitted but nothing may depend on it.

---

## 5. The CRC function

### 5.1 Definition

**[R020]** Let `M = B[0], B[1], … B[N-1]` be the octets appended since the last
reset, in the order of their accepting edges. Then `crc_out` shall read
`CRC32(M)`, defined below, and nothing else.

**[R021]** `CRC32` is CRC-32/ISO-HDLC, with the published parameter set

| parameter | value |
|---|---|
| width | 32 |
| polynomial | `0x04C11DB7` (normal notation) |
| initial value | `0xFFFFFFFF` |
| input reflected | yes |
| output reflected | yes |
| final XOR | `0xFFFFFFFF` |

This is the frame-check sequence of IEEE 802.3, the CRC of RFC 1952 §8, and the
function computed by `zlib.crc32` / `gzip`.

**[R022]** Normative reference formulation. Written in the reflected form, in
which the polynomial appears as `0xEDB88320` (the bit-reversal of `0x04C11DB7` —
the same polynomial, written for a right-shifting register):

```
function CRC32(M):
    crc = 0xFFFFFFFF
    for each octet B of M, in message order:
        crc = crc XOR B                       # B occupies the low 8 bits
        repeat 8 times:
            if (crc AND 1) != 0:
                crc = (crc >> 1) XOR 0xEDB88320
            else:
                crc = (crc >> 1)
    return crc XOR 0xFFFFFFFF                 # 32-bit result
```

Any implementation that computes this function is correct. The bit-serial shape
above is a *definition*, not a required structure: unrolling it, tabulating it, or
computing all eight steps of one octet as one combinational block are all
permitted and none is preferred.

**[R023]** Check value. The nine ASCII characters `123456789`
(`0x31 0x32 … 0x39`), appended in that order to an empty message, shall give
`crc_out = 32'hCBF43926`. This is the published check value of the parameter set
in [R021]; it pins the polynomial, the initial value, the final XOR and both
reflections simultaneously.

### 5.2 Ordering

**[R030]** Octet order is the order of accepting edges. The octet accepted at the
earlier edge is the earlier octet of the message. There is no reordering, no
buffering that could reorder, and no lookahead.

**[R031]** `crc_out[31:0]` is the 32-bit result of [R022] in the ordinary binary
sense: `crc_out[0]` is its least significant bit, `crc_out[31]` its most
significant. `32'hCBF43926` in [R023] therefore means `crc_out[31:24] = 8'hCB`.

**[R032]** Bit order inside an octet is **reflected**: `data_in[0]` is the bit fed
to the register first, `data_in[7]` last. This is what "input reflected" in
[R021] means, and it is what the `crc XOR B` step of [R022] does with `B` in the
low eight bits. Feeding an octet most-significant bit first computes a different
function and is a violation of this requirement.

**[R033]** `crc_out` is a function of the octet **sequence** alone. It does not
depend on when the octets arrived, how many idle cycles separated them, or how
long the message has been sitting complete. Two runs that append the same octets
in the same order shall show the same `crc_out`, whatever the gaps.

**[R034]** The empty message. Immediately after reset, with no octet yet
appended, `crc_out` shall read `32'h00000000` — which is what [R022] returns for
`N = 0`, namely `0xFFFFFFFF XOR 0xFFFFFFFF`. The reset value and the CRC of the
empty message are the same number by construction, not by coincidence.

**[R035]** There is no message length limit, no length field, no padding, and no
terminating or flushing operation. After `N` accepting edges `crc_out` reads the
CRC of exactly those `N` octets, for every `N ≥ 0`.

---

## 6. Timing contract

**[R040]** Update edge and latency. Let an accepting edge append octet `B` to a
message `M`. Then:

* at every negedge and at every point of the cycle **before** that edge — that is,
  while `B` is sitting on `data_in` with `data_in_valid` high — `crc_out` still
  reads `CRC32(M)`, the value **without** `B`;
* from that edge onward `crc_out` reads `CRC32(M ‖ B)`.

The latency from "octet present on the port" to "octet included in `crc_out`" is
therefore exactly **one rising `clk` edge**, for every octet, always. An
implementation shall not insert an additional register stage between the accepting
edge and `crc_out`, and shall not need more than one edge for any octet value or
any message length.

**[R041]** Hold. Consider a rising edge that is neither an accepting edge nor a
**reset edge** — i.e. an edge at which `rst` was 0 and `data_in_valid` was 0. At
such an edge `crc_out` shall not change and the message shall stay exactly as it
was. While `data_in_valid` is 0 the value on `data_in` is irrelevant and shall
have no effect whatsoever: an implementation may not append it, and may not let it
disturb the stored message. An idle stretch of any length leaves the message
exactly as it was, so a message may be handed in over as many separate bursts as
the source likes.

This hold requirement does **not** extend to edges at which `rst` is 1. Those are
not accepting edges either, but they are governed by [R011] and [R012], which
require the opposite of holding: the message empties and `crc_out` becomes
`32'h00000000`. An implementation that holds `crc_out` through a reset edge — so
that the CRC of an earlier, non-empty message survives the reset — violates
[R011], not this requirement.

**[R042]** Sustained rate. With `data_in_valid` held at 1 across consecutive
rising edges, **every** one of those edges is an accepting edge: the module shall
absorb one octet per clock cycle indefinitely. There is no back-pressure, no
recovery cycle between octets, no maximum burst length and no gap requirement —
correspondingly, `interface.md` §1 provides no ready output that could stall the
source.

**[R043]** The only way the message changes is an accepting edge, and the only way
it is discarded is a rising edge with `rst` = 1. There is no other input
combination with an observable effect.

---

## 7. Throughput

The cycle cost of an octet is fixed by §6 at exactly one clock cycle, and [R042]
forbids anything slower while [R040] forbids anything faster. No implementation
choice can change it.

The hidden evaluator reports that quantity as
`total_op_cycles` over `op_count`, measured across one back-to-back burst; one
"op" there is one appended octet. Because the count is pinned by this contract at
one cycle per octet, it is reported for information and is not something an
implementation can trade away. What an implementation does control is how short a
clock period the design closes at, and how much area and power it takes to get
there.

---

## 8. Out-of-contract summary

Collected here so nothing has to be inferred. Behaviour in these situations is
**unspecified** and is not exercised:

| tag | situation |
|---|---|
| [R015] | `crc_out` before the first rising edge at which `rst` is 1. |
| — | Any input port at `x` or `z`. All inputs are driven to 0 or 1 at all times. |
| — | A CRC *check* or *verify* mode. This module only generates; there is no comparison input and no match output, and `interface.md` §1 freezes the port list accordingly. |
| — | More than one octet per clock cycle. `data_in` is eight bits wide; there is no wider lane and no byte-enable. |
| — | Any parameter value other than the defaults (permitted, never overridden — see `interface.md` §2). |

Everything not listed here is specified above. [R011] plus [R014] make the
module's behaviour fully determined from power-up: assert `rst` for at least one
rising edge, deassert it, and both the message and `crc_out` are in a known state.
