# Functional contract — baseline JPEG entropy-symbol encoder

`jpeg_encoder` turns one 8×8 block of signed 8-bit samples into the
baseline-JPEG entropy symbol stream for that block: a sequence of
(run-length, category, amplitude) triples in the sense of ITU-T Rec. T.81
(JPEG), Annex F. The module boundary is frozen in
`/app/spec/interface.md`; this file defines the values it must produce.

The arithmetic below is exact and integer-only. It is not "a DCT to
within rounding" — it is a specific fixed-point pipeline, and the grader
compares every symbol bit for bit. There is no tolerance.

## 1. Pipeline

For each block, in order:

1. **Forward transform** (§2) — 64 samples in, 64 twelve-bit signed
   coefficients out.
2. **Zig-zag reorder** (§3) — the 64 coefficients are consumed in
   zig-zag scan order.
3. **Quantisation** (§4) — each coefficient is divided by the divisor
   for its zig-zag position, read from the external table, giving an
   eleven-bit signed value.
4. **Category and amplitude** (§5) — each quantised value becomes a
   `size` / `amp` pair.
5. **Run-length symbol stream** (§6) — zero runs are counted, ZRL and
   end-of-block symbols are inserted, and one symbol per enabled cycle
   is presented.

Stages 1–4 are pure functions of the block and the divisors. Only stage 5
has state that spans coefficients.

## 2. Forward transform

### 2.1 Definition

Let `s(x,y)` be the sample at column `x`, row `y`, `0 ≤ x,y ≤ 7`, as a
signed integer in −128 … +127. For each output frequency `(u,v)`,
`0 ≤ u,v ≤ 7`:

```
S(u,v) = sum over x = 0..7, y = 0..7 of  c(u,v,x,y) * s(x,y)
d(u,v) = S(u,v) >> 10                     (arithmetic shift, rounds toward -inf)
```

`c(u,v,x,y)` is an eleven-bit signed constant defined in §2.2. `S(u,v)`
is an exact integer sum — no intermediate rounding, no saturation, no
truncation between products. Over the whole input space

```
-2097152  ≤  S(u,v)  ≤  2088960          i.e. -2^21 ≤ S < 2^21
   -2048  ≤  d(u,v)  ≤     2040
```

so a 22-bit two's-complement accumulator is exactly wide enough and
`d(u,v)` fits a 12-bit signed value. An implementation that wraps a
narrower accumulator is wrong on the extremes; the grader exercises them
(all-samples-−128 and all-samples-+127 blocks are in the suite).

`>> 10` is an arithmetic right shift of the two's-complement sum:
`S = -1` gives `d = -1`, `S = -1024` gives `d = -1`, `S = -1025` gives
`d = -2`. It is *not* a divide-and-truncate-toward-zero.

### 2.2 The coefficient constants

`c(u,v,x,y)` is the 8×8×8×8 table of the pinned fixed-point transform.
Mathematically it is the eleven-bit truncation of

```
2^30 * cos((2x+1) * u * pi / 16) * cos((2y+1) * v * pi / 16)
```

with the DC normalisation folded in as `cos(4*pi/16)` for `u = 0` (and
likewise for `v = 0`), truncated by an arithmetic shift of 21 bits. It is
given here as data, in three parts, because it must be reproduced
exactly.

**Part 1 — the folded cosine index.** Define `G(u,x)`, a signed integer
in −7 … +7:

| `u` | x=0 | x=1 | x=2 | x=3 | x=4 | x=5 | x=6 | x=7 |
|---|---|---|---|---|---|---|---|---|
| 0 | +4 | +4 | +4 | +4 | +4 | +4 | +4 | +4 |
| 1 | +1 | +3 | +5 | +7 | -7 | -5 | -3 | -1 |
| 2 | +2 | +6 | -6 | -2 | -2 | -6 | +6 | +2 |
| 3 | +3 | -7 | -1 | -5 | +5 | +1 | +7 | -3 |
| 4 | +4 | -4 | -4 | +4 | +4 | -4 | -4 | +4 |
| 5 | +5 | -1 | +7 | +3 | -3 | -7 | +1 | -5 |
| 6 | +6 | -2 | +2 | -6 | -6 | +2 | -2 | +6 |
| 7 | +7 | -5 | +3 | -1 | +1 | -3 | +5 | -7 |

