# `sha256` — functional specification (normative)

Implement a synthesisable Verilog module `sha256` whose **observable behaviour at its
port boundary** matches this document. The module boundary is frozen in
`interface.md`; read that first.

This document specifies *only* what is observable from outside the module: the values
`read_data` and `error` take, and when. It does not prescribe any internal
organisation. Any internal structure — number of pipeline stages, rounds per cycle,
how the message schedule is stored, how many adders exist, how internal registers are
reset — is yours to choose, provided the externally observable contract below holds.

Requirement IDs (`R0xx`) are cross-referenced by `requirements_provenance.yaml`.

---

## 1. Function

The module computes the SHA-256 and SHA-224 hash functions of FIPS PUB 180-4, one
512-bit message block at a time.

**The module does not pad. [R001]** The caller is responsible for appending the
`0x80` byte, the zero fill, and the 64-bit big-endian message length, and for
splitting the padded message into 512-bit blocks. The module is presented one already
padded block at a time and performs one block compression per command. A message of
`n` blocks therefore takes `n` commands.

**Mode selection. [R002]** `CTRL` bit 2 selects the hash function: `0` = SHA-224,
`1` = SHA-256. The two modes differ **only** in (a) the initial hash value loaded by
an `init` command and (b) how many digest words the result occupies. The round
function, the message schedule, the constants `K`, and the number of rounds are
identical in both modes.

## 2. Block compression

For a command that compresses block `M` starting from chaining value
`H_0..H_7`, the new chaining value is computed exactly as specified in FIPS 180-4
§6.2.2. Restated here so that this document is self-contained. All arithmetic is
modulo 2^32; `ROTR^n(x)` is a 32-bit rotate right by `n`; `SHR^n(x)` is a logical
shift right by `n`.

```
Message schedule:
  W_t = BLOCKt                                       for  0 <= t <= 15
  W_t = sigma1(W_{t-2}) + W_{t-7} + sigma0(W_{t-15}) + W_{t-16}
                                                     for 16 <= t <= 63

  sigma0(x) = ROTR^7(x)  xor ROTR^18(x) xor SHR^3(x)
  sigma1(x) = ROTR^17(x) xor ROTR^19(x) xor SHR^10(x)

Working variables:
  a,b,c,d,e,f,g,h = H_0,H_1,H_2,H_3,H_4,H_5,H_6,H_7

Round t, for t = 0 .. 63:
  T1 = h + SIGMA1(e) + Ch(e,f,g) + K_t + W_t
  T2 = SIGMA0(a) + Maj(a,b,c)
  h = g;  g = f;  f = e;  e = d + T1
  d = c;  c = b;  b = a;  a = T1 + T2

  SIGMA0(x) = ROTR^2(x)  xor ROTR^13(x) xor ROTR^22(x)
  SIGMA1(x) = ROTR^6(x)  xor ROTR^11(x) xor ROTR^25(x)
  Ch(x,y,z)  = (x and y) xor ((not x) and z)
  Maj(x,y,z) = (x and y) xor (x and z) xor (y and z)

New chaining value:
  H_0..H_7 = H_0+a, H_1+b, H_2+c, H_3+d, H_4+e, H_5+f, H_6+g, H_7+h
```

`H_i` is exposed as `DIGESTi`, `W_i` (for `i <= 15`) as `BLOCKi`, per `interface.md`
§3.3 and §3.4. **[R003]**

### 2.1 Round constants `K_0 .. K_63` [R004]

The 64 constants, in round order, are the first 32 bits of the fractional parts of
the cube roots of the first 64 primes (FIPS 180-4 §4.2.2):

