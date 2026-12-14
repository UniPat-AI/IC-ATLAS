# Functional specification — `wb_adapter`

A Wishbone B4 bridge. It presents a Wishbone slave interface (`wbm_*`) to an
upstream bus master, presents a Wishbone master interface (`wbs_*`) to a
downstream bus slave, and passes transfers between them through one register
stage in each direction. The port list and the parameter list are frozen in
`/app/spec/interface.md`.

The module comes from a family of width-adapting bridges: the parameters exist so
the same source can bridge buses whose data widths differ by an integer multiple.
This specification covers exactly one configuration — the default one, where both
data buses are 32 bits and both select buses are 4 bits. At that setting no width
conversion happens and the module is a registered pass-through. **Nothing below
requires any width-conversion behaviour, and nothing outside the module changes
the parameters.** Behaviour at unequal settings is out of scope; do not implement
it, and do not let a guess about it change what you do at the default setting.

Everything in this document is stated at the ports, on clock edges. Nothing here
constrains how you build the inside.

---

## 1. Conventions

* `clk` is the only clock. Every input is sampled at its rising edge and every
  output changes only at its rising edge.
* "Cycle N" means the interval between rising edge N and rising edge N+1. An
  output "in cycle N" is the value driven by rising edge N and held for the whole
  cycle. An input "in cycle N" is the value present at rising edge N.
* Byte order on both data buses is little-endian: bits `8i+7 : 8i` of a data bus
  are byte `i`, and `sel[i]` is the byte select for byte `i`. This is the same
  correspondence on `wbm_dat_i`, `wbm_dat_o`, `wbs_dat_i`, and `wbs_dat_o`.
* A **master request** is present in cycle N when `wbm_cyc_i` and `wbm_stb_i` are
  both 1 in cycle N. The request payload is `wbm_adr_i`, `wbm_dat_i`,
  `wbm_we_i`, and `wbm_sel_i` in that same cycle.
* A **slave request** is outstanding while `wbs_cyc_o` and `wbs_stb_o` are both 1.
  Its payload is `wbs_adr_o`, `wbs_dat_o`, `wbs_we_o`, and `wbs_sel_o`.
* `wbm_ack_o`, `wbm_err_o`, and `wbm_rty_o` are the three **master-side
  terminating signals**. `wbs_ack_i`, `wbs_err_i`, and `wbs_rty_i` are the three
  **slave-side terminating signals**.

## 2. Bus protocol assumed of the two peers

These are Wishbone B4 rules that the peers obey. They are preconditions, not
things you check or enforce.

1. The upstream master asserts `wbm_cyc_i` for the whole duration of a bus cycle
   and asserts `wbm_stb_i` inside it. `wbm_stb_i` is never asserted while
   `wbm_cyc_i` is low.
2. Once it asserts `wbm_stb_i`, the master holds `wbm_adr_i`, `wbm_dat_i`,
   `wbm_we_i`, `wbm_sel_i`, `wbm_cyc_i`, and `wbm_stb_i` unchanged until it
   observes one of the master-side terminating signals asserted. Call the cycle
   in which it observes that signal the **termination cycle**.

   R-F4 is an explicit robustness exception for the four payload inputs:
   after the request has been captured, changes to address, data, write enable,
   or byte select must not affect the outstanding slave request. The control
   rules for CYC and STB still apply. Tests may exercise this exception.

   In the termination cycle `wbm_stb_i` may still read 1: a master that registers
   its own control outputs cannot retire the strobe any earlier than the end of
   the cycle in which the response reaches it. It may equally read 0, if the
   master retires the strobe within that cycle. **Both masters are legal and both
   are presented to this module**, so nothing may depend on which one is driving.
   `wbm_cyc_i` in the termination cycle may likewise be 1 or 0 — the master is
   free to end the bus cycle there.

   What no master does is hold `wbm_stb_i` asserted *beyond* the termination
   cycle. It deasserts `wbm_stb_i` for at least one whole cycle before asserting
   it again, so between two transfers there is always at least one cycle in which
   `wbm_stb_i` is 0. From then on, `wbm_stb_i` = 1 means a new transfer with its
   own payload, to be treated like any other. Across the gap the master may keep
   `wbm_cyc_i` asserted and present that further transfer, or deassert
   `wbm_cyc_i` to end the bus cycle.