For `u >= 1`, `G(u,x)` is the usual cosine symmetry folding of
`(2x+1)*u mod 32` onto the first octant, carrying the sign that folding
picks up. The `u = 0` row is not that folding: it is `+4` throughout,
because the DC normalisation `1/sqrt(2)` equals `cos(4*pi/16)`.

**Part 2 — the magnitude table.** Let `p = |G(u,x)|` and `q = |G(v,y)|`;
both are in 1 … 7. Define `M(p,q)`:

| | q=1 | q=2 | q=3 | q=4 | q=5 | q=6 | q=7 |
|---|---|---|---|---|---|---|---|
| p=1 | 492 | 463 | 417 | 355 | 278 | 192 | 97 |
| p=2 | 463 | 437 | 393 | 334 | 262 | 181 | 92 |
| p=3 | 417 | 393 | 353 | 301 | 236 | 162 | 83 |
| p=4 | 355 | 334 | 301 | 256 | 201 | 138 | 70 |
| p=5 | 278 | 262 | 236 | 201 | 158 | 108 | 55 |
| p=6 | 192 | 181 | 162 | 138 | 108 | 74 | 38 |
| p=7 | 97 | 92 | 83 | 70 | 55 | 38 | 19 |

`M(p,q) = floor(512 * cos(p*pi/16) * cos(q*pi/16))`, and `M` is
symmetric.

**Part 3 — the sign rule.** With `a = G(u,x)`, `b = G(v,y)`,
`p = |a|`, `q = |b|`:

```
if (u,v) == (4,4):   c = E(x,y)          -- the table below
else if a*b > 0:     c =  M(p,q)
else:                c = -(M(p,q) + 1)   -- except (p,q) == (4,4),
                                         -- where c = -256, not -257
```

The `+1` on the negative branch is not a mistake: the constants are the
arithmetic-shift truncation of a scaled cosine product, and truncation of
a negative value rounds away from zero, so a negative constant is one
larger in magnitude than its positive counterpart. `(p,q) = (4,4)` is the
one product that is exactly representable (`cos(pi/4)^2 = 1/2`), so it
does not pick up the extra LSB.

**The (4,4) exception table.** For `(u,v) = (4,4)` only, the pinned
constants deviate from the rule above by one LSB in sixteen of the
sixty-four positions. They are given explicitly; `E(x,y)` is:

| | x=0 | x=1 | x=2 | x=3 | x=4 | x=5 | x=6 | x=7 |
|---|---|---|---|---|---|---|---|---|
| y=0 | +255 | -256 | -256 | +256 | +255 | -256 | -256 | +256 |
| y=1 | -256 | +256 | +255 | -256 | -256 | +256 | +255 | -256 |
| y=2 | -256 | +255 | +255 | -256 | -256 | +256 | +255 | -256 |
| y=3 | +256 | -256 | -256 | +256 | +255 | -256 | -256 | +256 |
| y=4 | +255 | -256 | -256 | +255 | +255 | -256 | -256 | +256 |
| y=5 | -256 | +256 | +256 | -256 | -256 | +256 | +255 | -256 |
| y=6 | -256 | +255 | +255 | -256 | -256 | +255 | +255 | -256 |
| y=7 | +256 | -256 | -256 | +256 | +256 | -256 | -256 | +256 |

There is no closed form for which of these entries is 255 and which is
256. They are part of the contract as data.

### 2.3 Consequences worth knowing

* Summed over a whole block, `c` gives 16384 for `(u,v) = (0,0)`, 0 for
  `(0,4)` and `(4,0)`, −16 for `(4,4)` and −32 for every other `(u,v)`.
  So a constant block of value `v` transforms to `d(0,0) = 16*v` and
  `|d(u,v)| ≤ 4` elsewhere.
