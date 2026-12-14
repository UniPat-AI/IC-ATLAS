# `cam` — functional specification

A 32-row × 64-bit content-addressable memory. It stores up to 32 values,
one per row, and every cycle it reports which rows currently hold the
64-bit value presented on `compare_data`.

The module boundary is frozen in `/app/spec/interface.md`; this file
specifies the observable behaviour at that boundary. Everything here is
expressed only in terms of the ports and of clock edges — nothing in this
file constrains how the storage or the comparison is organised
internally.

Terminology used throughout:

* **edge** — a rising edge of `clk`.
* **cycle n** — the interval between edge *n* and edge *n+1*. Cycle *n*
  therefore **begins at edge *n*** and ends at the next edge; edge *n* and
  cycle *n* carry the same number. "An output reads *x* in cycle *n*" means
  the output holds *x* over that whole interval, so a testbench may sample
  it at any point strictly between the two edges — half a cycle after
  edge *n* is the natural place.
* **row**, **entry** — one of the 32 storage slots, addressed 0 … 31.

There is exactly one numbering convention in this file, the one above, and
every latency statement below is expressed in it. In particular, a value
that a flip-flop captures at edge *n* is readable in cycle *n*, not in
cycle *n+1*.

---

## 1. Abstract state

The observable state of the module is exactly one table:

```
entry[0 .. 31], each independently either
    EMPTY
    OCCUPIED(value)      with value a 64-bit vector
```

Nothing else is observable. Two states with the same table are
indistinguishable through the ports.

`EMPTY` and `OCCUPIED(0)` are **different states** and must be
distinguishable: an entry holding the value zero matches a query of zero,
an empty entry matches nothing at all. An implementation therefore needs
a per-row occupancy bit (or equivalent); it cannot represent emptiness by
storing zero.

Three state transitions exist — reset, write and delete — and one
non-mutating observation — search. Reset, write and delete are the only
things that change the table; a search never changes it.

---

## 2. Reset

`rst` is synchronous and active high (`/app/spec/interface.md` §3).

**R-1.** An edge that samples `rst` as 1 sets **every** entry to `EMPTY`.
One such edge is sufficient; holding `rst` high for longer has no
additional effect on the table.

**R-2.** `rst` may be asserted at any time, including in the middle of a
write or delete operation. When it is, that operation is abandoned: after
reset the table is empty, and no partial effect of the abandoned
operation is observable.

**R-3.** For each assertion of `rst`, let edge *E* be that assertion's
first edge that samples `rst` as 1. From cycle *E* onward — the cycle that
begins at that edge — and for as long as `rst` stays high, `write_busy`
reads 1. No operation can be accepted while `rst` is high.

**R-4.** After `rst` returns to 0, the module may need an
**initialisation interval** before it can accept its first operation.
`write_busy` reads 1 for the whole of that interval and reads 0 once it
is over. The interval shall be at most **1024 cycles**, counted from the
first edge that samples `rst` as 0. An interval of zero cycles is
allowed, i.e. `write_busy` may read 0 immediately.

**R-5.** With *E* as in R-3: edge *E* empties the table (R-1) and is at the
same time the application edge of whatever query `compare_data` carries
then (S-1), so the two collide at that one edge. In **cycle *E*** all four
match outputs — `match`, `match_many`, `match_addr`, `match_single` — are
therefore **not specified**. An implementation may answer that query
against the table as it stood before edge *E*, or against the emptied
table, or neither, and a consumer must not sample the match outputs in
cycle *E*. This is the freedom S-9 gives the target row of a write during
its own operation, applied to all 32 rows at the one edge that rewrites all
of them.

From **cycle *E*+1** onward the emptied table is what searches see: for as
long as `rst` stays high, and throughout the initialisation interval of
R-4, `match` reads 0 and `match_many` reads all-zeros, whatever
`compare_data` carries — by R-1 and the search rules of §4. (`match_addr`
and `match_single` are unspecified in those cycles too, by S-6, because
`match` is 0.)

R-2's "no partial effect is observable" is a statement about the table, and
it constrains every search from cycle *E*+1 onward. Cycle *E* is the one
window in which a search may still report anything about the pre-reset
table, abandoned operation included.

`rst` may be asserted again later (R-2). Each assertion has its own edge
*E* — its first edge that samples `rst` as 1 — and both rules above apply
to it unchanged: cycle *E* unspecified, zero from cycle *E*+1 on.

**R-6.** A power-on state is not specified and must not be relied on. The
environment asserts `rst` for at least one edge before the first
operation, and the module is only required to behave as specified from
that point on.

---

## 3. Write and delete

### 3.1 Acceptance

**W-1.** An operation is **accepted** at an edge at which `write_busy`
reads 0 (i.e. `write_busy` read 0 in the cycle ending at that edge) and
`write_enable` is 1. Call that edge **edge 0** of the operation.

**W-2.** `write_delete` selects which operation is accepted:

* `write_delete == 0` — **write**: `entry[write_addr] ← OCCUPIED(write_data)`.
* `write_delete == 1` — **delete**: `entry[write_addr] ← EMPTY`.

**W-3.** While `write_busy` reads 1, `write_enable` is **ignored**: no
operation is accepted, and the values on `write_addr`, `write_data` and
`write_delete` at such an edge have no effect of their own.

**W-4.** When `write_enable` is 0 at an edge, nothing is accepted at that
edge and the table does not change, whatever `write_addr`, `write_data`
and `write_delete` carry.

### 3.2 Duration and completion

**W-5.** After edge 0, the module signals completion through
`write_busy`. Define **m** as the smallest cycle number ≥ 0 in which
`write_busy` reads 0 — that is, the first cycle from cycle 0 onward in
which the module is no longer busy. Then **m ≤ 64**.

`write_busy` need not be 1 at all: an implementation that completes the
operation at edge 0 and never asserts `write_busy` has **m = 0**, which is
legal. Whether and for how long `write_busy` is asserted is otherwise an
implementation choice, and it may differ between a write and a delete. The
environment discovers m by polling `write_busy` from cycle 0 onward; it
must not assume a fixed value.

**W-6.** The effect of the operation on the table is fully visible to any
search whose application edge (§4) is edge **m+1** or later. In other
words: once `write_busy` has read 0 in a cycle, a query applied at the
next edge already sees the new table.

**W-7.** No second operation is accepted before edge m+1. In particular,
if the environment leaves `write_enable` at 1 through the whole operation,
the module may accept a *new* operation at edge m+1 (with whatever the
write inputs then carry) — so an environment that wants exactly one
operation must drive `write_enable` back to 0 before edge m+1.

### 3.3 Obligations on the environment

**W-8.** The environment shall hold `write_addr`, `write_data` and
`write_delete` **stable and unchanged from edge 0 through edge m+1
inclusive**. If they change inside that window, the resulting table is not
specified.

This is an obligation on the environment, not a licence for the module:
an implementation that latches all three at edge 0 and one that reads
them live throughout the operation are both conforming, precisely because
the environment guarantees they are the same. Both styles are exercised
only within the window above.

**W-9.** `write_addr` is always a valid row address, since every one of
the 32 encodings addresses a real row. There is no illegal address and no
error reporting.

### 3.4 Semantics of the two operations

**W-10.** *Write to an empty row.* The row becomes `OCCUPIED(write_data)`.

**W-11.** *Write to an occupied row (overwrite).* The row becomes
`OCCUPIED(write_data)`; its previous value is gone. Overwrite replaces —
a row holds one value, never a set of them. Writing the value a row
already holds leaves the table unchanged.

**W-12.** *Writing a value another row already holds* is legal and
creates a duplicate. Any number of rows, up to all 32, may hold the same
value at the same time; §4.3 specifies what a search then reports.

**W-13.** *Delete* clears `entry[write_addr]` to `EMPTY`. Delete is **by
address**: `write_data` is not part of a delete and is ignored. Deleting
a row does not require knowing what it held.

**W-14.** *Delete of a row that is already `EMPTY`* is legal and is a
no-op: the table is unchanged. It still occupies a full operation, i.e. it
still follows §3.2.

**W-15.** A write or a delete affects **only** `entry[write_addr]`. Every
other row keeps its state exactly.

---

## 4. Search

`compare_data` is searched unconditionally, every cycle. There is no
search enable, and a search never changes the table (§1).

### 4.1 Latency

**S-1.** Let edge *k* be an edge at which `compare_data` is stable; call
it the **application edge**. The four match outputs corresponding to that
query read their specified values in **cycle k** — the cycle that *begins*
at the application edge. The query crosses exactly one rising edge, edge
*k* itself, on its way to the outputs:

> **L = 1**, for every search, always — one rising edge of latency,
> equivalently one register stage between `compare_data` and the four
> match outputs.

Read operationally: present a query, let one rising edge pass, and the
answer is on the outputs for the whole cycle that edge started. An
environment that samples half a cycle after the application edge reads
that query's answer.

L is not a bound and not a range. A design in which the query applied at
edge *k* is answered only in cycle *k+1* — two register stages — does
**not** conform. Neither does one that answers with no edge at all, i.e.
combinationally, within the cycle *preceding* edge *k*; S-2 forbids that.

**S-2.** No input has a combinational path to any output. In particular,
changing `compare_data` inside a cycle must not change any of `match`,
`match_many`, `match_single`, `match_addr` within that same cycle — the
match outputs are registered and change only just after an edge.

`write_busy` is likewise registered: it changes only just after an edge,
and it does not respond combinationally to `write_enable`.

**S-3.** The match outputs are **held**, not pulsed. If `compare_data`
carries the same value *q* at each of the edges *k*, *k+1*, … *k+n*, and
the table does not change over that span, the four outputs read *q*'s
specified answer in every one of the cycles *k*, *k+1*, … *k+n*.