```
428a2f98 71374491 b5c0fbcf e9b5dba5 3956c25b 59f111f1 923f82a4 ab1c5ed5
d807aa98 12835b01 243185be 550c7dc3 72be5d74 80deb1fe 9bdc06a7 c19bf174
e49b69c1 efbe4786 0fc19dc6 240ca1cc 2de92c6f 4a7484aa 5cb0a9dc 76f988da
983e5152 a831c66d b00327c8 bf597fc7 c6e00bf3 d5a79147 06ca6351 14292967
27b70a85 2e1b2138 4d2c6dfc 53380d13 650a7354 766a0abb 81c2c92e 92722c85
a2bfe8a1 a81a664b c24b8b70 c76c51a3 d192e819 d6990624 f40e3585 106aa070
19a4c116 1e376c08 2748774c 34b0bcb5 391c0cb3 4ed8aa4a 5b9cca4f 682e6ff3
748f82ee 78a5636f 84c87814 8cc70208 90befffa a4506ceb bef9a3f7 c67178f2
```

### 2.2 Initial hash values [R005]

SHA-256 (FIPS 180-4 §5.3.3) — `H_0 .. H_7`:

```
6a09e667 bb67ae85 3c6ef372 a54ff53a 510e527f 9b05688c 1f83d9ab 5be0cd19
```

SHA-224 (FIPS 180-4 §5.3.2) — `H_0 .. H_7`:

```
c1059ed8 367cd507 3070dd17 f70e5939 ffc00b31 68581511 64f98fa7 befa4fa4
```

## 3. Reset

**[R006]** `reset_n` is **active low** and **asynchronous**. Driving `reset_n = 0`
forces the reset state immediately, with no clock edge required, and holds it for as
long as `reset_n` stays low. `reset_n` may be asserted at any time, including in the
middle of a block compression; doing so abandons that compression.

**[R007]** The reset state is observable as follows.

* **While `reset_n = 0`:** every row of the table below is observable, including the
  `STATUS` row.
* **After `reset_n` returns to 1:** every row **except the `STATUS` row** remains
  observable on every cycle until the host either writes a writable register (`CTRL`,
  or any word of `BLOCK0..15`) or issues a command. `STATUS` does *not* keep its
  under-reset value after deassertion — from the moment `reset_n` rises it follows
  [R008] instead.

| read | value | note |
|---|---|---|
| `STATUS` (`0x09`) | `0x00000000` | **while `reset_n = 0` only** — both `ready` and `valid` are 0 under reset. After `reset_n` rises, see [R008]. |
| `CTRL` (`0x08`) | `0x00000004` | **mode resets to SHA-256** (bit 2 = 1); `init` and `next` read 0 |
| `DIGEST0` … `DIGEST7` | `0x00000000` | the digest registers are cleared |
| `BLOCK0` … `BLOCK15` | `0x00000000` | the block registers are cleared |
| `NAME0` / `NAME1` / `VERSION` | `0x73686132` / `0x2d323536` / `0x312e3830` | constants, readable under reset too |
| `error` | `1'b0` | |

The host's first write ends this window only for the register that write targets: a
`BLOCK` write makes that `BLOCK` word read back the written value ([R011]) and a
`CTRL` write updates the mode bit ([R022]), while `DIGEST0..7` continue to read
`0x00000000` until a command completes ([R014], [R029]), and the ID registers and
`error` keep the values in the table permanently ([R010], [R018]).

Note the two easy mistakes this pins down: the reset value of the mode bit is **1**
(SHA-256), so `CTRL` reads `0x4` and not `0x0` after reset; and the read-only ID
registers are readable while reset is asserted.

**[R008] First legal transaction after reset deassertion.** `reset_n` must be
deasserted synchronously with respect to `clk` (the host releases it away from a
rising edge). Within **2 clock cycles** of `reset_n` rising, `STATUS` must read
`0x00000001` — `ready = 1`, `valid = 0` — and from that point on the design accepts
commands. No initialisation sequence, no calibration and no dummy command is
required: the very first `CTRL` write after that point must be honoured, and the very
first `BLOCK` write after that point must take effect.

**[R009]** A `reset_n` pulse asserted during a compression returns the module to the
[R007] state and the module must recover fully: after `reset_n` rises again the
sequence in [R008] applies, and a subsequent `init` command must produce the correct
digest for a freshly loaded block. No state from the abandoned operation may survive.

## 4. Register behaviour

**[R010]** `NAME0`, `NAME1`, `VERSION` return their constants on every read cycle, in
every state, including under reset and during a compression.