3. The downstream slave asserts at most one of `wbs_ack_i`, `wbs_err_i`,
   `wbs_rty_i` at a time, for exactly one cycle, and only in response to an
   outstanding slave request. It may take any number of cycles to do so. For a
   read it presents `wbs_dat_i` in the same cycle in which it asserts
   `wbs_ack_i`; `wbs_dat_i` is not required to hold any particular value in any
   other cycle.
4. `wbs_ack_i`, `wbs_err_i`, and `wbs_rty_i` all terminate the slave transfer.
   `ACK` means it completed, `ERR` means it failed, `RTY` means the slave could
   not take it now and the same transfer should be presented again later.

## 3. Reset

`rst` is **active high** and **synchronous to `clk`**: it takes effect at a
rising edge of `clk`, and it is only sampled at rising edges. There is no
asynchronous reset and no second reset input.

`rst` is asserted for at least one cycle before the first transfer, so the module
never has to serve a transfer out of an unknown power-up state. After that it may
be asserted again at any time, for one cycle or for many, including while a
transfer is in flight. One cycle of assertion is enough: a single rising edge with
`rst` = 1 must fully establish the state below.

**State required after reset.** In every cycle in which `rst` was 1 at the
preceding rising edge, and in every cycle after that until new stimulus arrives:

| Output | Required value |
|---|---|
| `wbm_ack_o` | 0 |
| `wbm_err_o` | 0 |
| `wbm_rty_o` | 0 |
| `wbs_stb_o` | 0 |
| `wbs_cyc_o` | 0 |

`wbm_dat_o`, `wbs_adr_o`, `wbs_dat_o`, `wbs_we_o`, and `wbs_sel_o` are **not**
constrained by reset. They may hold anything, including an unknown value, until
the rules in §4 and §5 first require them to carry something. Do not rely on them
being zero and do not spend logic forcing them to zero.

**Reset during a transfer.** If `rst` is asserted while a slave request is
outstanding, that request is abandoned: `wbs_stb_o` and `wbs_cyc_o` go to 0 as
above, and no master-side terminating signal is ever asserted for the abandoned
transfer. Whatever the downstream slave does afterwards is that slave's business.

**First legal transaction after reset.** As soon as `rst` is 0 at a rising edge,
the module is ready. A master request present in the first cycle in which `rst` is
0 must be accepted and must be served by the ordinary rules of §4 with no extra
delay, no warm-up cycles, and no requirement that the bus first go idle. In
particular the master request may be present in the very same cycle in which
`rst` is 0 for the first time.

## 4. Forward path: master request to slave request

**R-F1 (one cycle).** If a master request is present in cycle N, no slave request
is outstanding in cycle N, and the module is not asserting any of its three
master-side terminating signals in cycle N, then in cycle N+1:

* `wbs_stb_o` = 1 and `wbs_cyc_o` = 1
* `wbs_adr_o` = the `wbm_adr_i` of cycle N, all `ADDR_WIDTH` bits, unmodified
* `wbs_dat_o` = the `wbm_dat_i` of cycle N, unmodified
* `wbs_we_o` = the `wbm_we_i` of cycle N
* `wbs_sel_o` = the `wbm_sel_i` of cycle N, all `WBM_SELECT_WIDTH` bits,
  unmodified

Exactly one cycle. Not zero — `wbs_stb_o` must still be 0 in cycle N. Not two or
more, whatever the state of the two buses. This one-cycle register stage in the
forward direction is a required property of the module, not an implementation
choice: the module exists to break a long route between two bus segments, and a
bridge that forwards combinationally does not do that.

