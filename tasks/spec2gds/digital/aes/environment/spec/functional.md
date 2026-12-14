# `aes` — Functional Specification

This file specifies the observable behaviour of the `aes` module. The module
boundary and the register map are frozen in `/app/spec/interface.md`, whose
requirement tags `[R001]`–`[R028]` are referenced here. Where the two files both
mention something, they say the same thing; neither overrides the other.

Everything in this file is stated in terms of what a bus master connected to the
seven ports of [R003] can observe. Nothing about the internal structure is
prescribed: the number of S-boxes, how many rounds are computed per cycle,
whether encryption and decryption share a datapath, how the key schedule is
stored and how the state machine is encoded are all yours to choose, subject only
to the latency bound of §6.

---

## 1. The cipher

**[R060]** The design implements the Advanced Encryption Standard as specified in

> NIST FIPS PUB 197, *Advanced Encryption Standard (AES)*, 26 November 2001.

The block size is 128 bits (Nb = 4). Two key sizes are supported and no others:
128 bits (Nk = 4, Nr = 10) and 256 bits (Nk = 8, Nr = 14). Which one is in force
is selected by CONFIG.KEYLEN ([R016]).

**[R061]** With CONFIG.ENCDEC = 1, an accepted NEXT computes the **Cipher** of
FIPS-197 §5.1 on the block currently held in BLOCK, under the key schedule
established by the most recent completed INIT: `AddRoundKey`, then Nr − 1 rounds
of `SubBytes`, `ShiftRows`, `MixColumns`, `AddRoundKey`, then a final round of
`SubBytes`, `ShiftRows`, `AddRoundKey`. `SubBytes` uses the S-box of §5.1.1
(the multiplicative inverse in GF(2^8) modulo `x^8 + x^4 + x^3 + x + 1`, followed
by the affine transform of Eq. 5.1); `MixColumns` is the multiplication by the
fixed polynomial of §5.1.3.

**[R062]** With CONFIG.ENCDEC = 0, an accepted NEXT computes the **inverse
cipher** on the block currently held in BLOCK, under the same key schedule: the
mapping that satisfies, for every key and every block,

```
InvCipher( Cipher(block, key), key ) == block
```

Whether it is built as the `InvCipher` of FIPS-197 §5.3 (`InvShiftRows`,
`InvSubBytes`, `AddRoundKey`, `InvMixColumns`) or as the Equivalent Inverse
Cipher of §5.3.5 (which reorders the transformations and applies
`InvMixColumns` to the round keys) is free: only the input-to-output mapping is
observable at the boundary.

**[R063]** An accepted INIT performs the **key expansion** of FIPS-197 §5.2 on
the key currently held in the key registers, for the number of rounds implied by
CONFIG.KEYLEN, including the `SubWord`, `RotWord` and `Rcon` steps and the extra
`SubWord` applied every Nk words when Nk = 8. The resulting schedule persists
until the next INIT ([R047]) and is used by every NEXT accepted in between.

**[R064]** There is no chaining mode, no padding, no counter and no state carried
from one block to the next. Each accepted NEXT is an independent single-block
transform — electronic codebook, in the sense of NIST SP 800-38A §6.1 — so
transforming n blocks under one key is one INIT followed by n NEXTs, rewriting
only BLOCK in between.

**[R065]** The transform depends on exactly four things: the 128 or 256 bits of
key material selected by CONFIG.KEYLEN, the value of CONFIG.KEYLEN, the value of
CONFIG.ENCDEC, and the 128 bits held in BLOCK. It depends on nothing else — not
on how many operations have been performed, not on the addresses or the order in
which the registers were written, and not on how long the master waited between
bus cycles.

**[R066]** The number of cycles an operation takes may not depend on the key or
on the block. It may depend on CONFIG.KEYLEN and on whether the command is INIT
or NEXT, and normally will — a 256-bit key schedule is more work than a 128-bit
one. (This is also the property that makes the design constant-time with respect
to its secrets.)

---

## 2. Byte order

**[R067]** FIPS-197 §3.3 numbers the 16 bytes of a block `in0 … in15` and fills
the state column by column, so `in0` is the first byte of the value as it is
conventionally written down and `in15` the last. This design presents those bytes
**most significant first, low address first**: the 128-bit value `block[127:0]`
assembled from BLOCK0–BLOCK3 by [R018] has `in0` in `block[127:120]`, `in1` in
`block[119:112]`, and so on down to `in15` in `block[7:0]`.

Concretely, for the block written in the standard as `3243f6a8 885a308d
313198a2 e0370734`:

| Register | Value | Bytes |
|----------|-------|-------|
| BLOCK0 `0x20` | `32'h3243f6a8` | `in0 in1 in2 in3` |
| BLOCK1 `0x21` | `32'h885a308d` | `in4 in5 in6 in7` |
| BLOCK2 `0x22` | `32'h313198a2` | `in8 in9 in10 in11` |
| BLOCK3 `0x23` | `32'he0370734` | `in12 in13 in14 in15` |

**[R068]** The key follows the same rule. The key bytes `key0 … key(4·Nk−1)` of
FIPS-197 §5.2 occupy `key[255:248]`, `key[247:240]`, … of the value assembled by
[R017]. So for a 128-bit key, KEY0 holds `key0…key3` and KEY3 holds
`key12…key15`, and KEY4–KEY7 are unused ([R049]); for a 256-bit key, KEY0 holds
`key0…key3` and KEY7 holds `key28…key31`.

**[R069]** The result follows the same rule: `out0` is in `result[127:120]`, i.e.
in bits 31:24 of RESULT0, and `out15` is in bits 7:0 of RESULT3.

The three rules are the same rule: address order is byte order, and within a word
the most significant byte comes first. A design that gets this wrong produces the
byte-reversed answer on every vector, which is the first thing to check if
nothing matches.

---

## 3. Reset

**[R030]** `reset_n` is **active low**. Whether it is applied asynchronously (by
appearing in the event list of the sequential blocks) or synchronously (by being
sampled at a rising edge) is free, provided [R031] and [R032] hold.

**[R031]** The bus master asserts `reset_n` low across at least four rising edges
of `clk` and changes it away from a rising edge. The behaviour for shorter
assertions, and the behaviour of a read issued while `reset_n` is low, are not
part of the contract ([R035]).

**[R032]** Call the first cycle entered by a rising edge of `clk` at which
`reset_n` was high the **post-reset cycle**. From the post-reset cycle onwards,
and until the first accepted command ([R040]) — for the last four rows, until the
first write to that register — the design is in its reset state:

| Observable | Value in the reset state |
|------------|--------------------------|
| STATUS `0x09` | `32'h00000001` — READY = 1, VALID = 0 |
| RESULT0–RESULT3 | `32'h00000000` each, and free after a CONFIG write ([R053]) |
| NAME0, NAME1, VERSION | their constants [R011]–[R013] |
| KEY0–KEY7 | all zero |
| BLOCK0–BLOCK3 | all zero |
| CONFIG.ENCDEC | 0 — the inverse cipher is selected |
| CONFIG.KEYLEN | 0 — a 128-bit key is selected |

The last four rows are not directly readable ([R023]); they show through the
datapath. Fresh out of reset, an INIT and then a NEXT with nothing else written
compute the inverse cipher of the all-zero block under the all-zero 128-bit key.

**[R033]** The first legal transaction after the post-reset cycle is any bus
cycle at all: a read of any address, a write of any register, or a command. There
is no initialisation sequence to perform and no order in which the registers have
to be written, beyond [R048].

**[R034]** Asserting `reset_n` while an operation is in progress aborts it.
After deassertion the design is in the state of [R032] — in particular no
operation is in progress, STATUS reads `32'h00000001`, and the result registers
read zero again — and the next command behaves exactly as it would after a reset
from idle. A design in which an aborted operation leaves the key schedule, a
round counter or a status flag in a state that disturbs the next operation
violates this.

**[R035]** No behaviour is required before `reset_n` has been asserted at least
once. In particular the design need not come up in any defined state from power
on, and `read_data` need not be free of unknown bits before then ([R005]).

---

## 4. Registers, commands and operations

### 4.1 What persists

**[R036]** The key registers, the block registers and both CONFIG bits are
**sticky**. Each holds its value from the write that set it until the next write
to that same address or until reset. Nothing else changes them: not a command,
not the completion of an operation, not a read, not an idle bus.

**[R037]** RESULT holds the result of the most recently completed NEXT, except as
[R045], [R053] and §8 leave it free: in cycles 0 … L−1 of an operation, and from a
CONFIG write or an INIT until the next NEXT completes. Reads never change it ([R024]).

**[R038]** Starting or completing an operation does not clear CONFIG, KEY or
BLOCK. Transforming a second block under the same key is one write to each of
BLOCK0–BLOCK3 followed by one NEXT; transforming the *same* block again is one
NEXT with nothing written at all.

**[R039]** Beyond the registers of [R036], RESULT ([R037]), the two STATUS bits ([R051],
[R052]) and the key schedule of the most recent completed INIT ([R047], [R048]), the
design holds no state whose effect this contract specifies. A submission therefore needs
no copy of a register beyond the one that holds it, and no history of the bus.