**[R011]** `BLOCK0..BLOCK15` behave as 16 independent 32-bit read/write registers:
a value written to `BLOCKi` is returned by a subsequent read of `BLOCKi` unchanged,
and reads have no side effects.

**[R012]** A block compression does not modify the `BLOCK` registers. After a
command completes, reading `BLOCK0..15` must still return whatever the host last
wrote there.

**[R013]** The `BLOCK` registers may be rewritten **while a compression is in
progress**, and doing so must not affect the compression in flight. The module
captures the block contents at the moment the command is accepted; a host may
therefore load the next block during the current block's compression. This is the
intended pipelined usage.

**[R014]** `DIGEST0..DIGEST7` are read-only and hold their value indefinitely while
the module is idle. Reading them repeatedly, or reading other registers in between,
must not change them. They change only as the result of a completed command.

**[R015]** Writes to `NAME0`, `NAME1`, `VERSION`, `STATUS`, the `DIGEST` range, and
any unmapped address are silently ignored: no register changes and `error` stays 0.

**[R016]** Reads of any address outside the mapped set (`interface.md` §3) return
`0x00000000`.

**[R017]** `read_data` reads `0x00000000` on any cycle in which `cs = 0`, and on any
cycle in which `we = 1`.

**[R018]** `error` is constant `1'b0`. No sequence of accesses this contract permits,
and no sequence it declares illegal, may cause `error` to become 1 or X.

## 5. Command and completion protocol

This is the part a host depends on most, so it is stated as an explicit, observable,
timing-bounded contract.

### 5.1 Issuing a command

**[R019]** A command is issued by a single write cycle to `CTRL` (`0x08`) with
`init` (bit 0) or `next` (bit 1) set. The command is accepted on the rising `clk`
edge at the end of that write cycle. Call that edge **edge 0**; bus cycles are
numbered from it by the normative anchor in §5.2 (cycle 0 is the bus cycle
immediately *following* edge 0, not the write cycle itself).

**[R020]** `init` and `next` are single-cycle commands. One `CTRL` write produces
exactly one compression. They must not latch: on every cycle after cycle 0, reading
`CTRL` must return `init = 0` and `next = 0` (bits 0 and 1 clear), with bit 2 still
showing the selected mode.

**[R021]** `init` compresses the block starting from the initial hash value of the
mode selected by bit 2 of the same write (§2.2). `next` compresses the block starting
from **the chaining value `H_0..H_7` produced by the immediately preceding accepted
command** (§2, [R029]) — all eight words of it. A host hashes an `n`-block message
with one `init` for block 0 followed by `n-1` `next` commands.

In SHA-256 mode that starting value is exactly what `DIGEST0..7` read back. In SHA-224
mode `DIGEST0..6` read it back, and the eighth word carried into the next command is
still the true `H_7` of §2 regardless of what `DIGEST7` reads — see [R032], which
frees the *readback* value of `DIGEST7` but not the chaining value. A `next` issued
when there is no preceding accepted command is out of contract ([R038]).

**[R022]** Every `CTRL` write updates the mode bit from `write_data[2]`,
unconditionally — including a write with `init = next = 0`, and including a write that
issues a command. There is no mode write-enable. `mode` retains its value across
commands and is only changed by a `CTRL` write or by reset.

### 5.2 Completion timing — the observable window

**[R023]** After cycle 0, the module must be observably busy and then observably
done, as follows.

*Cycle numbering — normative anchor.* Number the rising `clk` edges from the accepting
edge of [R019]: the accepting edge is **edge 0**, the next rising edge is edge 1, and
so on. **Cycle `n`** is the bus cycle whose sampling point lies between edge `n` and
edge `n+1`. So cycle 0 is the bus cycle immediately following the accepting edge,
cycle 1 the one after that, and a read performed in cycle `n` observes the state the
module holds between edge `n` and edge `n+1` (`interface.md` §4, [R033]). There is no
off-by-one freedom here: a read whose `read_data` is sampled after edge 4 and before
edge 5 is a read **at cycle 4**.