The third precondition is the carve-out for the strobe tail. In the termination
cycle of a transfer the module is asserting a master-side terminating signal and
no slave request is outstanding, yet a master request may still be present there
because §2 rule 2 lets the master keep `wbm_stb_i` asserted for that one cycle.
That request is the tail of the transfer just completed, not a new one; R-F6 says
what must happen instead of forwarding it.

**R-F2 (address bits are not decoded).** `wbs_adr_o` carries every bit of
`wbm_adr_i` through unchanged, including the two least significant bits. Do not
mask, align, shift, or otherwise reinterpret the address. At this bus width a
Wishbone slave ignores the low address bits itself; that is the slave's
behaviour, not this module's.

**R-F3 (all select patterns pass through).** `wbs_sel_o` carries every bit of
`wbm_sel_i` through unchanged. All 16 patterns of `wbm_sel_i` are legal requests
that must be forwarded, `4'b0000` included. A request with no byte selected is
not an error and must not be turned into one.

**R-F4 (payload holds for the whole outstanding request).** While a slave request
is outstanding — from the cycle in which `wbs_stb_o` first goes to 1 up to and
including the cycle in which a slave-side terminating signal is asserted —
`wbs_adr_o`, `wbs_dat_o`, `wbs_we_o`, `wbs_sel_o`, `wbs_stb_o`, and `wbs_cyc_o`
all hold the values R-F1 gave them. They hold even if `wbm_adr_i`, `wbm_dat_i`,
`wbm_we_i`, or `wbm_sel_i` change in the meantime. The peers will not change them
(§2 rule 2), but the holding must not depend on that.

**R-F5 (`wbs_cyc_o` tracks `wbm_cyc_i`).** For every cycle N:

* if a slave request is outstanding in cycle N, then `wbs_cyc_o` = 1 in cycle N+1;
* otherwise `wbs_cyc_o` in cycle N+1 equals `wbm_cyc_i` in cycle N.

The two clauses cover every cycle, so `wbs_cyc_o` is determined in all of them.
The first clause includes the cycle in which the downstream slave terminates the
transfer, so `wbs_cyc_o` is still 1 in the next cycle — the cycle in which the
module reports the termination to the master — whatever `wbm_cyc_i` did
meanwhile; that is the same hold R-F4 applies to the rest of the payload. Two
consequences of the second clause: a master that keeps `wbm_cyc_i` asserted
across several transfers sees `wbs_cyc_o` stay asserted across them without
dropping in between, and a master that deasserts `wbm_cyc_i` sees `wbs_cyc_o`
deassert exactly one cycle later, never in the same cycle. Like every output,
`wbs_cyc_o` changes only at a rising edge of `clk` (§1): it is a registered
value, not a combinational function of the current `wbm_cyc_i`.

**R-F6 (one slave transfer per master transfer).** Each master transfer produces
exactly one assertion of `wbs_stb_o`, that is, one rising edge on `wbs_stb_o` and
one contiguous interval at 1. It must not produce two. Two cycles need care:

* In the termination cycle itself `wbs_stb_o` is already 0 (R-B4): in any cycle in
  which the module is asserting a master-side terminating signal, `wbs_stb_o` is 0.
* In the cycle *after* the termination cycle `wbs_stb_o` must be 0 as well, even
  though a master request may have been present in the termination cycle. §2
  rule 2 permits the master to hold `wbm_stb_i` through that cycle, so a module
  that just forwards `wbm_stb_i` one cycle late would raise a second, unwanted
  strobe at the downstream slave for a transfer that has already completed. This
  is the case the third precondition of R-F1 carves out.

