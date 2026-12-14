# `chacha` — functional specification

A hardware core that computes the ChaCha stream cipher of D. J. Bernstein
("ChaCha, a variant of Salsa20", 2008) and uses it to encrypt or decrypt
one 64-byte block per transaction. Key, nonce, round count and plaintext
are programmed through a 32-bit register bus; the ciphertext block is read
back through the same bus.

This is the **original ChaCha**, with a 64-bit block counter and a 64-bit
nonce. It is *not* the RFC 7539 / RFC 8439 construction, which splits
those 128 bits as a 32-bit counter and a 96-bit nonce. Test vectors
written for the RFC are therefore not applicable, and §1 defines the state
layout explicitly so there is no room for doubt.

The module boundary is frozen in `/app/spec/interface.md`; this file
specifies the observable behaviour at that boundary. Everything here is
expressed only in terms of the ports and of clock edges — nothing in this
file constrains how the cipher is organised internally.

Terminology used throughout:

* **edge** — a rising edge of `clk`.
* **cycle n** — the interval between edge *n* and edge *n+1*. Cycle *n*
  therefore **begins at edge *n*** and ends at the next edge; edge *n* and
  cycle *n* carry the same number. "A register reads *x* in cycle *n*"
  means a read cycle presented over that whole interval returns *x*, so it
  may be sampled at any point strictly between the two edges — most of the
  way through the cycle is the natural place.
* **bus cycle** — one cycle in which `cs` is 1. A write when `we` is also
  1, a read when `we` is 0.
* **command** — a write to the CTRL register that sets INIT or NEXT.
* **operation** — the production of one 64-byte output block: from the
  edge that accepts a command (edge 0, §5.2) through cycle *L*, the first
  cycle *n* ≥ 1 in which STATUS.READY reads 1 (§6).

There is exactly one numbering convention in this file, the one above, and
every latency statement below is expressed in it. In particular, a value a
flip-flop captures at edge *n* is readable in cycle *n*, not in cycle
*n+1*.

---

## 1. The function to be computed

### 1.1 The block function

The core holds a 16-word state, indexed `x[0]` .. `x[15]`, each word 32
bits, laid out as a 4×4 matrix in row-major order. All arithmetic below is
modulo 2^32 and all rotations are to the left.

The **quarterround** `QR(a, b, c, d)` operating on four state words is:

```
a += b;  d ^= a;  d <<<= 16;
c += d;  b ^= c;  b <<<= 12;
a += b;  d ^= a;  d <<<=  8;
c += d;  b ^= c;  b <<<=  7;
```

A **double round** is eight quarterrounds: first the four *column* rounds

```
QR(x[0], x[4], x[ 8], x[12])   QR(x[1], x[5], x[ 9], x[13])
QR(x[2], x[6], x[10], x[14])   QR(x[3], x[7], x[11], x[15])
```

then the four *diagonal* rounds

```
QR(x[0], x[5], x[10], x[15])   QR(x[1], x[6], x[11], x[12])
QR(x[2], x[7], x[ 8], x[13])   QR(x[3], x[4], x[ 9], x[14])
```

### 1.2 The initial state

Let `KEY0`..`KEY7` be the eight key registers, `IV0`, `IV1` the two nonce
registers, and let *C* be the 64-bit block counter of §5.3. Write
`bswap32(w)` for the byte reversal of a 32-bit word, i.e.
`bswap32(w) = {w[7:0], w[15:8], w[23:16], w[31:24]}`.

The initial state `x0` is

| | col 0 | col 1 | col 2 | col 3 |
|---|---|---|---|---|
| row 0 | const 0 | const 1 | const 2 | const 3 |
| row 1 | `bswap32(KEY0)` | `bswap32(KEY1)` | `bswap32(KEY2)` | `bswap32(KEY3)` |
| row 2 | `k4` | `k5` | `k6` | `k7` |
| row 3 | `C[31:0]` | `C[63:32]` | `bswap32(IV0)` | `bswap32(IV1)` |

with the constants and the second key row selected by the KEYLEN register:

* **KEYLEN = 1 (256-bit key).** The constants are the little-endian words
  of the ASCII string `expand 32-byte k`:
  `0x61707865 0x3320646e 0x79622d32 0x6b206574`.
  `k4..k7` are `bswap32(KEY4)`..`bswap32(KEY7)`.
* **KEYLEN = 0 (128-bit key).** The constants are the little-endian words
  of the ASCII string `expand 16-byte k`:
  `0x61707865 0x3120646e 0x79622d36 0x6b206574`.
  `k4..k7` are `bswap32(KEY0)`..`bswap32(KEY3)`, i.e. the 128-bit key is
  used twice and `KEY4`..`KEY7` are ignored.

### 1.3 The keystream block and the output block

Let `x` be the state after **`floor(ROUNDS / 2)` double rounds** applied
to `x0`, where ROUNDS is the value of the ROUNDS register (§2). The
64-byte keystream block is the little-endian serialisation of the
word-wise sum

```
s[i] = (x0[i] + x[i]) mod 2^32,   i = 0 .. 15
```

that is, keystream byte `4*i + j` is `s[i][8*j+7 : 8*j]` for
`j = 0, 1, 2, 3`.

The output block is that keystream XORed byte-for-byte with the 64-byte
plaintext block held in the DATA_IN registers. Because XOR is its own
inverse, encryption and decryption are the same operation; the core has no
direction control.

Note that ROUNDS is halved and rounded **down**: an odd ROUNDS behaves
exactly like ROUNDS − 1. See §8.

---

## 2. The register map

`addr` selects a 32-bit register. All addresses are given in hex.

| addr | name | write | read | read value |
|---|---|---|---|---|
| `0x00` | NAME0 | – | yes | `0x63686163` |
| `0x01` | NAME1 | – | yes | `0x68612020` |
| `0x02` | VERSION | – | yes | `0x302e3830` |
| `0x08` | CTRL | yes | yes | implementation-defined, see below |
| `0x09` | STATUS | – | yes | `{30'h0, VALID, READY}` |
| `0x0a` | KEYLEN | yes | yes | `{31'h0, keylen}` |
| `0x0b` | ROUNDS | yes | yes | `{27'h0, rounds}` |
| `0x10` .. `0x17` | KEY0 .. KEY7 | yes | **yes** | the word last written |
| `0x20` .. `0x21` | IV0, IV1 | yes | **yes** | the word last written |
| `0x40` .. `0x4f` | DATA_IN0 .. DATA_IN15 | yes | **no** | `0x00000000` |
| `0x80` .. `0x8f` | DATA_OUT0 .. DATA_OUT15 | – | yes | output block word, §3 |
| every other address | – | – | – | `0x00000000` |

Five properties of this table are contractual and are checked
individually:

1. **`read_data` is `0x00000000` in every cycle in which `cs` is 0**,
   whatever `addr` holds. The read path is gated by `cs`, not merely
   ignored by the consumer.
2. **Reads of an unmapped address return `0x00000000`**, and have no
   effect. Unmapped means: anything not listed above, including
   `0x03`..`0x07`, `0x0c`..`0x0f`, `0x18`..`0x1f`, `0x22`..`0x3f`,
   `0x50`..`0x7f` and `0x90`..`0xff`. The zero is required even while
   KEY, IV and DATA_IN hold non-zero values, so it is a property of the
   address decode and not of the register contents.
3. **KEY0..KEY7 and IV0, IV1 read back the last value written to them.**
   Writing `0xdeadbeef` to `0x10` and reading `0x10` returns
   `0xdeadbeef`. These are not write-only registers.
4. **DATA_IN0..DATA_IN15 are write-only and read as `0x00000000`.** The
   write must take effect — it changes the next output block — but the
   address must not read the value back, even immediately after the write
   and even while every other readable register does read back.
5. **Writes to a read-only address are ignored** and must not disturb any
   register. In particular a write to `0x09` or to `0x80`..`0x8f` is a
   no-op.

Field widths are narrower than the bus and the surplus bits are dropped,
not stored:

* KEYLEN is **1 bit**: writing `0xffffffff` to `0x0a` and reading it back
  returns `0x00000001`.
* ROUNDS is **5 bits**: writing `0xffffffff` to `0x0b` and reading it back
  returns `0x0000001f`.
* Every other bit position of a readable register reads 0.

A bus cycle writes only when `cs` **and** `we` are both 1. `cs` = 0 with
`we` = 1 writes nothing; `cs` = 1 with `we` = 0 is a read and writes
nothing. What `read_data` holds in a *write* cycle is free — see §11.

The CTRL register's **read** value is deliberately unspecified — see §11.
CTRL is a command port; its write behaviour is specified in §5 and is
fully contractual.

---

## 3. Byte and bit ordering

One rule covers the whole interface:

> **Every 32-bit register word is the big-endian packing of the
> corresponding four consecutive bytes of the byte stream it belongs to.**

Spelled out, with `i` running 0..7 for the key and 0..15 for the data
blocks:

* `KEY(i)` holds key bytes `4i .. 4i+3`, byte `4i` in bits `[31:24]` and
  byte `4i+3` in bits `[7:0]`.
* `IV0` holds nonce bytes 0..3, `IV1` nonce bytes 4..7, same packing.
* `DATA_IN(i)` holds plaintext bytes `4i .. 4i+3`, same packing.
* `DATA_OUT(i)` holds ciphertext bytes `4i .. 4i+3`, same packing.

So `DATA_OUT0` at address `0x80` is the **first** four bytes of the output
block and `DATA_OUT15` at `0x8f` is the last four. The word order is *not*
reversed: address `0x80 + i` is block word `i` counting from the start of
the stream.

Combining this with §1.3: `DATA_OUT(i)` = `bswap32(s[i])` XOR
`DATA_IN(i)`. The two byte reversals — one going in through the key and
nonce, one coming out through the keystream — are both required; dropping
both does not cancel.

---

## 4. Reset

`reset_n` is synchronous and active low (`/app/spec/interface.md` §4). It
takes effect through the rising edge that samples it as 0, and one such
edge is enough.

Let edge *r* be the first rising edge at which `reset_n` is 0. Then from
cycle *r* onwards, and for as long as `reset_n` stays 0:

| register | value |
|---|---|
| STATUS | `0x00000001` — READY = 1, VALID = 0 |
| KEYLEN | `0x00000000` |
| ROUNDS | `0x00000000` |
| KEY0 .. KEY7 | `0x00000000` |
| IV0, IV1 | `0x00000000` |
| DATA_OUT0 .. DATA_OUT15 | `0x00000000` |
| DATA_IN0 .. DATA_IN15 | cleared to zero (see below) |
| NAME0, NAME1, VERSION | their constants, readable throughout |

Reads work while `reset_n` is low: the identification registers return
their constants and every register in the table returns its reset value,
because the read path is combinational and is not gated by `reset_n`.

DATA_IN cannot be read back, so its reset value is observable only through
an operation, and it is contractual all the same: **after a reset, an
operation issued without writing any DATA_IN register must encrypt an
all-zero plaintext block**, i.e. DATA_OUT must equal the keystream. This
holds no matter what DATA_IN held before the reset.

There is no requirement that reset be held for more than one edge, and no
requirement about `read_data` before the first rising edge of `clk`.

The core also comes up correctly from an all-unknown state using `reset_n`
alone: no `initial` block, no declaration initialiser and no assumed
power-up value may be needed for any of the above
(`/app/spec/interface.md` §4).

---

## 5. Commands and status

### 5.1 STATUS

STATUS at `0x09` reads `{30'h0, VALID, READY}`:

* **READY** (bit 0) — 1 when the core is idle, 0 while an operation is in
  flight, with one exception: in cycle 0 of an operation READY is free and
  may still report the 1 it reported before the command (§11). READY is a
  report of state, not the acceptance gate — §5.2 defines acceptance, and it
  does so without reference to what READY reads.
* **VALID** (bit 1) — 1 when DATA_OUT holds the result of a completed
  operation.

### 5.2 Issuing a command