### 4.2 Accepting a command

**[R040]** A write cycle to `0x08` with `write_data[1:0]` ≠ `2'b00` is an
**accepted command** exactly when no operation is in progress — when the cycle is
none of cycles 0 … L−1 of an earlier accepted command ([R051] defines L, [R034]
ends an operation early). The rising edge of `clk` ending that write cycle is the
**accepting edge**: cycle 0 is the cycle it enters, cycle 1 the next, and so on.

**[R041]** An accepted command with `write_data[1:0]` = `2'b01` is an **INIT**
([R063]); with `2'b10`, a **NEXT** ([R061], [R062]); with `2'b11`, neither, and
its effect is free (§8). `write_data[31:2]` plays no part ([R014]).

**[R042]** A write to `0x08` with `write_data[1:0]` = `2'b00` is not a command.
It starts nothing, cancels nothing, and changes no state at all: STATUS, RESULT
and every register read exactly what they would have read had that write not been
issued, including in the cycle entered by that write's own rising edge.

**[R043]** No other bus cycle starts an operation: not a write to CONFIG, not a
write to a KEY or BLOCK register, not a write to a read-only or unmapped address,
and no read of anything.

**[R044]** An operation uses the values that KEY, BLOCK and CONFIG hold in the
cycle of its accepting edge. Since the master writes no register in cycles
0 … L−1 of an operation (§8, the entry on register writes in that window), those
values cannot change under an operation in flight.

### 4.3 What an operation does

**[R045]** An accepted INIT expands the key. When it completes, STATUS reads
READY = 1 and VALID = 0 ([R052]); the result registers are not required to hold
anything meaningful, and no value they take during or after an INIT is checked
until the next NEXT completes ([R053]).

**[R046]** An accepted NEXT transforms the block. When it completes, STATUS reads
READY = 1 and VALID = 1, and RESULT0–RESULT3 hold the 128-bit result, all four
words belonging to the same block — there is no partial update.

**[R047]** The key schedule established by a completed INIT persists until the
next accepted INIT. Any number of NEXTs may follow one INIT, in either direction
if ENCDEC is rewritten in between and an INIT is then re-issued as [R048]
requires.

**[R048]** The result of a NEXT is part of the contract only if an INIT has
completed **since the most recent write to CONFIG and since the most recent write
to any of KEY0–KEY7**. A NEXT issued without that is permitted — it must still
complete within the bound of [R051] and must still leave STATUS reading
READY = 1 — but the value it leaves in RESULT is not specified. Re-issuing INIT
after every CONFIG or KEY write is therefore always correct, and is what the
grading suite does.

**[R049]** With CONFIG.KEYLEN = 0, the contents of KEY4–KEY7 take no part in any
operation. Writing garbage into KEY4–KEY7 and then issuing INIT and NEXT with
KEYLEN = 0 must produce exactly the 128-bit answer for the key in KEY0–KEY3.

---

## 5. Status and completion

**[R050]** In **cycle 2** of every accepted command, a read of STATUS returns
READY = 0. Cycles 0 and 1 are free (§8): the flag may fall at either of the first
two rising edges of the operation, so an implementation that registers the
command once before acting on it and an implementation that acts on it directly
both conform. From cycle 2 the flag is contractual.

**[R051]** Let **L** be the number of the first cycle n ≥ 2 in which a read of
STATUS returns READY = 1.

> **The contract is `3 ≤ L ≤ 1024` for every accepted command, INIT and NEXT,
> at both key lengths and in both directions.**

The exact value is yours to choose, and it is scored: see §10. READY is
monotone within an operation — once it reads 1 in cycle L it reads 1 in every
later cycle until the next accepted command — so the master can poll STATUS once
per cycle and stop at the first 1.

**[R052]** VALID and RESULT move together at completion. VALID reads 0 from cycle 2
of an accepted command until that command completes; cycles 0 and 1 are free (§8). In
cycle L and every later cycle until the next accepted command or the next write to CONFIG:

* after an INIT, VALID reads 0;
* after a NEXT, VALID reads 1 and RESULT holds that NEXT's result.

A write to CONFIG frees RESULT but not VALID, which goes on reading the value above until
the next accepted command. VALID must not read 1 in cycle L unless RESULT already holds
that NEXT's complete, correct result: a design that raises VALID a cycle before the last
result word settles violates this, and one that reads VALID = 1 out of reset violates [R032].