### 4.2 The answer

**S-4.** For the query *q* applied at edge *k*, and for the table as it
stands then (see §4.4 for the one case where "as it stands" needs care),
define for every row *i*:

```
many[i] = 1   if entry[i] is OCCUPIED(v) and v == q      (all 64 bits equal)
        = 0   otherwise, in particular if entry[i] is EMPTY
```

Then in cycle *k* (the cycle beginning at the application edge, S-1):

* **`match_many` = many** — bit *i* is the answer for row *i*.
* **`match` = |many** — 1 if at least one row holds *q*, else 0.

The comparison is bit-exact over all 64 bits. A query differing from a
stored value in a single bit — including bit 0 and including bit 63 — does
not match it.

### 4.3 Priority: `match_addr` and `match_single`

**S-5.** When `match` is 1, let *w* be the **lowest** row index with
`many[w] == 1`. Then in cycle *k*:

* **`match_addr` = w**
* **`match_single` = 1 << w** — one-hot, exactly one bit set, at *w*

So with a duplicate set {2, 22} the answer is `match_many` with bits 2 and
22 set, `match_single` with only bit 2 set, and `match_addr` = 2. Delete
row 2 and the same query then reports `match_addr` = 22. Lowest-address
priority applies over the full range, so row 0 wins against every other
row, and row 31 can win when it is the only occupied match.

**S-6.** When `match` is 0, **`match_addr` and `match_single` are not
specified**. An implementation may drive anything on them, and a consumer
must not read them unless `match` is 1. `match_many` and `match` are
still fully specified in that cycle (all-zeros and 0 respectively).

**S-7.** Consequences of S-4 and S-5 that hold in every cycle in which
`match` reads 1: `match_many[match_addr]` is 1; `match_single` has exactly
one bit set; `match_single == (1 << match_addr)`; and no bit of
`match_many` below `match_addr` is set.

### 4.4 Searching while an operation is in flight

Cycle numbering here is that of §3.2: edge 0 is the accepting edge of a
write or delete, and m is the first cycle from cycle 0 onward in which
`write_busy` reads 0. A query applied at edge *j* is answered in cycle *j*
throughout (S-1), so the two numberings line up.

**S-8.** For every row *other than* `write_addr`, the search rules of
§4.2 and §4.3 apply unchanged for **every** query applied during the
operation — application edges 0 … m, answered in cycles 0 … m — and at
every later edge. An in-flight write or delete may not disturb the
searchability of the rest of the table, not even for one cycle.

**S-9.** For the row `write_addr` itself, `many[write_addr]` is **not
specified** for queries applied at edges 0 … m: during its own operation
the target row may report either its old state, or its new state, or
neither. From edge m+1 onward it reports the new state (W-6). When m = 0
this freedom covers the single edge 0 only.

**S-10.** Because `match`, `match_addr` and `match_single` are derived
from the whole vector (S-4, S-5), they inherit S-9's freedom for exactly
those cycles: while an operation is in flight they are specified only to
the extent that the target row's bit does not affect them. A consumer
that needs a definite answer about the target row waits for
`write_busy` to read 0.

---

## 5. Summary of the numeric bounds

| quantity | value |
|---|---|
| rows | 32, addressed 0 … 31 |
| stored value width | 64 bits |
| search latency L | exactly 1 rising edge, always: a query stable at edge *k* is answered in cycle *k*, the cycle that begins at edge *k* |
| write or delete duration m | 0 … 64 cycles, implementation's choice, discovered by polling `write_busy` from cycle 0 |
| post-reset initialisation | 0 … 1024 cycles, `write_busy` high throughout |
| operations in flight at once | at most 1 |
| queries per cycle | 1, unconditionally |

---

## 6. Deliberately left free

The following are **not** part of the contract. Choosing any of them
differently from any other implementation is not a deviation:

* How rows are stored, and how the 32 comparisons are computed — flat
  registers, a memory array, per-slice decoding, anything.
* How many cycles a write takes, how many a delete takes, whether the two
  differ, and whether `write_busy` is asserted at all (within §3.2).
* How long initialisation takes, and whether any is needed (within R-4).
* `match_addr` and `match_single` while `match` is 0 (S-6).
* The target row's own match bit while its operation is in flight (S-9).
* The four match outputs in the single cycle that begins at a reset edge
  (R-5); `match` and `match_many` are specified from the next cycle on.
* All internal signal and instance names, the file layout, and the number
  of submodules.
* Any behaviour before the first assertion of `rst` (R-6).

Because L is fixed at 1 and every operation is bounded, the freedom above
is where the design work is: the shape of the 32×64 comparison network and
of the 32-way lowest-index selection determines how short a clock period
the design closes at, and how much area the comparison and the storage
cost.

---

## 7. Checking your work

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

