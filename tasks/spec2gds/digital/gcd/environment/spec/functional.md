# `gcd` — functional specification (normative)

Implement a synthesisable Verilog module `gcd` whose **observable behaviour at its
port boundary** matches this document. The module boundary is frozen in
`interface.md`; read that first.

This document specifies only what is observable from outside the module: the values
`req_rdy`, `resp_msg` and `resp_val` take, and when. It does not prescribe any
internal organisation. How the result is computed, how many rising edges an
operation takes, how many registers or arithmetic units exist, whether outputs come
from a register or from combinational logic, and how internal state is initialised
are all yours to choose, provided the contract below holds.

Labels of the form `[R0xx]` identify individual requirements so that later sections
of this document can refer back to them.

---

## 1. Function

The module computes the **greatest common divisor** of two unsigned integers, one
operand pair per request.

**Result. [R001]** For an accepted request carrying operands `a` and `b`, the module
responds with `gcd(a, b)`: the largest non-negative integer that divides both `a`
and `b` without remainder.

**Operands. [R002]** Operands are **unsigned** 16-bit integers, carried in the
32-bit request payload as

```
a = req_msg[31:16]
b = req_msg[15:0]
```

so the request `req_msg = 32'h000C_0008` means `a = 12`, `b = 8`. Both operands
range over the full `0` to `65535` interval. There is no signed interpretation
anywhere in this module.

**Zero operand. [R003]** `gcd(x, 0) = gcd(0, x) = x` for every `x`. This follows the
usual convention that every integer divides zero, so the divisors common to `x` and
`0` are exactly the divisors of `x`, the largest of which is `x` itself.

**Both operands zero. [R004]** `gcd(0, 0) = 0`. Every integer divides zero, so this
case has no largest common divisor in the ordinary sense; the value `0` is fixed by
convention and is the required response.

**Result width. [R005]** `gcd(a, b)` never exceeds `max(a, b)`, so the result always
fits in the 16 bits of `resp_msg` and is never truncated, saturated or wrapped. The
largest reachable result is `65535`, produced by `a = b = 65535`.

**Commutativity. [R006]** `gcd(a, b) = gcd(b, a)`. The order of the two operands
within `req_msg` does not affect the result. It may affect how long the operation
takes; that is unconstrained (§6).

**Total function. [R007]** Every one of the 2^32 possible `req_msg` values is a legal
request. No operand pair is rejected, flagged or treated as an exception, and there
is no error-reporting path on this boundary.

## 2. Request channel

**Request transfer. [R008]** A request is transferred on a rising edge of `clk` if
and only if `req_val` and `req_rdy` are both high immediately before that edge. That
edge is the **accepting edge** of the operation.

**Operand sampling. [R009]** The module samples `req_msg` at the accepting edge. The
value of `req_msg` at any other time has no effect on any observable output, so the
caller is free to change it, drive it to zero, or leave it floating between
transfers.

**Ready is unconditional. [R010]** `req_rdy` is high whenever the module is able to
accept a request, whether or not `req_val` is asserted, and `req_rdy` must not be a
combinational function of `req_val`. As a consequence, holding an operand pair on
`req_msg` with `req_val` low starts nothing: no operation begins and no response is
ever produced for it.

**One operation at a time. [R011]** At most one operation is in flight. Numbering the
rising edges of `clk` as in §6, so that the accepting edge is edge 0, `req_rdy` is
**low immediately before every rising edge `n` at least 1** until that operation ends
— that is, from the accepting edge through the retiring edge of its response (R018)
inclusive, or until the operation is aborted by `reset` (R017), whichever happens
first. There is no grace cycle: `req_rdy` is not high in the cycle that begins at the
accepting edge.

A second request therefore cannot be accepted while an earlier one is unanswered.
Because R008 makes acceptance conditional on `req_rdy`, a caller that holds `req_val`
high continuously cannot force one, and it does not need to.

**Returning to ready. [R012]** After a response is retired, `req_rdy` must go high
again within 1024 rising edges of `clk`, so that a caller polling `req_rdy` makes
progress. A caller that has a request waiting may see it accepted on the first rising
edge at which `req_rdy` is high again.

## 3. Reset

**Polarity and synchronicity. [R013]** `reset` is **active high** and
**synchronous**. It is sampled at rising edges of `clk` and has no effect between
edges. Driving `reset` high for **one** rising edge is sufficient to place the module
in the reset state described below; holding it high for further edges is legal and
changes nothing further.

**Observable state after deassertion. [R014]** Once `reset` has been sampled high at
a rising edge and is then sampled low, the module is in its idle, request-accepting
state:

* `req_rdy` is **high**, and
* `resp_val` is **low**,

and both remain so until a request is accepted. This is required from the first
rising edge at which `reset` is sampled low onward; it is not permitted for
`resp_val` to pulse high, or for `req_rdy` to be low, in any cycle of the interval
between reset deassertion and the first accepting edge.

