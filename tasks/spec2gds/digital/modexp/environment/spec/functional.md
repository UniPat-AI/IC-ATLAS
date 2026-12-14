# Montgomery product core — functional specification

The module and its ports are frozen in `/app/spec/interface.md`. This file says
what the module must **do**. Everything that grading checks is stated here as an
observable property of the fourteen ports of that interface — a value on a port
at a clock edge, or a cycle count between two edges. Nothing about the internal
structure of a submission is required, and nothing about it is checked.

Requirements are tagged `[Rnnn]`. A tagged sentence is a requirement; untagged
prose is explanation, a worked example, or a statement of something deliberately
left free.

The mathematics in §2 is the published radix-2 Montgomery multiplication, cited
to its source. That recurrence, exactly as written there, is the definition of
correctness: grading compares your result words against it and against nothing
else.

---

## 1. What the core computes

The core is a **word-serial radix-2 Montgomery product**. Given three
multi-word integers `A`, `B`, `M` and a length `L`, it computes one value `R` and
writes it back word by word.

It does **not** perform a modular exponentiation, a modular reduction to the
range `[0, M)`, or a residue conversion. It computes exactly the recurrence of
§2 and nothing else.

**[R010]** The core operates on operands of `L` 32-bit words, where `L` is the
value on `length`. The contract covers `1 ≤ L ≤ 16`. For `length` outside that
range — including `length = 0` and `length > 16` — behaviour is **unspecified**:
no requirement in this file applies, no value on any port is constrained, and
grading never presents such a value. A submission may treat an out-of-range
`length` any way it likes, including not terminating.

`L = 16` means a 512-bit modulus, which is the largest operand this contract
covers. A submission is free to size its internal storage for `L ≤ 16` and no
more.

---

## 2. The function, from the published algorithm

### 2.1 Integer value of an operand

Each operand is `L` words of 32 bits held at word addresses `0 … L-1` of its
memory. **Word 0 is the most significant word.**

**[R020]** The integer value of an operand is

```
X = sum over i = 0 .. L-1 of  word[i] * 2^(32*(L-1-i))
```

so `word[L-1]` holds bits 31…0 of `X` and `word[0]` holds bits `32L-1 … 32L-32`.
The same ordering applies to `A` (memory read through `opa_addr`/`opa_data`), to
`B` (`opb_addr`/`opb_data`), to `M` (`opm_addr`/`opm_data`) and to the result `R`
(written through `result_addr`/`result_data`/`result_we`).

There is no byte swapping anywhere: each 32-bit word is a plain unsigned integer
on the 32-bit port, bit 31 most significant.

### 2.2 The recurrence

Let `n = 32*L` be the operand width in bits, and let `A`, `B`, `M` be the integer
values of the three operands per [R020].

**[R021]** The result `R` is defined by

```
s := 0
for k := 0, 1, 2, ... , n-1:
    beta := bit k of B                       # bit 0 = least significant bit of B
    q    := (s + beta*A) mod 2
    s    := floor( ( (s + beta*A + q*M) mod 2^n ) / 2 )
R := s
```

`R` is `n` bits wide and is written back as `L` words per [R020].

Three properties of that definition are load-bearing and are checked:

* **`B` is consumed least-significant-bit first**, over exactly `n = 32L`
  iterations, one bit per iteration. Bit `k` of `B` lives in word
  `L-1-floor(k/32)` at bit position `k mod 32` of that word.
* **`q` is the parity of `s + beta*A`**, computed *before* either addition is
  applied. Since only bit 0 matters, `q = (bit 0 of s) XOR (beta AND bit 0 of A)`.
* **The partial sum is carried modulo `2^n`.** The carry out of the most
  significant word of each addition is discarded, and the right shift brings a
  **zero** into bit `n-1`. This makes `R` a total function of `(A, B, M, L)`:
  there is **no** precondition on the operands. Even `M`, `M = 0`, `M = 1`,
  `A ≥ M` and `B ≥ M` are all in scope and all have a defined result.

**[R022]** No final conditional subtraction is performed. `R` is the value of `s`
after the `n`-th iteration, whether or not it is less than `M`.

### 2.3 Where this comes from

The recurrence is Algorithm 14.36 (Montgomery multiplication) of

> A. Menezes, P. van Oorschot, S. Vanstone, *Handbook of Applied Cryptography*,
> CRC Press, 1996, §14.3.2,