**[R053]** RESULT changes only as the result of an accepted command or of a write to
CONFIG. It holds the value the most recent completed NEXT left in it until the next
accepted command or the next write to CONFIG; when that command is an INIT, [R045]'s
freedom takes over until the next NEXT completes. Reads of any address, writes to KEY or
BLOCK, writes to read-only or unmapped addresses, CTRL writes with
`write_data[1:0]` = `2'b00` and idle cycles all leave it alone. Its value in cycles 0 … L−1
of an operation, and from a CONFIG write or an INIT until the next NEXT completes, is free (§8).

**[R054]** A command may be issued in the cycle immediately following cycle L of
the previous operation, with no idle cycle in between, and must be accepted. Back
to back commands are the normal case, not an edge case.

**[R055]** Bus traffic that is not a register write does not disturb an operation
in progress. Reads of NAME, VERSION or STATUS, and cycles with `cs` low, may be
issued in any number and in any pattern in cycles 0 … L−1; the operation
completes with the same result and the same L as it would have with the master
polling STATUS.

---

## 6. Latency, and what is being optimised

The figure of merit combines two numbers that trade off against each other:

* **the average number of cycles per operation**, defined as the sum of L over
  all commands the grading suite issues, divided by the number of those commands;
* **the clock period the layout closes at**, i.e. how fast the design can be run
  after synthesis and place-and-route.

An **operation** is one accepted command — an INIT **or** a NEXT. Both count, and
they count equally. A key-expansion engine that takes many cycles is therefore
paid for in the metric exactly as a slow cipher datapath is, so there is nothing
to be gained by moving work from one into the other.

Fewer cycles per operation is better and a shorter clock period is better; a
longer period spent to reduce the cycle count, or extra cycles spent to shorten
the period, may or may not pay for itself. Area enters the score as well, so a
structure that buys cycles with a large amount of logic is not automatically
ahead.

`[R051]` is the hard bound. Within it, the interesting design space is how much
of a round is computed per cycle, how many S-box instances exist and whether the
key expansion shares them with the datapath, whether encryption and decryption
share a datapath or are separate, and whether the key schedule is computed once
into a memory or recomputed on the fly.

---

## 7. A worked example, end to end

The vector is FIPS-197 App. B — a 128-bit key, encryption. Every value below is
from the standard.

```
key   = 2b7e1516 28aed2a6 abf71588 09cf4f3c
block = 3243f6a8 885a308d 313198a2 e0370734
result= 3925841d 02dc09fb dc118597 196a0b32
```

The bus sequence, starting from the post-reset cycle:

| # | cycle | `address` | `write_data` | effect |
|---|-------|-----------|--------------|--------|
| 1 | write | `0x0a` | `32'h00000001` | CONFIG: ENCDEC = 1 (encrypt), KEYLEN = 0 (128-bit) |
| 2 | write | `0x10` | `32'h2b7e1516` | KEY0 |
| 3 | write | `0x11` | `32'h28aed2a6` | KEY1 |
| 4 | write | `0x12` | `32'habf71588` | KEY2 |
| 5 | write | `0x13` | `32'h09cf4f3c` | KEY3 |
| 6 | write | `0x08` | `32'h00000001` | INIT accepted; cycle 0 of the operation is the cycle entered by this write's rising edge |
| 7 | reads | `0x09` | — | poll STATUS; READY reads 0 in cycle 2, reads 1 in cycle L |
| 8 | write | `0x20` | `32'h3243f6a8` | BLOCK0 |
| 9 | write | `0x21` | `32'h885a308d` | BLOCK1 |
|10 | write | `0x22` | `32'h313198a2` | BLOCK2 |
|11 | write | `0x23` | `32'he0370734` | BLOCK3 |
|12 | write | `0x08` | `32'h00000002` | NEXT accepted |
|13 | reads | `0x09` | — | poll STATUS; at cycle L it reads `32'h00000003` |
|14 | read  | `0x30` | — | `32'h3925841d` |
|15 | read  | `0x31` | — | `32'h02dc09fb` |
|16 | read  | `0x32` | — | `32'hdc118597` |
|17 | read  | `0x33` | — | `32'h196a0b32` |

Decrypting it back needs one write to CONFIG, one INIT (because CONFIG changed,
[R048]), the ciphertext in BLOCK, and one NEXT:

| # | cycle | `address` | `write_data` | effect |
|---|-------|-----------|--------------|--------|
| 1 | write | `0x0a` | `32'h00000000` | CONFIG: ENCDEC = 0 (decrypt), KEYLEN = 0 |
| 2 | write | `0x08` | `32'h00000001` | INIT — the key registers still hold the same key |
| 3 | writes| `0x20`–`0x23` | `3925841d 02dc09fb dc118597 196a0b32` | BLOCK |
| 4 | write | `0x08` | `32'h00000002` | NEXT |
| 5 | reads | `0x30`–`0x33` | — | `3243f6a8 885a308d 313198a2 e0370734` |