This requirement is **unconditional**: it holds whatever the module was doing when
`reset` arrived. In particular it holds when `reset` arrived with a response already
computed and waiting to be retired — that response is discarded rather than delivered
after the reset (R017, R021).

**`resp_msg` after reset. [R015]** `resp_msg` carries no defined value in the reset
state and is not observed there. There is no requirement to clear, zero or otherwise
initialise it, and no requirement that internal operand storage be reset — reset is a
requirement on `req_rdy` and `resp_val` only.

**First transaction after reset. [R016]** The first request offered after reset
deassertion is accepted on the first rising edge at which `req_val` and `req_rdy` are
both high (R008), and is answered exactly like any other request. No warm-up
transaction, no dummy request and no settling interval is needed: the earliest legal
accepting edge is the first rising edge at which `reset` is sampled low, if `req_val`
is high at that edge.

**Reset during an operation, and what "in flight" means. [R017]** An operation is
**in flight** from its accepting edge (R008) until its response is retired (R018).
This explicitly **includes** the interval in which the result has already been
computed and `resp_val` is high, waiting for the caller to raise `resp_rdy`: a
computed-but-unretired response is still an operation in flight.

Asserting `reset` while an operation is in flight **aborts** it, at whatever point it
has reached — still computing, or already holding a result:

* On the rising edge at which `reset` is sampled high, the module abandons the
  operation and enters the reset state of R014: `req_rdy` high, `resp_val` low.
* An un-retired response is **discarded**. If `resp_val` was high, it goes low as
  R014 requires, and the value that was on `resp_msg` is lost; the caller never
  receives that response. The hold of R021 does not survive `reset`.
* The aborted request is not answered after the reset either: `resp_val` does not go
  high again for it, and its operands are discarded. A request accepted after the
  reset is answered from its own operands alone, with no contribution from the
  aborted one.

**Reset takes precedence. [R017a]** Where `reset` and any other clause of this
document ask for different things at the same rising edge, `reset` wins. It outranks
the R021 response hold, the R011 `req_rdy` hold and the R023 retirement path, and no
caller obligation — raising `resp_rdy`, for instance — has to be discharged first.
A response that was already retired before `reset` was sampled high is unaffected:
that operation had already ended, so there is nothing to abort.

## 4. Response channel

**Response transfer. [R018]** A response is transferred — **retired** — on a rising
edge of `clk` if and only if `resp_val` and `resp_rdy` are both high immediately
before that edge.

**At most one response per accepted request. [R019]** Each accepted request is
answered by exactly one retired response unless it is aborted by `reset`, in which
case it is never answered. `resp_val` is asserted once for that operation, and is not
asserted again until another request has been accepted. A request that was never
accepted produces no response (R010). A request aborted by `reset` receives none
either: whatever it had already put on the response channel is discarded rather than
delivered, and `resp_val` does not go high for it after the reset (R017, R021a).

**Valid is unconditional. [R020]** `resp_val` is high whenever a computed result is
waiting to be retired, whether or not `resp_rdy` is asserted, and `resp_val` must not
be a combinational function of `resp_rdy`. A result discarded by `reset` is no longer
waiting to be retired (R021a), so this does not oblige `resp_val` to go high again
after a reset.

**The response holds until it is retired. [R021]** From the first cycle in which
`resp_val` is high until the response is retired, `resp_val` stays high and
`resp_msg` holds one constant value — the result of R001. Back-pressure is
unbounded: a caller may leave `resp_rdy` low for any number of rising edges, and the
result must still be intact when it finally raises it. `resp_msg` is read while
`resp_val` is high, at an arbitrary rising edge within that window.

**The hold is bounded by reset, and by nothing else. [R021a]** `reset` ends the hold.
If `reset` is sampled high at a rising edge while `resp_val` is high and that response
has not been retired, the response is **discarded**: `resp_val` goes low as R014
requires, `resp_msg` reverts to being unspecified (R022), and the caller never
receives that response (R017). Retirement and `reset` are the only two events that may
end the hold; the number of rising edges for which the caller leaves `resp_rdy` low is
otherwise irrelevant, however large. Consequently the promise of the paragraph above
is to be read as holding *for as long as no reset intervenes* — an implementation is
not required to, and must not, deliver a response across a reset.

**`resp_msg` outside the valid window. [R022]** While `resp_val` is low, `resp_msg`
is unspecified. It may hold stale data, change every cycle, or be undefined; nothing
reads it, and no requirement in this document constrains it.

**After retirement. [R023]** Retiring a response ends the operation. `resp_val` is
**low throughout the cycle that begins at the retiring edge** — that is, low
immediately before the next rising edge — and the module returns to accepting requests
(R012). No exception to this is reachable: R011 keeps `req_rdy` low through the
retiring edge, so no other request can have been accepted by then, and R024 gives
every operation a latency of at least one edge, so no newly accepted request could
raise `resp_val` that soon either. `resp_val` next goes high only for a later accepted
request (R019).