A command is a write to CTRL at `0x08`. Bit 0 is **INIT**, bit 1 is
**NEXT**. Both are *events*, not modes: the write itself is the command
and no register has to be cleared afterwards. Writing `0x00000000` to CTRL
is a no-op.

Call the rising edge that samples such a write **edge 0** of the
operation, so the write is presented during cycle −1 and edge 0 accepts
it. A command is accepted if and only if all three of these hold at that
edge: `reset_n` is 1, no operation is in flight (last bullet below), and the
command is not a NEXT issued before the block counter has ever been set
(fourth bullet below). The first two together are what "idle" means here.

* **INIT** sets the block counter to 0 and produces block 0 of the
  keystream under the currently programmed KEY, KEYLEN, IV and ROUNDS.
* **NEXT** increments the block counter by 1 and produces the next block,
  under the same key and nonce.
* A CTRL write with **both** bits set is an INIT: INIT takes precedence.
* A **NEXT while the block counter has never been set** — i.e. before any
  INIT since the last reset — is **ignored**. STATUS keeps reading
  `0x00000001` for as long as the core stays idle (§6), DATA_OUT stays at
  zero, no operation starts, and the core must not hang.
* An operation accepted at edge 0 with latency *L* (§6) is **in flight at
  edges 1..*L*−1**; from edge *L* on it is done and the core is idle again.
  A CTRL write sampled at an in-flight edge is **ignored** and queues
  nothing: the operation runs to completion and produces exactly the block
  it would have produced. At *L* ≥ 2 that covers a write presented during
  cycle 0 and sampled at edge 1. At *L* = 1 the in-flight set is empty —
  edge 1 is the first idle edge — so the acceptance rule above applies
  unchanged and such a write is **accepted**. An INIT sampled while a NEXT
  is in flight is discarded, not deferred: the result is the NEXT's block.

### 5.3 The block counter

The counter is 64 bits wide and is **not** software-visible: there is no
register that reads or writes it. INIT sets it to 0 and NEXT increments it
by 1, so the counter is exactly the number of NEXT commands accepted since
the most recent accepted INIT. It appears in the state as `x0[12]` =
`C[31:0]` and `x0[13]` = `C[63:32]` (§1.2). It wraps at 2^64.

### 5.4 What one operation does

For an operation accepted at edge 0 with latency *L* (§6):

| cycle | READY | VALID | DATA_OUT |
|---|---|---|---|
| 0 | free, see §11 | free, see §11 | unspecified |
| 1 .. *L*−1 | 0 | 0 | unspecified |
| *L* | 1 | 1 | the new output block |
| after *L*, until the next accepted command | 1 | 1 | held, unchanged |

"Held, unchanged" is contractual: DATA_OUT must survive arbitrarily many
read cycles, arbitrarily many writes to KEY, IV, KEYLEN, ROUNDS and
DATA_IN, and arbitrarily many idle cycles, and must still read back the
same 16 words until the next accepted command. Reading DATA_OUT does not
consume it.

The inputs that determine the block — KEY, KEYLEN, IV, ROUNDS, DATA_IN —
are the values held at edge 0. Writes that land at edges 1..*L* affect the
*next* operation, not this one, and must not disturb this one. Whether a
write that lands at an edge *within* an operation and then changes the key
before the *next* command produces the new key's block is specified: it
does, because the next command samples the values held at *its* edge 0.

---

## 6. Latency

Let *L* be the number of the **first cycle *n* ≥ 1 in which STATUS.READY
reads 1** after an operation accepted at edge 0. Cycle 0 is excluded by
§11.

**The contract is `1 ≤ L ≤ 64` for every accepted operation, at every
supported ROUNDS value.** The exact value is yours to choose, and it is
scored: the figure of merit is the average of *L* over all operations of
the grading suite, multiplied by the clock period the layout closes at
(§12). Fewer cycles per block is better; a longer clock period spent to
get there may or may not pay for itself.

*L* may depend on ROUNDS, and normally will — more rounds is more work.
It may not depend on the key, the nonce, the plaintext or the block
counter: for fixed ROUNDS, every operation must take the same number of
cycles. (This is also the property that makes the core constant-time with
respect to its secrets.)