Once `wbm_stb_i` has been 0 for a cycle, the next assertion is a new transfer and
R-F1 applies to it in the ordinary way — one cycle, no warm-up. The module does
not need to count or remember transfers to satisfy this; it only has to not treat
the termination cycle's request as a launch.

**R-F7 (idle is quiet).** If no master request is present in cycle N and no slave
request is outstanding, then `wbs_stb_o` = 0 in cycle N+1, and `wbm_ack_o`,
`wbm_err_o`, `wbm_rty_o` are all 0 in cycle N+1.

## 5. Backward path: slave response to master response

**R-B1 (one cycle).** If a slave request is outstanding in cycle M and the
downstream slave asserts one of the slave-side terminating signals in cycle M,
then in cycle M+1:

* `wbm_ack_o` = the `wbs_ack_i` of cycle M
* `wbm_err_o` = the `wbs_err_i` of cycle M
* `wbm_rty_o` = the `wbs_rty_i` of cycle M
* If `wbs_ack_i` is 1 in cycle M, `wbm_dat_o` = the `wbs_dat_i` of
  cycle M, unmodified. For ERR or RTY, data is unconstrained (R-B5).

Exactly one cycle, same as R-F1 and for the same reason: not zero, not more than
one.

**R-B2 (terminating signals are relayed, not reinterpreted).** `ERR` is reported
to the master as `ERR` and `RTY` is reported as `RTY`. A slave error must not
become a master acknowledge, a retry must not become an error, and none of the
three may be substituted for another or suppressed. The module never originates a
terminating signal of its own; every master-side terminating signal it asserts is
a relay of one the downstream slave asserted.

**R-B3 (one cycle wide).** Each master-side terminating signal is asserted for
exactly one cycle per transfer. In cycle M+2 all three are 0 again, unless a
further transfer has independently reached its own termination.

**R-B4 (request teardown).** In cycle M+1, the same cycle in which the master-side
terminating signal is asserted, `wbs_stb_o` returns to 0 and `wbs_we_o` is driven
to 0. `wbs_cyc_o` is still 1 in cycle M+1 — that is R-F5's first clause applied
with N = M, cycle M being the last cycle in which the request was outstanding.
From cycle M+2 on, `wbs_cyc_o` again follows `wbm_cyc_i` one cycle late: `wbs_cyc_o`
in cycle M+2 is `wbm_cyc_i` in cycle M+1.

**R-B5 (`wbm_dat_o` validity).** `wbm_dat_o` is required to carry the slave read
data only in the cycle in which `wbm_ack_o` is asserted. In every other cycle its
value is unconstrained — including after an `ERR` or `RTY` termination, where no
read data exists. Nothing may depend on `wbm_dat_o` outside the acknowledge
cycle, so you need not clear it, hold it, or initialise it.

**R-B6 (retry is repeatable).** A transfer that terminated with `wbm_rty_o` leaves
the module in the same condition as one that terminated with `wbm_ack_o`: the
identical request, presented again, must be forwarded again by §4 and must
succeed if the downstream slave then acknowledges it. Nothing about the retried
transfer is remembered.

## 6. Latency

The two register stages of R-F1 and R-B1 give a fixed, measurable round trip.
Define, for one master transfer:

* `t_launch` = the cycle in which the master first drives `wbm_cyc_i` and
  `wbm_stb_i` high for that transfer
* `t_term` = the cycle in which the master observes one of the master-side
  terminating signals asserted
* `L = t_term - t_launch + 1`, counted inclusively at both ends

Let `W` be the number of extra wait states the downstream slave inserts: `W = 0`
means the slave asserts its terminating signal in the cycle right after the one
in which it first observes `wbs_cyc_o & wbs_stb_o`.

**R-L1.** `L = 4 + W`, exactly, for every value of `W`, for reads and writes
alike, and for `ACK`, `ERR`, and `RTY` alike. The four cycles are the launch cycle
itself, one for R-F1, one for the slave's own turnaround at `W = 0`, and one for
R-B1.

