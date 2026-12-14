# `prince` — Functional Specification

The module boundary and register map are frozen in `/app/spec/interface.md`.
This file specifies the observable behaviour behind that boundary: the reset
contract, the bus transaction and timing contract, and the cipher the design
computes. Requirement tags `[Rnnn]` are unique across both files.

This is a behavioural contract. It says what must be observable at the ports; it
does not say how to build it. How many cycles you take, how much of the cipher
you unroll, how you store the key, whether you share one round of logic or
instantiate twelve, are all yours to decide within the bounds stated in §3.

---

## 1. Overview

The design is a memory-mapped implementation of the **PRINCE** block cipher: a
64-bit block, a 128-bit key, and both encryption and decryption. A host writes
the key, the input block and a direction bit over the bus, starts one operation,
polls a ready flag, and reads the 64-bit result back.

**[R060]** The block size is 64 bits and the key size is 128 bits. The cipher is
a permutation of the 64-bit block space for each key: for every key, decryption
is the exact inverse of encryption.

The cipher itself is fully defined in §4, so you do not need any external
document to implement it.

---

## 2. Reset and state

**[R030]** `reset_n` is **active low** and **asynchronous**. Assertion
(`reset_n` = 0) takes effect without waiting for a clock edge, and does not
require `clk` to be running. Deassertion is what returns the design to service.

**[R031]** `reset_n` may be asserted for as little as one clock period and must
be honoured. The design must be fully in its reset state, as described in
[R032], by the first rising edge of `clk` after `reset_n` is deasserted.

**[R032]** After `reset_n` is deasserted, and from the first cycle in which a
read can be issued, the following are observable:

| Read | Value |
|------|-------|
| `0x09` STATUS  | `32'h00000001` — `ready` is **1** |
| `0x30` RESULT0 | `32'h00000000` |
| `0x31` RESULT1 | `32'h00000000` |
| `0x00` NAME0   | `32'h7072696e` |
| `0x01` NAME1   | `32'h63652020` |
| `0x02` VERSION | `32'h302e3130` |

and the following internal state is set:

- all four key words are 0, so `key[127:0]` = 0;
- both block words are 0, so `block[63:0]` = 0;
- `encdec` is **0**, i.e. the direction selected after reset is **decryption**.

`ready` = 1 out of reset is the important one: the design comes up idle and
immediately able to accept a write, not busy and not requiring a warm-up
sequence.

**[R033]** The first legal transaction after reset is any bus cycle at all: a
read of any address, or a write to any writable address. No initialisation
sequence, no unlock register and no dummy cycle is required before the first
real access. Concretely, the shortest legal path from reset to a result is

1. deassert `reset_n`;
2. write KEY0..KEY3, CONFIG and BLOCK0..BLOCK1 in any order, one write per
   cycle, with `ready` reading 1 throughout (it is, since nothing has started);
3. write `0x08` with bit 0 set;
4. poll `0x09` until bit 0 reads 1;
5. read `0x30` and `0x31`.

**[R034]** Asserting `reset_n` while an operation is in progress aborts it. After
deassertion the design is in the state described by [R032] — in particular
`ready` reads 1 and RESULT reads 0, not the partial result of the aborted
operation. The next operation started after such an abort must produce the
correct result for whatever key/block/direction are then written; an aborted
operation leaves nothing behind that can corrupt a later one.

**[R035]** No behaviour is required before `reset_n` has been asserted at least
once. The design may come out of power-up in any state; the host is required to
assert `reset_n` first.

### 2.1 State retention

**[R036]** The key registers, the block registers and `encdec` are **sticky**.
They hold their values until the next accepted write to them or until reset.
Starting an operation does not clear them, and completing an operation does not
clear them. It is therefore legal — and the testbench does this — to write the
key once and run many operations, or to change only BLOCK between operations, or
to change only `encdec` and re-run on the same block.