An ignored command (§5.2) is not an operation and has no *L*. One ignored
while the core is idle changes nothing: READY reads 1 in every cycle,
including the cycle that begins at that write's own edge. One ignored at an
in-flight edge leaves the operation in progress exactly as §5.4 describes
it, so READY reads 0 in cycles 1..*L*−1 of that operation and 1 from its
cycle *L* — it does not make READY read 1 in the cycle after the ignored
write.

---

## 7. When DATA_OUT changes

DATA_OUT changes only as the result of an accepted command, and only once
per operation: it holds the previous block through cycles 0..*L*−1 or
reads as unspecified there, and holds the new block from cycle *L*. There
is no partial update — a read of DATA_OUT in cycle *L* or later returns 16
words all belonging to the same block.

VALID and DATA_OUT move together from cycle 1 of an operation onwards:
VALID must not read 1 in any such cycle in which DATA_OUT does not hold a
complete, correct block. A design that asserts VALID a cycle before the
last word settles violates §5.4, and one that asserts VALID out of reset —
before any operation — violates §4. In cycle 0 both STATUS bits and
DATA_OUT are free (§11), so the coupling is not required there.

---

## 8. Round counts, and inputs outside the contract

* **Supported ROUNDS values: even numbers from 2 to 30.** All of them must
  work, and `floor(ROUNDS/2)` double rounds is the definition in §1.3, so
  8 gives ChaCha8, 12 ChaCha12 and 20 ChaCha20.
* **Odd ROUNDS from 3 to 31 are supported and must behave exactly as
  ROUNDS − 1.** This follows from §1.3 and is checked: ROUNDS = 9 must
  produce the same block as ROUNDS = 8.
* **ROUNDS = 0 and ROUNDS = 1 are outside the contract.** The core must
  not hang — READY must return to 1 within the bound of §6 — but the
  output block for those two values is unspecified and is not checked.
* ROUNDS has **no default**. It resets to 0 (§4), which is not a supported
  value, so software must write ROUNDS before the first command. The core
  is not required to substitute anything.
* KEYLEN has no default either; it resets to 0, which selects the 128-bit
  key, and that is a supported value.
* A write to an unmapped address is ignored and must not disturb any
  register.
* `addr` is 8 bits and every value of it is legal to present. There is no
  alignment requirement and no address that may cause an error.

---

## 9. A worked example, end to end

128-bit key of all zeros, nonce of all zeros, ROUNDS = 8, plaintext of all
zeros, block 0. Every number below follows from §1 and is reproduced by
the published vector for this input.

Program the registers (writes, in any order):

```
KEYLEN  (0x0a) <= 0x00000000        128-bit key
ROUNDS  (0x0b) <= 0x00000008
KEY0..7 (0x10..0x17) <= 0x00000000
IV0,IV1 (0x20,0x21) <= 0x00000000
DATA_IN0..15 (0x40..0x4f) <= 0x00000000
```

By §1.2 the initial state `x0` is then, row by row:

```
61707865 3120646e 79622d36 6b206574      <- "expand 16-byte k"
00000000 00000000 00000000 00000000      <- key words 0..3
00000000 00000000 00000000 00000000      <- key words 0..3 again (128-bit)
00000000 00000000 00000000 00000000      <- counter 0, nonce 0
```

Issue the command:

```
CTRL (0x08) <= 0x00000001               INIT
```

After `floor(8/2) = 4` double rounds the state `x` is

```
42ef127d 2c6c1b38 f5dcc0b9 1b13cb43
d32784aa 29a71914 79772d57 20114953
e7b84ab6 85eb8d2b 7cea6acd 109a08b6
ebbe2418 424a8108 a21fab8a 1b0816c8
```

Word 0 of the sum is `0x61707865 + 0x42ef127d = 0xa45f8ae2`; serialised
little-endian its bytes are `e2 8a 5f a4`, so by §3 `DATA_OUT0` reads
`0xe28a5fa4`. The full block, in address order:

```
0x80 e28a5fa4   0x84 aa8427d3   0x88 b64ab8e7   0x8c 1824beeb
0x81 a67f8c5d   0x85 1419a729   0x89 2b8deb85   0x8d 08814a42
0x82 efed3e6f   0x86 572d7779   0x8a cd6aea7c   0x8e 8aab1fa2
0x83 b7303486   0x87 53491120   0x8b b6089a10   0x8f c816081b
```

Once STATUS reads `0x00000003`, those sixteen words are readable and stay
readable. Writing `CTRL <= 0x00000002` (NEXT) then produces block 1 of the
same keystream, under the same key and nonce, with the counter at 1.

---

## 10. Summary of the numeric quantities

| quantity | value |
|---|---|
| state | 16 words of 32 bits |
| key | 128 or 256 bits, selected by KEYLEN |
| nonce | 64 bits, in IV0 and IV1 |
| block counter | 64 bits, not software-visible, starts at 0 on INIT |
| block | 512 bits = 64 bytes = 16 words |
| supported ROUNDS | even 2..30; odd 3..31 behave as ROUNDS − 1 |
| double rounds executed | `floor(ROUNDS / 2)` |
| rotations in a quarterround | 16, 12, 8, 7 |
| latency *L* per operation | 1 .. 64 cycles, your choice, scored |
| STATUS reset value | `0x00000001` |
| bus width | 8-bit address, 32-bit data |

---

## 11. Deliberately left free

Nothing below is part of the contract; all of it is yours to choose.

* **The STATUS value in cycle 0** of an operation — the cycle beginning at
  the accepting edge of an *accepted* command (§5.2); an ignored CTRL write
  starts no operation and gets no such freedom (§6). Value and timing are
  both free there: READY may read 0, or still read the 1 it read before the
  command; VALID may read the old value or 0. This is a **reporting**
  freedom and nothing else. It does not widen acceptance: §5.2 keys
  acceptance on whether an operation is in flight, never on what READY
  reads, so a CTRL write sampled at an in-flight edge is ignored whatever
  STATUS read in cycle 0. And it does not shorten the operation:
  latency starts at cycle 1 (§6).
* **The CTRL read value**, in every cycle. It may read 0, or the bits last
  written, or the currently-pending command; it is never sampled. Only
  CTRL's write behaviour is contractual.
* **`read_data` in a *write* cycle** — `cs` = 1 and `we` = 1. It may read
  `0x00000000`, or the value the same address would return in a read cycle,
  or anything else; it is never sampled. §2 property 1 pins `read_data`
  only for `cs` = 0, and the read-value column of §2's table describes read
  cycles, in which `we` is 0.
* **DATA_OUT during cycles 0..*L*−1** of an operation. It may hold the
  previous block, or garbage, or partially updated words. Only its value
  from cycle *L* is contractual (§5.4, §7).
* **The number of cycles per operation**, subject to §6, and how it varies
  with ROUNDS.
* **How the block function is built**: how many quarterround units exist
  and how much of a round they compute per cycle, whether the adders are
  ripple, carry-select or anything else, and how the state is stored. The
  one constraint is §6: whatever structure is chosen must meet the latency
  bound at every supported ROUNDS value, so the arithmetic of §6 decides
  which unit counts are usable, not this list.
* Whether the initial state is recomputed for the final sum or kept in a
  second register bank.
* Whether the keystream is XORed with the plaintext as it is produced or
  in a separate pass, and whether DATA_OUT is a separate register bank or
  a read-time function of the state.
* How the state machine is encoded, and whether READY comes from a
  dedicated flop or from decoding the state.
* `output wire` versus `output reg`, and the internal module hierarchy —
  submodules are fine, the frozen boundary is only the top module.
* The behaviour for ROUNDS = 0 and ROUNDS = 1, other than not hanging
  (§8). The internal handling of in-flight KEY, IV, KEYLEN or ROUNDS writes
  is free, but their observable effects are not: writes update the registers
  for the next operation and must not disturb the accepting-edge snapshot
  used by the current operation (§5.4).

---

## 12. Checking your work

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

