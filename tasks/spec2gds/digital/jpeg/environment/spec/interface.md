# Interface contract — `jpeg_encoder`

This file freezes the module boundary. It is normative: the grading
testbench instantiates the module by this name and connects it by these
port names. A design that renames the module, renames a port, changes a
port width or changes a port direction cannot be graded at all.

## 1. Module

```verilog
module jpeg_encoder(
    clk,
    ena,
    rst,
    dstrb,
    din,
    qnt_val,
    qnt_cnt,
    size,
    rlen,
    amp,
    douten
);
```

The module must be self-contained: everything it needs must be inside the
files you deliver. No external memory, no external table file, no
simulation-only construct that a synthesis tool would drop.

## 2. Ports

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `clk` | in | 1 | Single clock. Every register in the design is clocked by the rising edge of `clk`. There is no second clock and no clock divider. |
| `ena` | in | 1 | Clock enable, active high. When `ena` is low at a rising edge of `clk`, no state in the design may change. See §4. |
| `rst` | in | 1 | Reset, **active low**, asserted asynchronously. See §5. |
| `dstrb` | in | 1 | Data strobe, active high for one enabled cycle. Marks the cycle *before* the first sample of a block. See §6. |
| `din` | in | 8 | Sample input, two's-complement signed, range −128 … +127. One sample per enabled cycle. |
| `qnt_val` | in | 8 | Quantisation divisor, unsigned, range 1 … 255. Read back from an external table; see §7. |
| `qnt_cnt` | out | 6 | Address into the external quantisation table. See §7. |
| `size` | out | 4 | Symbol field: coefficient category, 0 … 11. |
| `rlen` | out | 4 | Symbol field: zero run length, 0 … 15. |
| `amp` | out | 12 | Symbol field: amplitude bits. Bit 11 is always 0; the value never exceeds 2047. |
| `douten` | out | 1 | Output symbol valid, active high for one enabled cycle per symbol. |

`din` is declared `[7:0]`, `qnt_val` `[7:0]`, `qnt_cnt` `[5:0]`,
`size` `[3:0]`, `rlen` `[3:0]`, `amp` `[11:0]`.

## 3. Symbol output

A symbol is the triple (`rlen`, `size`, `amp`). The triple is valid, and
is consumed by the grader, exactly in those enabled cycles in which
`douten` is high. At most one symbol is presented per enabled cycle.

In cycles where `douten` is low, `rlen`, `size` and `amp` are
unconstrained in value: nothing reads them and they may hold, change or
be driven from partial internal state. `douten` itself is constrained in
every enabled cycle — see §5 for reset and §8 for idle.

## 4. Clock enable

`ena` is a true global clock enable. When `ena` is low at a rising edge
of `clk`, no register in the design changes value. What that has to mean
observably: whatever appears on `qnt_cnt`, `size`, `rlen`, `amp` and
`douten` in the next *enabled* cycle must be exactly what would have
appeared there had `ena` never gone low. The values driven on those
outputs during a disabled cycle are unconstrained; nothing reads them.

A cycle in which `ena` was high at the rising edge of `clk` is called an
**enabled cycle**. Everything else in this contract — latencies,
spacings, "the next cycle" — is counted in enabled cycles only. Holding
`ena` low for an arbitrary number of cycles anywhere, including in the
middle of a sample block and in the middle of an output burst, must be
indistinguishable from not holding it low at all: the same symbols in the
same order, separated by the same number of enabled cycles.

`rst` is never asserted while `ena` is low; that combination is not graded.

## 5. Reset

`rst` is active low and may fall at any point within a cycle.

* While `rst` is low, `douten` must be low, whatever the design was doing.
  The grading testbench asserts `rst` with `ena` high and samples `douten`
  on every falling clock edge from the first one after assertion, requiring
  `1'b0` — not `1'bx`. This is checked on a gate-level netlist, where
  registers start unknown, so the register that drives `douten` (and any
  register in its cone that could make it unknown) must be reset.
* `rst` must be asserted low at least once before the first block. The
  testbench asserts it for several cycles at time zero and asserts it
  again mid-run.
* After `rst` is released, the design must be ready to accept a block
  strobe. The testbench presents the first `dstrb` a few enabled cycles
  after release; see §6 for the guarantee it gives.
* Values of `qnt_cnt`, `size`, `rlen` and `amp` immediately after reset
  are not constrained.