**[R037]** RESULT holds the result of the most recently completed operation, and
keeps holding it, for as long as `ready` reads 1. It may be read any number of
times, in either word order, with any number of idle or unrelated bus cycles in
between, and it reads the same value every time.

**[R038]** While an operation is in progress (that is, in any cycle in which
`ready` reads 0), the value read from RESULT0 and RESULT1 is **not specified**.
It may be the previous result, the new input block, an intermediate value, or
anything else. Reading RESULT during an operation is not an error, the value
just carries no guarantee. The testbench never checks RESULT while `ready` reads
0. A host reads RESULT only after observing `ready` = 1.

**[R039]** While the design is idle (`ready` reading 1) and no write is
presented, nothing drifts: STATUS keeps reading `32'h00000001` and RESULT keeps
reading the last completed result, for arbitrarily many cycles.

---

## 3. Bus transactions and timing

### 3.1 Write acceptance

**[R040]** A write cycle is **accepted** in a cycle in which a read of STATUS in
that same cycle would return `ready` = 1, and has **no effect whatsoever** in a
cycle in which it would return `ready` = 0. A write presented while an operation
is in progress does not change the register it addresses, does not disturb the
operation in flight, is not queued for later, and produces no error. It is
simply dropped.

This one rule covers everything: the accept condition and the flag the host
polls are the same bit in the same cycle. There is no separate handshake and no
second busy indication.

**[R041]** *Deliberately unconstrained:* cycle 0, the cycle immediately
after the rising edge that accepts the start write. A write presented in that cycle — the cycle
immediately following the rising edge that took the start write — may be taken
or dropped depending on how quickly your `ready` falls, and the contract does
not fix which. The testbench does not probe that cycle and neither should a
host: after issuing a start write, a host must observe `ready` = 1 again before
presenting another write. Everything from the *next* cycle onwards is
constrained by [R040] and is checked.

### 3.2 Starting an operation

**[R042]** An operation starts on an accepted write to `0x08` with
`write_data[0]` = 1 ([R014]). Nothing else starts an operation: not a write to
BLOCK, not a write to CONFIG, not a read of any address.

**[R043]** The operation uses the values that KEY, BLOCK and `encdec` hold at
the moment the start write is accepted. Since a write presented while `ready`
reads 0 has no effect ([R040]), those values cannot change under the operation
once it has started.

### 3.3 Completion and latency

**[R044]** Let `cyc` count rising edges of `clk`. Define

- **t_start** — the value of `cyc` immediately after the rising edge that
  accepted the start write;
- **t_done** — the value of `cyc` at the moment the first STATUS read returning
  bit 0 = 1 is sampled, when STATUS is polled one read per cycle beginning with
  a read sampled at `cyc` = t_start + 1;
- **L** = t_done − t_start, the operation latency in clock cycles.

The poll begins at t_start + 1, never at t_start. Cycle 0 is unconstrained:
an implementation may clear `ready` at the accepting edge or after an internal
command register stage. Sampling cycle 0 therefore cannot establish completion.

**[R045]** **L ≥ 2.** The operation must be observable in progress: a STATUS
read sampled at `cyc` = t_start + 1 must return `ready` = 0. A design that
completes so early that a polling host can never see `ready` = 0 does not
satisfy this contract, because such a host cannot distinguish "already finished"
from "not started".

**[R046]** **L ≤ 32.** This is a generous upper bound, not a target. It exists
only so that a stuck design is reported as wrong rather than hanging.

**[R047]** Within one operation `ready` falls once and rises once: after the
start write it reads 0 for L − 1 consecutive cycles (t_start + 1 through
t_start + L − 1) and then reads 1 at t_start + L and stays 1 until the next
operation starts. It must not flicker back to 1 in the middle of an operation,
because a polling host would read that as completion and latch a wrong result.

**[R048]** No idle time is required between operations. A host may issue the
next start write in the very first cycle in which it has observed `ready` = 1,
with no intervening idle cycle and without rewriting any register, and the next
operation must be correct. Likewise no idle time is required between a write and
the following write: back-to-back single-cycle writes on consecutive cycles are
legal.