`L` is a property of this contract, so it is the same for every design that meets
the contract. `L` is not something to optimise; it is fixed at 4 + W. What differs
between designs is the shortest clock period the layout can run at and the area it
occupies.

## 7. Worked timing example

One write, slave inserting `W = 1` wait state. This master retires `wbm_stb_i`
inside the termination cycle and ends the bus cycle one cycle later. Cycle numbers
are relative; `X` means unconstrained.

| cycle | `wbm_cyc_i` `wbm_stb_i` | `wbm_we_i` | `wbs_cyc_o` `wbs_stb_o` | `wbs_we_o` | `wbs_ack_i` | `wbm_ack_o` |
|---|---|---|---|---|---|---|
| 0 | 1 1 | 1 | 0 0 | X | 0 | 0 |
| 1 | 1 1 | 1 | 1 1 | 1 | 0 | 0 |
| 2 | 1 1 | 1 | 1 1 | 1 | 0 | 0 |
| 3 | 1 1 | 1 | 1 1 | 1 | 1 | 0 |
| 4 | 1 0 | 0 | 1 0 | 0 | 0 | 1 |
| 5 | 0 0 | 0 | 1 0 | X | 0 | 0 |
| 6 | 0 0 | 0 | 0 0 | X | 0 | 0 |

`t_launch = 0`, `t_term = 4`, `L = 5 = 4 + 1`. In cycle 1 the request payload
appears at the slave port (R-F1). In cycle 2 the slave is inserting its wait
state. In cycle 3 the slave asserts `wbs_ack_i`. In cycle 4 — the termination
cycle — the module asserts `wbm_ack_o` and drops `wbs_stb_o` and `wbs_we_o`
(R-B1, R-B4). Note that `wbm_stb_i` is still 1 in cycle 3, the same cycle in
which the slave responds, and that nothing may relaunch from it: in cycle 3 a
slave request is still outstanding, so R-F1's second precondition blocks it. In
cycle 4 the module is asserting `wbm_ack_o`, so the third precondition blocks it —
which is the case R-F6 exists for, and the case a master that holds the strobe
into cycle 4 actually presents.

Follow `wbs_cyc_o` through the last three rows, since it is one cycle behind
throughout. It is 1 in cycle 4 because a slave request was outstanding in cycle 3
(R-F5, first clause). It is still 1 in cycle 5 because in cycle 4 no request was
outstanding and `wbm_cyc_i` was 1 (second clause). It drops in cycle 6 because
`wbm_cyc_i` was 0 in cycle 5 — one cycle after the master ended its bus cycle,
not in the same cycle.

A master that instead holds `wbm_stb_i` through cycle 4 and retires it in cycle 5
is equally legal (§2 rule 2). Everything above is unchanged for it except the
`wbm_stb_i` column, and in particular `wbs_stb_o` stays 0 in cycle 5: the trailing
strobe is not a new request (R-F6, second bullet).

## 8. What is not specified

Read these as freedoms, not as gaps to fill by guessing.

* Any parameter setting other than the default. The module is elaborated at its
  defaults and only the default configuration is required to work.
* `wbm_dat_o` outside the acknowledge cycle (R-B5).
* `wbs_adr_o`, `wbs_dat_o`, `wbs_we_o`, `wbs_sel_o` when no slave request is
  outstanding, except for the `wbs_we_o` = 0 requirement of R-B4.
* All five of those outputs after reset and before the first request (§3).
* `wbm_stb_i` asserted while `wbm_cyc_i` is low. §2 rule 1 rules it out, so
  nothing is required of the module in that case and nothing will present it.
* The two peers asserting more than one terminating signal at once, or asserting
  one with no request outstanding. §2 rules 3 and 4 rule these out.
* Everything internal: how you register, encode, or share logic; how many levels
  of gating you use; how the enables are built. Only §§3–6 at the ports.

## 9. Checking your work

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