* **Quiet window.** At cycle 4, a read of `STATUS` must return exactly
  `0x00000000`: both `ready` and `valid` deasserted. An accepted command must
  therefore have visibly cleared `ready`, and cleared any previous operation's
  `valid`, by cycle 4 at the latest.
* **Completion window.** Let `L` be the first cycle at or after cycle 4 at which a
  read of `STATUS` returns exactly `0x00000003` — `ready = 1` **and** `valid = 1`
  together. `L` must exist and must satisfy `5 <= L <= 80`. (`L >= 5` follows from
  the quiet window: cycle 4 reads `0x00000000`, so the earliest cycle at which this
  command's completion can be observed is cycle 5.) From cycle `L` the `DIGEST`
  registers hold the result of *this* command (§6).
* **Cycles 0 .. 3 are outside the contract.** This contract makes no statement about
  what a `STATUS` read returns at cycle 0, 1, 2 or 3: any of `0x0`, `0x1`, `0x2` or
  `0x3` is permitted there, and in particular an implementation may still be showing
  the *previous* operation's `ready` and/or `valid`. That freedom is deliberate — it
  is what allows the status path to sit one or more register stages behind the
  compression engine — and it is exactly why the mandated handshake ([R024]) does not
  look at `STATUS` before cycle 4.
* **Stability from `L`.** From cycle `L` until the next command is accepted, every
  read of `STATUS` must return exactly `0x00000003`, and `DIGEST` must keep this
  command's result. `STATUS` must not read `0x00000003` at cycle `L` and then fall
  back to a busy value without an intervening accepted command. This clause assumes
  the host issued no `CTRL` write with `init` or `next` set in the part of the busy
  window that [R039] leaves out of contract (cycles 4 .. `L - 1`); such a write may be
  taken as a command, and then `STATUS` and `DIGEST` afterwards are not defined by
  this contract. A `CTRL` command write in cycles 0 .. 3 does **not** create that
  exception — [R037] keeps this clause normative across it.

**[R024]** A host that follows §5.2 — issue the command, let cycles 0 .. 3 pass
unexamined, then read `STATUS` from cycle 4 onwards until it reads `0x00000003`, writing
no further `init`/`next` command to `CTRL` from cycle 4 until then ([R039]; such a write
in cycles 0 .. 3 is harmless, [R037]) — must
be correct with no other synchronisation, and the first `0x00000003` it sees is the
completion of *this* command, never a stale value from the previous one. This is the
only completion handshake; there is no interrupt, no busy-wait counter to program, and
no fixed latency the host is expected to know.

**[R025]** While a command is in progress, reads of `NAME0`/`NAME1`/`VERSION`,
`CTRL`, `STATUS` and `BLOCK` remain legal and must behave as specified. Reads of
`DIGEST` during a compression are legal but return an unspecified value; only the
values read at or after cycle `L` ([R023]) are part of the contract.

### 5.3 Issuing the next command

**[R026]** A new command may be issued on any cycle at or after `L`, the cycle at
which `STATUS` first reads `0x00000003` ([R023]). It must be accepted normally, and
§5.2 applies again from its own cycle 0.

**[R037] A `CTRL` command write in the first cycles of a command in flight does not
disturb it.** A `CTRL` write with `init` and/or `next` set on any cycle from cycle 0 to
cycle 3 of a command already in flight ([R023]) — that is, on a cycle strictly before
the mandated quiet read at cycle 4, where the module is still required to be
observably busy — **does not issue a command**. Observably:

1. The in-flight command still completes exactly as §5.2 requires, at its own `L`,
   and the `DIGEST` value it produces is exactly the one it would have produced had
   that write not happened ([R029]).
2. No second compression results from that write. After the in-flight command's `L`,
   `STATUS` keeps reading `0x00000003` and `DIGEST` keeps holding that command's
   result until the host issues a command that *is* accepted ([R026]).
3. The mode bit **is** still updated from `write_data[2]` by that write, because
   [R022] has no exception for a busy module: a later read of `CTRL` returns the newly
   written mode. The new mode selects the initial hash value of the next accepted
   `init`; it has no effect on the compression in flight.

This is the guarantee a host actually needs from this case: it may follow a command
immediately — in the same run of back-to-back bus cycles ([R027]) — with a `CTRL` write
that selects the mode for the *next* block, and neither the completion nor the digest
of the command just issued is affected.

**[R039] Later in the busy window a `CTRL` command write is out of contract.** For a
`CTRL` write with `init` and/or `next` set on any cycle from cycle 4 to cycle `L - 1`
of a command in flight (only cycle 4 for an implementation whose `L` is 5), this
specification makes **no statement** about whether the
write issues a command: an implementation may drop it, or may accept it as a new
command and thereby lose the compression in flight. Nothing else is promised in that
window either — after such a write `STATUS` may fall back to a busy value and `DIGEST`
may change (which is why [R023]'s stability clause and [R024] are both scoped to a host
that issues no such write). The only constraints kept are the ones that apply to any
out-of-contract write, as in [R028] and [R038]: `error` must stay deasserted, the module
must not enter a state it cannot leave, and once `STATUS` next reads `0x00000003` a
command issued from there must behave exactly as §5.2 and §6 require. No conforming host
issues such a write: it issues its next command at or after `L` ([R026]), and the only
mid-flight command write it may rely on is one in cycles 0 .. 3 ([R037]).

[R022] holds in **both** windows: every `CTRL` write updates the mode bit from
`write_data[2]`, whether or not it issues a command.

Scope note: [R037] and [R039] govern the window of a command that has already been
accepted. The 1–2 cycle window after reset deassertion is governed by [R008] instead —
the host waits until `STATUS` reads `0x00000001`, and this contract does not define the
effect of a `CTRL` command write issued before that point.

### 5.4 Back-to-back and idle bus

**[R027]** Bus cycles may be issued back to back with `cs` held high, one access per
clock period, in any mix of reads and writes to any legal addresses; a `CTRL` write
that sets `init` or `next` while a command is in flight is a legal *access* — it is
never an error and never desynchronises the bus — but as a *command* its effect is
fixed by [R037] only in cycles 0 .. 3 (it is ignored as a command) and is left
undefined by [R039] from cycle 4 to cycle `L - 1`. Leaving the bus idle (`cs = 0`) for
any number of cycles must not change any register, must not issue a command, and must
not affect an in-flight compression.

### 5.5 Illegal command — declared out of contract

**[R028]** A `CTRL` write with **both** bit 0 and bit 1 set is **not a legal
command**. This specification does not define its effect; an implementation may do
anything except assert `error` or enter a state it cannot leave. No conforming host will
issue such a write. This is independent of [R037]: a both-bits-set write is not a legal
command whether the module is idle or busy.

**[R038] `next` with no preceding accepted command — declared out of contract.** A
`next` command is defined only relative to the chaining value produced by the
immediately preceding accepted command ([R021]). A `next` issued when no command has
been accepted since the last `reset_n` assertion — equivalently, a `next` issued while
`STATUS` reads `ready = 1, valid = 0` — has **no defined starting value and no defined
result**. This specification does not define what `DIGEST0..7` hold afterwards. An
implementation may do anything except assert `error` or enter a state it cannot leave;
after such a write, a subsequent `init` must still behave exactly as [R008]/[R021]
require. No conforming host issues such a write: every message begins with `init`.

## 6. Digest results

**[R029]** From cycle `L` of a command ([R023]) — the first cycle at or after cycle 4
at which `STATUS` reads `0x00000003` — `DIGEST0..DIGEST7` hold the chaining value
`H_0..H_7` produced by that block's compression (§2), with `DIGEST0` the most
significant word.

**[R030]** For a multi-block message, the value in `DIGEST` after each block is that
block's intermediate chaining value, and the following `next` command starts from that
block's chaining value `H_0..H_7` ([R021]). Intermediate chaining values are part of
the observable contract, not just the final digest: after every block of a multi-block
message, `DIGEST0..7` (SHA-256) or `DIGEST0..6` (SHA-224) must hold that block's
intermediate value, and the next block's result must be the one obtained by
compressing it from the full true `H_0..H_7`.

**[R031] SHA-256 result.** In SHA-256 mode the 256-bit digest of the final block is
`DIGEST0 ‖ DIGEST1 ‖ … ‖ DIGEST7`, all eight words specified.

**[R032] SHA-224 result — the `DIGEST7` *readback* is unspecified.** In SHA-224 mode
the 224-bit result is `DIGEST0 ‖ DIGEST1 ‖ … ‖ DIGEST6`, seven words. The contract
makes **no statement** about the value a read of `DIGEST7` returns in SHA-224 mode:
any value there is acceptable, and the eighth word of the readback is not part of the
contract. `DIGEST0..6` *are* fully specified in SHA-224 mode, including for
intermediate blocks of a multi-block SHA-224 message.

Here the result mode is the mode sampled by the accepted command that produced
the readable digest, not the current CTRL.MODE register. Updating CTRL.MODE,
including an ignored command write during an in-flight compression, cannot
change the mode or any specified word of that compression's result. A SHA-256
result therefore retains its specified DIGEST7 even after CTRL.MODE is changed
to SHA-224; a SHA-224 result retains its DIGEST7 readback freedom after CTRL.MODE
is changed to SHA-256. The full internal chaining value remains specified.

This freedom applies to the `DIGEST7` **readback path only — it is not a freedom in
the chaining value.** The eighth word of the chaining value, `H_7`, is fully
determined by §2 in both modes, and a following `next` must start from that true `H_7`
([R021], [R030]) — not from whatever `DIGEST7` happens to read. So an implementation
that lets `DIGEST7` read as zero, as an all-ones pattern, or as the previous message's
word in SHA-224 mode is conforming, but only if the true `H_7` is still what the next
block is compressed from; otherwise `DIGEST0..6` of the following block would be
wrong, which [R030] forbids. Multi-block SHA-224 messages are therefore fully in
contract, and every word of their intermediate `DIGEST0..6` is normative.

## 7. Reference values

Two published FIPS 180-4 example vectors, for checking an implementation by hand.
Both are single-block messages, so each is one `init` command with the padded block in
`BLOCK0..15`.

Message `"abc"` (3 bytes). Padded block:

```
BLOCK0..15 = 61626380 00000000 00000000 00000000 00000000 00000000 00000000 00000000
             00000000 00000000 00000000 00000000 00000000 00000000 00000000 00000018
```

* SHA-256 (`CTRL <= 0x5`) → `DIGEST0..7 =`
  `ba7816bf 8f01cfea 414140de 5dae2223 b00361a3 96177a9c b410ff61 f20015ad`
* SHA-224 (`CTRL <= 0x1`) → `DIGEST0..6 =`
  `23097d22 3405d822 8642a477 bda255b3 2aadbce4 bda0b3f7 e36c9da7` (`DIGEST7`
  unspecified)

## 8. Timing target and performance metric

The design is synthesised for the sky130hd platform. Its figures of merit are
effective clock period, cycles per block, area and power. The performance figure of
merit is **[R034]**

```
perf_ns = effective_clock_period_ns  x  (average clock cycles per block compression)
```

where the cycle count for one block is `L` exactly as defined in [R023] — the first
cycle at or after cycle 4 at which `STATUS` reads `0x00000003`, with cycles numbered
from the accepting edge by the anchor in §5.2. **Lower `perf_ns` is better.** Both factors are in play: shortening the critical path
and reducing the number of cycles per block each improve `perf_ns`, and trading one
against the other is a legitimate design decision.

The completion window of `[5, 80]` cycles in [R023] is the full range the contract
permits. Any value in that range is a conforming implementation.

**[R035]** Clock and I/O constraints are supplied to the flow in `constraint.sdc`; the
timing grade for this design is a 25.9 ns clock period.

## 9. Notes on scope

**[R036]** Scope is limited to the following.

* Only the module described in `interface.md` is in scope. No bus-protocol wrapper
  (AXI, Wishbone, streaming) is required or wanted.
* No padding logic is required or wanted ([R001]).
* No message-length counter, no multi-message interleaving, and no key or HMAC
  handling is in scope.
* `error` exists on the port list but is a constant ([R018]); do not build error
  detection behind it.