**[R049]** For cycle accounting, one **op** is one cipher operation from the
accepted start write to completion as defined in [R044], and its cost is L.
Latency is reported as the sum of L over operations and the number of such
operations. Lower L is better, and L need not be the same for encryption and
decryption, nor the same for every input — but it must lie in [2, 32] for every
operation ([R045], [R046]).

---

## 4. The cipher

PRINCE is defined here in full. It is a 12-round substitution-permutation
cipher with a reflective structure: the second half is the inverse of the first,
which is what makes encryption and decryption the same circuit under a modified
key.

Reference: J. Borghoff et al., *PRINCE — A Low-latency Block Cipher for
Pervasive Computing Applications*, IACR ePrint 2012/529 (Sect. 2). Every table
and constant below is reproduced from that description; the worked example in §5
lets you check your implementation against it step by step without the paper.

### 4.1 Numbering conventions

**[R061]** All 64-bit values are numbered `x[63:0]` with bit 63 most
significant.

- **Nibble** *i*, for *i* = 0..15, is `x[63-4i : 60-4i]`. Nibble 0 is the most
  significant nibble, nibble 15 the least.
- **Word** *w*, for *w* = 0..3, is `x[63-16w : 48-16w]`. Word 0 is the most
  significant 16 bits.

### 4.2 Key schedule

**[R062]** The 128-bit key splits into two 64-bit halves:

```
k0 = key[127:64]        k1 = key[63:0]
```

**[R063]** A third subkey is derived from `k0` by a rotate-and-fold:

```
k0' = (k0 rotated right by 1) XOR (k0 >> 63)
```

that is, `k0'[63] = k0[0]`, `k0'[62:1] = k0[63:2]`, and
`k0'[0] = k0[1] XOR k0[63]`.

Worked values, useful for catching an off-by-one here:

| `k0` | `k0'` |
|------|-------|
| `0000000000000000` | `0000000000000000` |
| `ffffffffffffffff` | `fffffffffffffffe` |
| `0000000000000001` | `8000000000000000` |
| `8000000000000000` | `4000000000000001` |
| `d8cdb78070b4c55a` | `6c66dbc0385a62ac` |

**[R064]** The reflection constant is

```
alpha = 64'hc0ac29b7c97c50dd
```

which is the same value as round constant RC11 ([R072]).

### 4.3 Round constants

**[R072]** The twelve round constants:

| n | RCn | n | RCn |
|---|-----|---|-----|
| 0 | `0000000000000000` | 6  | `7ef84f78fd955cb1` |
| 1 | `13198a2e03707344` | 7  | `85840851f1ac43aa` |
| 2 | `a4093822299f31d0` | 8  | `c882d32f25323c54` |
| 3 | `082efa98ec4e6c89` | 9  | `64a51195e0e3610d` |
| 4 | `452821e638d01377` | 10 | `d3b5a399ca0c2399` |
| 5 | `be5466cf34e90c6c` | 11 | `c0ac29b7c97c50dd` |

RC0 is zero, so an XOR with RC0 is a no-op and need not be built.

### 4.4 S-box layer

**[R067]** The S-box `SB` maps a nibble to a nibble:

| x  | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | a | b | c | d | e | f |
|----|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SB | b | f | 3 | 2 | a | c | 9 | 1 | 6 | 7 | 8 | 0 | e | 5 | d | 4 |

**[R068]** Its inverse:

| x   | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | a | b | c | d | e | f |
|-----|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SB⁻¹| b | 7 | 3 | 2 | f | d | 8 | 9 | a | 6 | 4 | 0 | 5 | e | c | 1 |

The layers **S** and **S⁻¹** apply SB and SB⁻¹ independently to all 16 nibbles.

Check: `S(0123456789abcdef)` = `bf32ac916780e5d4`.

### 4.5 The linear layer

**[R070]** **M′** is an involution built from four 4×4 binary matrices. Writing
row 0 as the most significant row and column 0 as the most significant column:

```
      [0 0 0 0]        [1 0 0 0]        [1 0 0 0]        [1 0 0 0]
m0 =  [0 1 0 0]  m1 =  [0 0 0 0]  m2 =  [0 1 0 0]  m3 =  [0 1 0 0]
      [0 0 1 0]        [0 0 1 0]        [0 0 0 0]        [0 0 1 0]
      [0 0 0 1]        [0 0 0 1]        [0 0 0 1]        [0 0 0 0]
```

Two 16×16 matrices are assembled from these as 4×4 grids of blocks:

```
        [m0 m1 m2 m3]              [m1 m2 m3 m0]
M0_hat= [m1 m2 m3 m0]     M1_hat=  [m2 m3 m0 m1]
        [m2 m3 m0 m1]              [m3 m0 m1 m2]
        [m3 m0 m1 m2]              [m0 m1 m2 m3]
```

**M′** is block diagonal over the four 16-bit words ([R061]), applying

```
word 0 : M0_hat      word 1 : M1_hat      word 2 : M1_hat      word 3 : M0_hat
```

Within a word, output bit *r* is the XOR of the input bits *c* for which
`row r, column c` of the matrix is 1, with index 0 meaning the most significant
bit of that word. M′ is an involution: `M'(M'(x)) = x`.

Check: `M'(0000000000000001)` = `0000000000000111`,
`M'(8000000000000000)` = `0888000000000000`,
`M'(0123456789abcdef)` = `3012456789abfcde`.

**[R069]** **SR** is a nibble permutation, given as an explicit table to remove
any ambiguity. Output nibble *i* is input nibble `SR[i]`:

| i     | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |10 |11 |12 |13 |14 |15 |
|-------|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SR[i] | 0 | 5 |10 |15 | 4 | 9 |14 | 3 | 8 |13 | 2 | 7 |12 | 1 | 6 |11 |

Its inverse SR⁻¹, output nibble *i* is input nibble `SRinv[i]`:

| i        | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |10 |11 |12 |13 |14 |15 |
|----------|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SRinv[i] | 0 |13 |10 | 7 | 4 | 1 |14 |11 | 8 | 5 | 2 |15 |12 | 9 | 6 | 3 |

**[R071]** The full linear layer and its inverse are

```
M(x)     = SR( M'(x) )
M^-1(x)  = M'( SR^-1(x) )
```

(M′ is its own inverse, which is why M⁻¹ has this form.)

Check: `SR(0123456789abcdef)` = `05af49e38d27c16b`,
`M(0123456789abcdef)` = `35ae49d28c17f06b`.

### 4.6 Rounds

**[R073]** Forward round *n*, for *n* = 1..5:

```
Rn(x) = M( S(x) ) XOR RCn XOR k1
```

**[R074]** The middle layer, applied once, between round 5 and round 6:

```
Mid(x) = S^-1( M'( S(x) ) )
```

Note this uses **M′**, not M — there is no ShiftRows in the middle layer.

**[R075]** Inverse round *n*, for *n* = 6..10:

```
Rn^-1(x) = S^-1( M^-1( x XOR RCn XOR k1 ) )
```

### 4.7 Putting it together

**[R065]** **Encryption** of `block[63:0]` under `key[127:0]`:

```
x = block XOR k0                        // input whitening
x = x XOR k1 XOR RC0                    // RC0 = 0
x = R1(x); R2; R3; R4; R5               // five forward rounds
x = Mid(x)                              // middle layer
x = R6^-1(x); R7^-1; R8^-1; R9^-1; R10^-1
x = x XOR k1 XOR RC11
result = x XOR k0'                      // output whitening
```

**[R066]** **Decryption** is the same computation with a modified key. This is
the alpha-reflection property: decrypting under `(k0, k1)` equals encrypting
under `(k0', k0, k1 XOR alpha)`. Concretely, to decrypt `block` under
`key[127:0]`:

```
substitute  k0 -> k0'  ,  k0' -> k0  ,  k1 -> k1 XOR alpha
```

and run the [R065] sequence unchanged. Equivalently, spelled out:

```
x = block XOR k0'
x = x XOR (k1 XOR alpha) XOR RC0
... the identical twelve-round body, using (k1 XOR alpha) wherever k1 appears ...
x = x XOR (k1 XOR alpha) XOR RC11
result = x XOR k0
```

**[R076]** `encdec` = 1 selects [R065], `encdec` = 0 selects [R066]. For every
key and every block, running an encryption and then a decryption of the
resulting ciphertext under the same key returns the original block; the
testbench checks exactly this for every vector it uses.

---

## 5. Worked example

**[R080]** Key = 0, block = 0, `encdec` = 1. Since `k0` = 0, `k1` = 0 and
`k0'` = 0, both whitening steps and every `k1` XOR are no-ops, so this trace
isolates the round functions and the constants:

| Step | Value |
|------|-------|
| input block | `0000000000000000` |
| after `XOR k0` | `0000000000000000` |
| after `XOR k1 XOR RC0` | `0000000000000000` |
| after forward round 1 | `a8a23195b8cbc8ff` |
| after forward round 2 | `25c5e8c5874f767e` |
| after forward round 3 | `bdb38c8831793942` |
| after forward round 4 | `7b36cd93b6bea419` |
| after forward round 5 | `2390d7a4fd491ee9` |
| after middle layer | `c81441d8a7c0de99` |
| after inverse round 6 | `f1c62d782db0cca5` |
| after inverse round 7 | `d126354c18fc4ffc` |
| after inverse round 8 | `51f41566ee87c51d` |
| after inverse round 9 | `d3bd7dbfb7ddd6b8` |
| after inverse round 10 | `412a4c1dc47e8f07` |
| after `XOR k1 XOR RC11` | `818665aa0d02dfda` |
| after `XOR k0'` — **result** | `818665aa0d02dfda` |

So with everything zero, RESULT0 reads `32'h0d02dfda` and RESULT1 reads
`32'h818665aa` ([R019]).

**[R081]** Two further vectors, useful because they exercise the two key halves
separately:

| `key[127:0]` | `block` | encrypt result |
|--------------|---------|----------------|
| `ffffffffffffffff0000000000000000` | `0000000000000000` | `9fb51935fc3df524` |
| `0000000000000000ffffffffffffffff` | `0000000000000000` | `78a54cbe737bb7ef` |

The first has `k0` = all ones and `k1` = 0; the second has `k0` = 0 and `k1` =
all ones. If you get one and not the other, [R062] is where to look.


---

## 6. Deliberately unconstrained

These are stated so that you do not spend effort matching behaviour that is not
being checked, and do not assume a guarantee that is not being given.

**[R090]** Not constrained by this contract:

- **How long an operation takes**, beyond 2 ≤ L ≤ 32 ([R045], [R046]). L may
  differ between encryption and decryption and may differ per input.
- **The value read from RESULT while `ready` reads 0** ([R038]).
- **Whether a write presented in cycle 0, immediately after the accepting
  edge of the start write, is taken** ([R041]).
- **Internal structure**: the number of submodules, how much of the cipher is
  unrolled, whether the S-box is a case statement or logic, whether the key
  schedule is precomputed at the start write or recomputed each round, and how
  the key/block registers are physically organised.
- **Behaviour before the first assertion of `reset_n`** ([R035]).
- **Power, area and clock frequency** are not correctness properties; nothing in
  this file constrains them.

**[R091]** There is no error reporting anywhere in this design. Illegal or
nonsensical accesses — writing a read-only register, writing or reading an
unmapped address, writing while busy, reading RESULT mid-operation — are all
defined above as either silently discarded or unspecified-value. None of them
sets a flag, none of them is signalled on a port, and none of them may put the
design into a state from which a correct operation is no longer possible.

---

## 7. Self-checking

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