specialised to radix `b = 2` and with step 3's final conditional subtraction
omitted. At radix 2 the algorithm's `m' = -M^(-1) mod b` is `1` for every odd
`M`, so its per-step quotient digit `u_i = ((a_0 + x_i*y_0) * m') mod b` reduces
to the parity `(s + beta*A) mod 2` written above.

The consequence worth knowing, though it is **not** what is checked: when `M` is
odd and both `A` and `B` are less than `M`, the algorithm's output before the
final subtraction is congruent to `A * B * 2^(-n)` modulo `M`. It may exceed `M`,
and — because [R021] truncates at `n` bits — it may also differ from that residue
outright. §7 shows a case where it does. **[R021] is the contract; the modular
identity is a remark.**

---

## 3. Reset

**[R030]** `reset_n` is active low. No later than the second rising edge
that samples `reset_n` low, the core must drive `ready = 0` and
`result_we = 0`, and keep both low while reset remains asserted.
Before that assertion window has elapsed their reset values are not
constrained. Either synchronous or asynchronous assertion is permitted.

**[R031]** After `reset_n` is held low across at least **two** rising clock
edges and then released, `ready` must read `1` within one rising clock edge of
the release, and the core must be idle: able to accept a request per §4, with no
operation in progress.

**[R032]** `reset_n` may be asserted at any time, including in the middle of an
operation. An operation interrupted by reset is **abandoned**: its result is not
required, any result words it had already written are not contractual, and it is
not counted as an operation for the cycle metric of §5. [R030] and [R031] apply
unchanged, and after the release the core must accept a new request and complete
it correctly.

Whether reset is applied synchronously or asynchronously is a submission's
choice, provided the reset state is reached inside the two-edge window of
[R031]: a reset pipelined through a multi-stage synchronizer is slower than that
and is not covered.

Nothing is required of the core before `reset_n` has been asserted low at least
once.

---

## 4. The handshake

`ready` is the only status signal. `calculate` is the only request signal.

**[R040]** `ready = 1` means the core is idle, except in the accepting cycle
([R044]). `ready = 0` means an operation is in progress.

**[R041]** A rising clock edge at which `calculate` is high **and** `ready` is
high is an **accepting edge**: it starts exactly one Montgomery product. That
product's operands are the memory contents described in §5 and its length is the
value of `length`. Grading holds `calculate` high for one clock period only.

**[R042]** `calculate` sampled high at a rising edge while `ready` is low has no
required effect. Grading never does this.

**[R043]** From the accepting edge until `ready` next reads `1`, `length` is held
unchanged and no word of any operand memory is changed. A submission may rely on
both.

**[R044]** `ready` is **free in the accepting cycle, and only there**; [R063]
bars a result write in that cycle. `ready` may be cleared at the accepting edge
or at the next rising edge; from the second falling edge onward [R045] governs it.

**[R045]** From then on, `ready` returning to `1` *is* the completion claim. The
first falling clock edge at which `ready` reads `1`, counting from the second
falling edge after the accepting edge, is the **completion point**, and at that
point every one of the `L` result words required by §6 must already have been
written. So `ready` must not read `1` at any falling edge from the second one
onward until the result is complete — not as a separate prohibition, but because
grading reads the result there.

**[R046]** An operation must complete. `ready` must read `1` again within
**1 800 000** clock cycles of the accepting edge.

[R046] sets no minimum; it is a does-not-terminate detector, not a performance
target. A lower bound does exist, from elsewhere: [R063] bars a result write in
the accepting cycle and [R045] reads the result at the second falling edge, so no
operation completes in under two cycles.

**[R047]** After `ready` returns to `1` the core must be able to accept a new
accepting edge at the **very next** rising edge; back-to-back operations with no
idle cycle between them are part of grading. Furthermore an operation's cycle
count must depend only on `(A, B, M, L)` and not on history: the same operands
must take the same number of cycles whether the operation follows an idle period
or immediately follows another operation. A pipeline with a one-off warm-up cost,
or a cache of a previous result, is therefore not conforming.

---

## 5. Length, the operand memories, and cycle accounting

### 5.1 The read interface

The three operand memories are outside the core. The core drives an address and
receives the addressed word one cycle later, unconditionally
(`/app/spec/interface.md` §5).

**[R050]** The core must obtain `A`, `B` and `M` only through `opa_addr`,
`opb_addr` and `opm_addr` and the corresponding data ports, and must tolerate the
one-cycle read latency: the word on `opX_data` in a cycle is the word at the
address `opX_addr` carried in the previous cycle. There is no read enable and no
way to stall the environment.

**[R051]** Only word addresses `0 … L-1` of each operand memory hold operand
data. The result must not depend on what any operand memory returns for an
address `≥ L`. A submission **may** drive an address `≥ L`, but it must not
let the returned word affect `R`.

Grading fills every word at address `≥ L` of all three operand memories with a
per-case pattern that changes from case to case, so a design that lets those
words reach the result fails rather than passes by luck.

### 5.2 What an operation is, for the cycle metric

**[R052]** An **operation** is one Montgomery product: an accepting edge per
[R041], through `ready` reading `1` again per [R045]. Its cycle count is

```
L_op = (cycle index at the completion sampling point) - (cycle index just after the accepting edge)
```

counted in rising clock edges. An operation abandoned by reset per [R032] is not
an operation for this purpose and is not counted.

The average cycles per operation is the sum of `L_op` over the graded operations
divided by their number. This measures Montgomery products, not complete modular
exponentiation. For each operand width `b = 32 * length`, the report also gives
`L(b) = effcp_ns * total_product_cycles(b) / product_count(b)` in ns.
The scored `perf_ns` is the operation-count-weighted average of `L(b)` over the
fixed suite, equivalently `effcp_ns * total_op_cycles / op_count`. Back-to-back
products and completed products after reset retain their original weights;
reset-aborted work is excluded as above. The operand-width distribution and
memory timing remain fixed. Die area and fixed-workload energy participate in
the quality formula stated in the task instruction.

---

## 6. Writing the result

The result memory is outside the core. The core writes it one word at a time.

**[R060]** When `result_we` is high at a rising clock edge, the environment
stores `result_data` into the result memory at word address `result_addr`. When
`result_we` is low, `result_data` and `result_addr` are ignored.

**[R061]** By the completion point of [R045], word `i` of the result memory must
hold word `i` of `R` per [R020] and [R021], for every `i` in `0 … L-1`.

**[R062]** No word at address `≥ L` of the result memory may be written during an
operation. `result_addr` must be less than `length` at every rising edge at which
`result_we` is high.

**[R063]** `result_we` must be low at every rising edge at which `ready` is high,
and throughout the accepting cycle, including the rising edge that ends it. In
particular it must be low while idle and after completion. During reset,
the assertion window and holding requirement of [R030] apply instead.

A word may be written more than once during an operation; only the value present
at the completion point of [R045] is contractual. The order in which the `L`
words are written is free.

---

## 7. Worked examples

Every number below follows from §2 alone.

### 7.1 `L = 1`, `A = 9`, `B = 7`, `M = 0x13`

`n = 32`. `B = 7 = 0b111`, so `beta` is 1 for `k = 0, 1, 2` and 0 afterwards.
The first six steps and the last:

| k | beta | q | s after the step |
|---|---|---|---|
| 0 | 1 | 1 | `0x0000000e` |
| 1 | 1 | 1 | `0x00000015` |
| 2 | 1 | 0 | `0x0000000f` |
| 3 | 0 | 1 | `0x00000011` |
| 4 | 0 | 1 | `0x00000012` |
| 5 | 0 | 0 | `0x00000009` |
| … | | | |
| 31 | 0 | 0 | `0x00000001` |

`R = 0x00000001`, written as one word to result address 0.

Step `k = 0` in full: `s = 0`, `beta = 1`, so `q = (0 + 9) mod 2 = 1`; then
`s := floor((0 + 9 + 0x13) / 2) = floor(28/2) = 14 = 0x0e`.

Here `M = 0x13` is odd and both operands are below it, so the remark of §2.3
applies and `1` is indeed `9 * 7 * 2^(-32) mod 0x13`.

### 7.2 `L = 3`, `A = 1`, `B = 0x4000`, `M = 2^89 - 1`

The operand words, most significant first:

```
A: word0 = 0x00000000  word1 = 0x00000000  word2 = 0x00000001
B: word0 = 0x00000000  word1 = 0x00000000  word2 = 0x00004000
M: word0 = 0x01ffffff  word1 = 0xffffffff  word2 = 0xffffffff
R: word0 = 0x00000000  word1 = 0x00000000  word2 = 0x00000080
```

`n = 96`. `B` has a single set bit, at `k = 14`, which lives in word 2 at bit 14
— note that a single-bit `B` still takes all 96 iterations, because the shift
happens on every one of them. `R = 0x80 = 1 * 2^14 * 2^(-96) mod (2^89 - 1)`.

This example is also the word-order check: if word 0 were treated as the least
significant word, `M` would be read as `2^96 - 2^89 + …` and `R` would not be
`0x80`.

### 7.3 A case where truncation matters

`L = 1`, `A = 0x11112222`, `B = 0x33334444`, `M = 0xc0ffee01`.

`M` is odd and both operands are smaller than it, so `A * B * 2^(-32) mod M` is
defined and equals `0x519c880a` — which is **not** the required answer. The
recurrence of [R021] reaches values above `2^32` for this modulus — at 8 of its
32 steps — and drops the carry out of bit 31 each time. The required answer is

```
R = 0x0c8c43ba
```

Two ways of getting `0x519c880a` here instead, both wrong: widening the
accumulator to `n+2` bits and keeping the carry, and computing
`A * B * 2^(-32) mod M` directly. A final conditional subtraction is wrong too —
[R022] forbids it — but it does not change *this* example, where `R < M`; it
changes operations whose required `R` is not below `M`. Both carry truncation
and the prohibition on final subtraction are required for every legal input.

---

## 8. What is being optimised

A design must pass all functional and physical qualification checks. Its
quality then combines three measured quantities:

* **Completed-operation latency**, `perf_ns = effcp_ns * total_op_cycles /
  op_count`, using the operation cycle accounting in [R052]. Each completed
  product has equal weight, regardless of operand length.
* **Die area**, `die_area_um2`, including whitespace in the routed die box.
* **Fixed-workload energy**, `benchmark_energy_nj`, measured average power
  in mW times the complete activity window in ns, divided by 1000.

For a qualified design, the final quality is
`Q = (A_reference / A) * (T_reference / T) * (E_reference / E)`.
Energy uses fixed-clock, zero-delay gate simulation with routed parasitics.
It is not a glitch-inclusive estimate or energy at the achieved timing limit.

Lower values improve quality, subject to every functional, timing, physical,
and supply-integrity requirement. Internal architecture remains free within
those requirements; [R021] specifies the arithmetic result, not a physical
implementation. The task instruction defines the separate OTQ history score.

---

## 9. Deliberately left free

Each item below is a freedom, not an omission: inside the bounds each item
states, either choice is conforming.

1. **`ready` in the accepting cycle** ([R044]). A submission may clear it at
   the accepting edge or at the next rising edge,
   with `result_we` low across that cycle either way ([R063]). The cycle *after*
   it is **not** free: the second falling edge lies inside it, and [R045] reads
   the result at the first falling edge where `ready` is high — it must read `0`.
2. **The address buses whenever their value does not matter.** `opa_addr`,
   `opb_addr` and `opm_addr` are unconstrained while `ready` is high, and
   unconstrained in value during an operation as long as [R051] holds. Any
   address may be presented at any time, including addresses `≥ L` and including
   `0xff`; the environment always answers and never faults.
3. **`result_data` and `result_addr` while `result_we` is low.** Both are ignored
   ([R060]); they may hold, toggle or go to `x`-free garbage.
4. **How many times, and in what order, the `L` result words are written.** Only
   the values at the completion point are contractual ([R061]).
5. **The cycle count of an operation**, between the two-cycle floor of §4 and
   [R046]. Inside that band it is priced rather than constrained — see §8.
6. **Whether reset is synchronous or asynchronous** — inside the two-edge window
   of [R031] — and what the internal state is during reset, given [R030]–[R032].
7. **The effect of `calculate` while `ready` is low** ([R042]).
8. **Everything about a `length` outside `1 … 16`** ([R010]), in both directions:
   nothing is required and nothing is prohibited.
9. **All internal structure**: the number and width of adders and shifters, how
   the partial sum is stored, how many operand reads happen per bit of `B`, the
   number of control states, the module hierarchy, and whether the design uses
   one flat module or several. None of it appears on the fourteen ports.

---

## 10. Summary of the numeric quantities

| Quantity | Value |
|---|---|
| Word width | 32 bits |
| Operand length range covered | `1 ≤ L ≤ 16` words, i.e. 32 to 512 bits [R010] |
| Address width, all four memories | 8 bits |
| Operand read latency | exactly 1 cycle, not stallable [R050] |
| Bit-steps per operation | `n = 32*L` [R021] |
| Partial-sum modulus | `2^n`, carry discarded, zero shifted in [R021] |
| Final conditional subtraction | none [R022] |
| Word 0 of every operand and of the result | most significant word [R020] |
| `B` consumption order | least significant bit first [R021] |
| Reset polarity | active low, held across at least 2 rising edges [R031] |
| First falling edge at which `ready = 1` is read as completion | the second one after the accepting edge [R045] |
| Completion bound | 1 800 000 cycles per operation [R046] |

---

## 11. Checking your work

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