Reset abandons every incomplete block. No further symbol from an
abandoned block may be emitted after reset release; a new strobe begins
a new independent block. Symbols already emitted before reset are not
retracted. The table-change rule in section 7 treats abandoned blocks
as no longer outstanding.

## 6. Block input protocol

One block is 64 samples. The sequence for one block is:

1. `dstrb` is high for exactly one enabled cycle. `din` is not yet part
   of the block in that cycle.
2. In each of the following 64 enabled cycles, `din` carries one sample.
   The order is raster order within the 8×8 block: sample index
   `i = 8*y + x`, with `i = 0` first and `i = 63` last, where `x` is the
   column and `y` the row.
3. `din` after the 64th sample is unconstrained.

The testbench guarantees the following about the stimulus, so a design
may rely on it:

* **First strobe after reset.** The first `dstrb` of a run arrives within
  62 enabled cycles of `rst` being released. Behaviour when a design is
  left idle for longer than that after reset without a strobe is not
  exercised and not graded.
* **Block spacing.** Consecutive `dstrb` pulses are at least 65 enabled
  cycles apart. 65 is the minimum, and it *is* exercised: strobe, 64
  samples, then immediately the next strobe. A design must accept blocks
  presented at that rate, back to back, without dropping or corrupting
  either block's symbol stream.
* `dstrb` is never high for more than one consecutive enabled cycle.

## 7. Quantisation table port

The quantisation divisors are not inside the design. They live in an
external table which the design addresses:

* `qnt_cnt` is the table address the design presents.
* `qnt_val` is the table value that comes back.

The table is modelled as a synchronous ROM in the same clock domain,
sharing the same clock enable. Formally: in every enabled cycle,

```
qnt_val(this cycle) = table[ qnt_cnt(previous enabled cycle) ]
```

so there is exactly one enabled cycle of read latency, and a value read
during a disabled stretch does not change.

The table is indexed by **zig-zag position**: `table[k]` is the divisor
for the coefficient at zig-zag position `k`, `k = 0 … 63`, with `k = 0`
the DC coefficient. The design must therefore present, for each block,
the address of every coefficient it is about to quantise. Divisors differ
from position to position and differ from block to block: a design that
freezes `qnt_cnt`, or that embeds a fixed table instead of reading the
port, fails.

The table contents are stable from the accepting edge of a block's
`dstrb` through the enabled cycle carrying that block's last output
symbol. All simultaneously outstanding blocks use the same table.
Blocks with that table may still arrive every 65 enabled cycles.
The environment may replace the table only after every previously
accepted block has completed, or has been abandoned by reset, and before
the next block's accepting edge. The replacement is made between clock
edges; the registered ROM returns the new contents after its next enabled
edge. A design must not rely on a particular internal quantiser schedule
to determine when the table changes. No per-block table tag or overlapping
table epochs are provided by this interface.

Every one of the 64 addresses must appear on `qnt_cnt` at some point in a
run; the grading testbench checks that the union of observed addresses is
the full range 0 … 63.

`qnt_val` is in 1 … 255. The value 0 is never presented and a design need
not handle it.

## 8. Idle behaviour

Outside a block's symbol burst `douten` must be low in every enabled cycle.
Concretely:

* between reset release and the first symbol of the first block,
* after the last symbol of a block and before the first symbol of the
  next one,
* and after the last block of a run, indefinitely,

`douten` must stay low. The grading testbench keeps sampling for 300
enabled cycles after the last expected symbol and fails the run if any
further symbol appears. The latency ceiling that goes with it is in §9.

## 9. What is free

* Latency, up to one ceiling: a block's last symbol must be presented no
  later than **240 enabled cycles** after the cycle in which that block's
  `dstrb` was sampled. Under it the choice is yours, and it is measured.
* All internal structure: how the transform is factored, how many
  multipliers there are, how the divide is implemented, how the symbol
  coder is pipelined, whether any of it is shared across coefficients.
* The values of `size`, `rlen`, `amp` in cycles where `douten` is low.
* The values of all outputs except `douten` while `rst` is low.

## 10. What is not free

* Module name, port names, port widths, port directions (§1, §2).
* The single-clock, single-enable, active-low-reset structure (§4,
  §5).
* The block input protocol and the rates in §6.
* The external-table contract in §7, including the one-cycle read
  latency and the zig-zag indexing.
* The symbol values and their order, which are defined in
  `/app/spec/functional.md`.
* `douten` low during reset (§5) and when idle (§8).
* The per-block latency ceiling of §9.