Two more published pairs, useful as the next thing to try:

| Source | KEYLEN | key | plaintext | ciphertext |
|--------|--------|-----|-----------|------------|
| FIPS-197 App. C.1 | 0 | `000102030405060708090a0b0c0d0e0f` | `00112233445566778899aabbccddeeff` | `69c4e0d86a7b0430d8cdb78070b4c55a` |
| FIPS-197 App. C.3 | 1 | `000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f` | `00112233445566778899aabbccddeeff` | `8ea2b7ca516745bfeafc49904b496089` |

The two share a plaintext and the first 16 key bytes and differ only in KEYLEN,
so a design that ignores KEYLEN, or that uses the wrong key words for one of the
two lengths, gets one of them wrong.

---

## 8. Deliberately left free

Nothing below is part of the contract; all of it is yours to choose. Each entry
names the dimension that is free — the *value*, the *timing*, or both.

* **STATUS in cycles 0 and 1** of an accepted command — value and timing both.
  READY may read 0, or still read the 1 it read before the command; VALID may
  read its old value or 0. This is a reporting freedom only, and nothing keys on
  it: acceptance does not ([R040] admits a command only when no operation is in
  progress, whatever STATUS reads in those two cycles), and it cannot shorten the
  operation, because L is counted from cycle 2 ([R051]).
* **The value a read of `0x08` CTRL returns**, in every cycle — it may read 0, or
  the bits last written, or the command currently in flight. It is never sampled.
  Only CTRL's write behaviour is contractual ([R014]). Its *timing* is free for
  the same reason.
* **`read_data` in a write cycle** (`cs` = 1 and `we` = 1) — value free. It may
  read `32'h00000000`, or what the same address would return in a read cycle, or
  anything else. [R021] pins `read_data` only for `cs` = 0, and [R022]–[R023]
  describe read cycles, in which `we` is 0.
* **RESULT in cycles 0 … L−1** of an operation — value free. It may hold the
  previous result, partially updated words, or anything else ([R046], [R053]).
* **RESULT after a write to CONFIG**, until the next NEXT completes — value free.
* **RESULT during and after an INIT**, until the next NEXT completes — value free.
* **The effect of writing CONFIG, KEY or BLOCK, or of a CTRL write with
  `write_data[1:0]` ≠ `2'b00`, in cycles 0 … L−1 of an accepted command** — both
  dimensions. The master never does it; such a write is not a command ([R040]),
  and a design may latch it, ignore it, act on it, or corrupt the work in flight.
* **The effect of a CTRL write with `write_data[1:0]` = `2'b11`** — both bits set
  at once, which the master never writes. It is an accepted command ([R040]), but
  what it computes is free: an INIT, a NEXT, or an INIT followed by a NEXT.
* **The result of a NEXT issued without an intervening INIT** after a write to
  CONFIG or to a KEY register — value free, but [R051] still binds.
* **The number of cycles per operation**, subject to [R051] and [R066], and how
  it varies with KEYLEN and with the direction.
* **How the cipher is built**: the number of S-box instances and whether they are
  a table, a GF(2^8) inverter or logic minimised some other way; how much of a
  round is computed per cycle; whether the key schedule lives in a memory or is
  recomputed on the fly, and whether it is computed forwards or backwards for
  decryption; whether encryption and decryption share a datapath, a MixColumns
  unit or nothing at all; how the round counter and the state machine are
  encoded; whether READY comes from a dedicated flop or from decoding the state.
* **The internal module hierarchy** — submodules are fine, in any number, with
  any names. The frozen boundary is the top module only ([R001]).
* **Everything before the first assertion of `reset_n`** ([R035]).

---

## 9. Summary of the numeric quantities

| Quantity | Value |
|----------|-------|
| Block size | 128 bits |
| Key sizes | 128 bits (KEYLEN = 0) and 256 bits (KEYLEN = 1) |
| Rounds | 10 for a 128-bit key, 14 for a 256-bit key |
| Bus width | 32 bits, 8-bit address |
| Cycle in which READY must read 0 | cycle 2 of every accepted command [R050] |
| Latency bound | 3 ≤ L ≤ 1024 cycles, per accepted command [R051] |
| STATUS after reset | `32'h00000001` [R032] |
| NAME0 / NAME1 / VERSION | `32'h61657320` / `32'h20202020` / `32'h302e3630` |
| Reset polarity | active low, held across at least four rising edges [R031] |

---

## 10. Checking your work

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