## 5. Transaction sequence

Putting §2 to §4 together, one complete transaction is:

```
1. reset is deasserted; req_rdy is high, resp_val is low            (R014)
2. the caller raises req_val with a and b on req_msg
3. rising edge with req_val and req_rdy both high -> accepting edge (R008)
      the module samples req_msg                                   (R009)
      req_rdy goes low                                             (R011)
4. some number of rising edges pass                                (R024)
5. resp_val goes high with resp_msg = gcd(a, b)                    (R001, R021)
6. the caller raises resp_rdy
7. rising edge with resp_val and resp_rdy both high -> retiring edge(R018)
8. resp_val goes low, req_rdy goes high; back to step 2             (R012, R023)
```

Transactions are strictly sequential (R011): step 3 of the next transaction cannot
precede step 7 of the current one.

A `reset` sampled high at any rising edge cuts the sequence short wherever it is,
including between steps 5 and 7 — result computed, `resp_val` high, not yet retired.
The transaction is then abandoned unanswered and the module is back at step 1 (R017,
R017a, R021a). A caller that has raised `req_val` or is waiting on a response must
therefore treat a reset as cancelling that transaction outright.

## 6. Latency

**Latency is data-dependent and unconstrained from below. [R024]** The number of
rising edges between the accepting edge and the response is a property of your
implementation and of the operand values. This document places no lower bound on it
and no requirement that it be the same for every operand pair. Nothing in the
contract requires a particular number of edges for a particular operand pair.

**Latency is measured as follows.** Number the rising edges of `clk` so that the
accepting edge (R008) is edge 0. Let `L` be the smallest `n` at least 1 such that
`resp_val` is high immediately before edge `n`. `L` is the latency of that
transaction. `L` is at least 1: a response cannot be observed in the same cycle as
the accepting edge, because "immediately before edge 0" is the cycle in which the
request had not yet been accepted.

The hidden evaluator reports `total_op_cycles` and
`op_count`, whose ratio is the mean of `L` over the transactions it runs, measured
exactly this way.

**Termination bound. [R025]** Every accepted request must be answered: `L` must be at
most 131072 for every operand pair in the range of R002. An operation that has not
asserted `resp_val` by then has failed. Retiring a response is the caller's
responsibility and is not counted in `L` — back-pressure (R021) does not consume the
bound.

## 7. Worked examples

The following operand pairs and responses are the classical worked examples of the
Euclidean algorithm plus the boundary cases of §1. They illustrate the functional rules independently of the hidden test selection.

| `a` | `b` | `resp_msg` | why this pair |
|---|---|---|---|
| 1071 | 462 | 21 | the standard worked example of the Euclidean algorithm |
| 462 | 1071 | 21 | the same pair with the operands exchanged (R006) |
| 48 | 18 | 6 | textbook example; both operands even |
| 252 | 105 | 21 | textbook example |
| 1769 | 551 | 29 | textbook example; both operands are products of two primes |
| 13 | 17 | 1 | two distinct primes, so the operands are coprime |
| 12 | 8 | 4 | `req_msg = 32'h000C_0008` |
| 0 | 0 | 0 | R004 |
| 7 | 0 | 7 | R003 |
| 0 | 9 | 9 | R003, other operand position |
| 1 | 1 | 1 | smallest non-zero pair |
| 1 | 4096 | 1 | one operand is 1, so the result is 1 |
| 65535 | 65535 | 65535 | largest reachable result (R005) |
| 65535 | 21845 | 21845 | 65535 = 3 x 21845, so `b` divides `a` |

## 8. What this contract does not constrain

Stated explicitly so that the boundary of the contract is not guessed at:

* The algorithm used to compute the result, and therefore the number of rising edges
  each operand pair takes (R024).
* Whether `resp_msg` and `resp_val` are driven from registers or from combinational
  logic, and how deeply the datapath is registered.
* The number, width and kind of arithmetic and comparison operators instantiated.
* The encoding and number of internal control states.
* The value of `resp_msg` while `resp_val` is low (R022), and the contents of
  internal storage in the reset state (R015).
* Anything about power, area, clock period or the back-end flow; this document is a
  functional contract only.

The following are **not** freedoms, and restating them here so they are not mistaken
for such: the port list and widths of `interface.md`, the val/rdy transfer rule
(R008, R018), the unconditionality of `req_rdy` and `resp_val` (R010, R020), the
response hold and its one bound (R021, R021a), the single-outstanding rule with no
grace cycle on `req_rdy` (R011), the precedence of `reset` over everything else on
this boundary (R017a), the single-clock rising-edge-only discipline
(`interface.md` §5), the reset contract (§3), and the zero-operand conventions
(R003, R004).