* Only 56 distinct magnitudes — 57 distinct signed values — appear over
  all 4096 constants: the 28 distinct entries of `M` and their `M+1`
  partners make 55 of them (`(p,q) = (4,4)` has no partner), plus 255.

## 3. Zig-zag order

The coefficients are consumed in zig-zag scan order, which is the order
of ITU-T T.81 Annex A, Figure A.6. Zig-zag position `k` holds the
coefficient whose natural index is `n(k) = 8*v + u`:

| | +0 | +1 | +2 | +3 | +4 | +5 | +6 | +7 |
|---|---|---|---|---|---|---|---|---|
| k=0 | 0 | 1 | 8 | 16 | 9 | 2 | 3 | 10 |
| k=8 | 17 | 24 | 32 | 25 | 18 | 11 | 4 | 5 |
| k=16 | 12 | 19 | 26 | 33 | 40 | 48 | 41 | 34 |
| k=24 | 27 | 20 | 13 | 6 | 7 | 14 | 21 | 28 |
| k=32 | 35 | 42 | 49 | 56 | 57 | 50 | 43 | 36 |
| k=40 | 29 | 22 | 15 | 23 | 30 | 37 | 44 | 51 |
| k=48 | 58 | 59 | 52 | 45 | 38 | 31 | 39 | 46 |
| k=56 | 53 | 60 | 61 | 54 | 47 | 55 | 62 | 63 |

Read the table row by row: `n(0) = 0`, `n(1) = 1`, `n(2) = 8`,
`n(3) = 16`, …, `n(63) = 63`. Position `k = 0` is the DC coefficient
`d(0,0)`; positions 1 … 63 are the AC coefficients.

## 4. Quantisation

Let `d` be the 12-bit signed coefficient at zig-zag position `k`, and let
`Q` be `table[k]`, the unsigned divisor for that position, delivered on
`qnt_val` as described in `/app/spec/interface.md` §7. Then the quantised
coefficient `z` is:

```
i  = (|d| / Q) * sign(d)        -- integer divide, truncated toward zero,
                                -- then the sign of d re-applied
r  = i          if i is even
     i + 1      if i is odd and i > 0
     i - 1      if i is odd and i < 0
z  = r >> 1                     -- arithmetic shift
```

In words: divide magnitude by divisor, truncating; re-apply the sign;
round the result away from zero to an even value; halve it. The net
effect is a divide by `2*Q` with round-half-away-from-zero on the
half-integer, which is why the halving is exact.

`z` is an eleven-bit signed value in −1024 … 1023. With `d` in
−2048 … 2040 and `Q ≥ 1`, `|i| ≤ 2048` and `|r| ≤ 2048`, so `z` never
overflows eleven bits for any divisor the interface admits.

Worked cases, all with `Q = 16`:

| `d` | `\|d\|/Q` | `i` | `r` | `z` |
|---|---|---|---|---|
| 128 | 8 | 8 | 8 | 4 |
| 143 | 8 | 8 | 8 | 4 |
| 144 | 9 | 9 | 10 | 5 |
| −144 | 9 | −9 | −10 | −5 |
| −2048 | 128 | −128 | −128 | −64 |
| 15 | 0 | 0 | 0 | 0 |

## 5. Category and amplitude

For an eleven-bit signed `z`:

```
size(z) = 0                                if z == 0
          number of significant bits of |z| otherwise
                                           (1 for |z| = 1, 2 for 2..3,
                                            3 for 4..7, ... 11 for 1024..2047)

amp(z)  = z                if z >= 0
          (z - 1) mod 2048 if z <  0
```

`size` is the JPEG coefficient category. `amp` is presented on the 12-bit
`amp` port; bit 11 is always zero.

Note what `amp` is **not**: it is not masked down to `size` bits. For a
negative `z` the full low eleven bits of `z - 1` are presented, so the
bits above bit `size-1` are all ones. A decoder would take the low `size`
bits. Examples:

| `z` | `size` | `amp` |
|---|---|---|
| 0 | 0 | 0 |
| 1 | 1 | 1 |
| −1 | 1 | 2046 |
| 4 | 3 | 4 |
| −64 | 7 | 1983 |
| −1024 | 11 | 1023 |

## 6. Symbol stream

For one block, with `z[0..63]` the quantised coefficients in zig-zag
order, the symbol sequence is built as follows.

**DC symbol.** The first symbol of every block is

```
rlen = 0,  size = size(z[0]),  amp = amp(z[0])
```

This carries the block's own quantised DC coefficient. It is **not** a
difference against the previous block's DC: this encoder does no DC
prediction, and the value is absolute. (That is a documented departure
from ITU-T T.81 Annex F, which codes DC differentially. Nothing else in
the symbol stream departs from it except the amplitude masking noted in
§5.)

**AC symbols.** Walk `k = 1 … 63`, maintaining a zero run counter `run`
that starts at 0:

* If `z[k] == 0`: increment `run`. If `run` has reached 16, emit the
  ZRL symbol `rlen = 15, size = 0, amp = 0` and reset `run` to 0.
* If `z[k] != 0`: emit `rlen = run, size = size(z[k]),
  amp = amp(z[k])`, then reset `run` to 0.

**End of block.** After position 63, if `z[63] == 0` emit the EOB symbol
`rlen = 0, size = 0, amp = 0`. If `z[63] != 0` there is no EOB symbol —
the symbol for `z[63]` ends the block.

**ZRL collapsing.** Any ZRL symbol that would be emitted with nothing but
further ZRL symbols and then an EOB between it and the end of the block
is suppressed. Equivalently: after building the sequence above, delete
trailing ZRL symbols that immediately precede an EOB, and repeat. At most
four consecutive ZRLs can occur, so at most four are deleted. A ZRL that
is followed by a real coefficient symbol is never suppressed.

Concretely, a run of zeros that reaches the end of the block produces a
single EOB and no ZRLs, however long it is; but `... (15,0,0) (3,2,x) ...`
in the middle of a block keeps its ZRL.

**Order and timing.** Symbols are presented one per enabled cycle in
which `douten` is high, in exactly the order built above, and a block's
symbols are never interleaved with another block's. The number of enabled
cycles from the block's `dstrb` to its first symbol, and between
consecutive symbols of a block, is free within the ceiling of §8.

**Symbol count.** A block therefore produces between 2 symbols (non-zero
DC, all AC zero: DC + EOB) and 64 symbols (no zero anywhere in the AC
positions and a non-zero `z[63]`: DC + 63 AC).

## 7. Input-domain precondition

**Every block presented to the encoder has a non-zero quantised DC
coefficient**, i.e. `z[0] != 0`. The grading stimulus guarantees this for
every block it presents. Behaviour on a block whose quantised DC is zero
is outside the contract, is not exercised, and is not graded.

This is a real restriction and it is stated because the pinned behaviour
in that corner is not something an independent implementation would
reproduce. Do not spend effort on it; do not let it constrain your
design.

Everything else about the input is unrestricted: any 64 samples in
−128 … +127, any divisors in 1 … 255, in any combination.

## 8. What is measured

Correctness is the symbol stream, compared in arrival order. Latency is
free up to 240 enabled cycles per block (§9 of `/app/spec/interface.md`).

```
op        = one 8x8 block, from the cycle in which its data strobe is
            sampled to the cycle in which its last symbol is presented.
L         = that span, counted in ENABLED clock cycles (cycles in which
            ena was high at the rising edge). Cycles spent with ena low
            are not counted, on either side.
```

The grader accumulates `total_op_cycles = sum of L over all blocks` and
`op_count = number of blocks`, and uses their ratio. Reducing the number
of enabled cycles between a block's strobe and its last symbol improves
the score; so does reducing area. Both are measured on a netlist taken
from a full place-and-route of your design.

Block throughput is not a separate axis: the input protocol accepts one
block every 65 enabled cycles at best (§6 of
`/app/spec/interface.md`), and that rate is fixed by the interface, not
by your design.

## 9. Self-check

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

