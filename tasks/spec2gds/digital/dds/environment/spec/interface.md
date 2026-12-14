# `sine_dds` — Interface Specification (frozen)

This file fixes the module boundary. Nothing here is negotiable: the
grading flow instantiates your design by these names, with these
directions and widths, with no parameter overrides. The behaviour behind
this boundary is specified in `/app/spec/functional.md`.

Requirement IDs (`Rnnn`) used below are defined in
`/app/spec/functional.md` sect. 11.

---

## 1. Module and configuration

The top-level module name is **`sine_dds`** (R001).

The design is a **direct digital synthesiser**: a phase accumulator that
advances by a programmable phase increment once per accepted output
sample, feeding a sine/cosine generator that emits a quadrature pair —
`i` (cosine) and `q` (sine) — as two 16-bit signed samples.

The graded configuration is the following set of values (R004):

| Name | Value | Meaning |
|---|---|---|
| `PHASE_WIDTH` | `32` | width of the phase accumulator and of both phase input ports, in bits |
| `OUTPUT_WIDTH` | `16` | width of each output sample, in bits |
| `INITIAL_PHASE` | `0` | accumulator content after reset |
| `INITIAL_PHASE_STEP` | `0` | phase-increment register content after reset |

You may expose these as Verilog `parameter`s with exactly these
defaults, or hard-code the values. Both are acceptable, because:

* the testbench instantiates `sine_dds` with **no parameter overrides**,
  so only the defaults above are ever exercised; and
* your RTL is synthesised to a gate-level netlist, and a netlist carries
  no parameters at all.

If you do parameterise, the design must still elaborate correctly at the
defaults above. Do not add parameters that change the port list, and do
not add ports beyond the table in sect. 2.

## 2. Port table

All widths below are the concrete widths at the graded configuration.
`[n:0]` ranges are little-endian with bit 0 the least significant.

| Port | Dir | Width | Type | Description |
|---|---|---|---|---|
| `clk` | in | 1 | wire | Clock. All state updates on the **rising** edge (R002). |
| `rst` | in | 1 | wire | **Active-high, synchronous** reset (R003, R020). |
| `input_phase_tdata` | in | 32 | wire `[31:0]` | Phase to load into the accumulator, **unsigned** (R005). |
| `input_phase_tvalid` | in | 1 | wire | Phase-load stream valid: a phase is being offered. |
| `input_phase_tready` | out | 1 | wire | Phase-load stream ready (R012). |
| `input_phase_step_tdata` | in | 32 | wire `[31:0]` | Phase increment per output sample, **unsigned** (R006). |
| `input_phase_step_tvalid` | in | 1 | wire | Phase-increment stream valid: an increment is being offered. |
| `input_phase_step_tready` | out | 1 | wire | Phase-increment stream ready (R013). |
| `output_sample_i_tdata` | out | 16 | wire `[15:0]` | In-phase (**cosine**) sample, two's-complement **signed** (R007). |
| `output_sample_q_tdata` | out | 16 | wire `[15:0]` | Quadrature (**sine**) sample, two's-complement **signed** (R008). |
| `output_sample_tvalid` | out | 1 | wire | Output stream valid (R011). |
| `output_sample_tready` | in | 1 | wire | Output stream ready: the consumer accepts this cycle (R014). |

Port declaration order in the source is free; the testbench connects by
name. The names themselves are not free.

Reference declaration (the widths written out, for unambiguity):

```verilog
module sine_dds (
    input  wire        clk,
    input  wire        rst,

    input  wire [31:0] input_phase_tdata,
    input  wire        input_phase_tvalid,
    output wire        input_phase_tready,

    input  wire [31:0] input_phase_step_tdata,
    input  wire        input_phase_step_tvalid,
    output wire        input_phase_step_tready,

    output wire [15:0] output_sample_i_tdata,
    output wire [15:0] output_sample_q_tdata,
    output wire        output_sample_tvalid,
    input  wire        output_sample_tready
);
```

The three handshake outputs `input_phase_tready`,
`input_phase_step_tready` and `output_sample_tvalid` are shown as `wire`
because one of them, `input_phase_tready`, needs a combinational path
from `output_sample_tready` (R012); the other two are constants (R011,
R013). Net type is free for **every** output above (`wire`, or `reg` from
an `always` block), provided `/app/spec/functional.md` sect. 5 and 7 hold.

## 3. Clock and reset

* `clk` is the single clock. There is no second clock domain, no gated
  clock, and no negative-edge-triggered state (R002).
* `rst` is **active high** and **synchronous**: it takes effect on a
  rising `clk` edge and requires at least one such edge while `rst` is
  high (R003, R020). Equivalently — and this is the observable form of
  the same rule — an interval during which `rst` is high but which
  contains no rising `clk` edge must leave the state untouched. This is
  checked; see `/app/spec/functional.md` sect. 4.
* The post-reset state and the status of the outputs during and
  immediately after reset are specified in `/app/spec/functional.md`
  sect. 4 — including which of them are free in value but still fixed in
  timing (R017, R018, R019). Reset mid-stream is specified there (R021).

## 4. Data-type conventions

* `input_phase_tdata` and `input_phase_step_tdata` are 32-bit
  **unsigned** values (R005, R006). They are phase quantities in units
  of a full turn divided by `2**32`; there is no sign bit and no
  saturation. All phase arithmetic is modulo `2**32`, wrapping (R016).
* `output_sample_i_tdata` and `output_sample_q_tdata` are each a 16-bit
  two's-complement **signed** integer (R007, R008). The reachable range
  is `-32767 .. +32767`; the amplitude scale is `2**15 - 1 = 32767`
  (R009). `-32768` is never a required output value.
* `output_sample_i_tdata` carries the **cosine** and
  `output_sample_q_tdata` carries the **sine** of the same phase, in
  that assignment (R007, R008). They are not interchangeable.

## 5. Streaming interfaces

There are three streams, all in the AXI-Stream style: a transfer
completes on a rising `clk` edge at which that stream's `valid` and
`ready` are both high.

| Stream | Direction | Ports |
|---|---|---|
| phase load | into the design | `input_phase_tdata` / `tvalid` / `tready` |
| phase increment | into the design | `input_phase_step_tdata` / `tvalid` / `tready` |
| output samples | out of the design | `output_sample_i_tdata`, `output_sample_q_tdata` / `tvalid` / `tready` |

The exact combinational relationship required between these streams —
including the three rules that make this design's handshake specific,
R011, R012 and R013 — is normative and is specified in
`/app/spec/functional.md` sect. 7. Read that section before implementing
the handshake: the required behaviour is **not** a set of three
independent AXI-Stream ports, and it deliberately requires a
combinational path from an input to an output that a strict AXI-Stream
slave would not have.

There are no `tlast`, `tkeep`, `tuser`, `tstrb` or `tid` sidebands on
any stream, and no byte-enable semantics. The output stream carries
exactly one `(i, q)` pair per transfer, on two separate data ports that
transfer together under one shared `tvalid` / `tready` pair.
