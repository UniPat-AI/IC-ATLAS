# Reconstruct the circuit

This circuit is a cryptographic block-cipher core.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. Submit a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact ordered interface returned by `probe info`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, experiment format and sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted DUT; the external environment is excluded.

## Power measurement

The power-only simulation installs the external driver registers at their already-defined initial binary values before procedural input replay begins. Designated external-storage responses covered by the power-only zero estimate are zero from time zero. All original input events, reset and warm-up transactions, and measurement times are retained. Internal derived-clock and latch behavior follows the cell models; this startup rule does not guarantee binary internal activity for every submission.

For power measurement only, unknown initial sequential state and designated unknown external-storage state are estimated as zero, followed by actual input-driven initialization and workload warm-up. This assumption does not affect functional tests or probe observations. A single fixed sequence of real input transactions preconditions every submitted design before each measured workload; it is identical for all submissions, and the original workload windows keep their relative timing. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

## PPA operating point

P is measured in W, A in µm², and D in ns. Area is the sum of the supplied Liberty areas of all expanded submitted cell instances. Timing uses the same submitted graph, with the Liberty wire-load model `5K_hvratio_1_1` and no placement or routing. No synthesis, optimization or remapping is performed for these measurements.

| Condition | Fixed value |
| --- | --- |
| Library corner | Supplied Nangate45 typical: TypTyp, process 1.00, 1.10 V, 25 °C. |
| Units | Timing: ns. I/O capacitance below: pF. The Liberty native capacitance unit is 1 fF. |
| Clock transition | 0.05 ns on every declared clock. |
| Nonclock input transition | 0.05 ns. |
| Output load | 0.01 pF per output bit (10 fF). |
| Normalization period Tref | 50 ns. |

Clock waveform entries are phase offsets modulo the period. A second offset that wraps to zero is in the following period. Virtual clocks define I/O timing references.

| Timing clock | DUT port | Period (ns) | Waveform offsets (ns) |
| --- | --- | --- | --- |
| `clk` | `clk` | 50 | [25, 0] |
| `io_low` | virtual | 50 | [0, 25] |
| `sample_low` | virtual | 50 | [25, 0] |
| `sample_high` | virtual | 50 | [0, 25] |

Every nonclock input has a 0 ns delay relative to `io_low`. Every output has a 0 ns delay relative to each of `sample_low` and `sample_high`; both capture-clock constraints are retained. The default I/O reference is `io_low`.
All listed timing clocks are mutually related. No asynchronous clock groups or explicit generated clocks are configured. No additional false-path, multicycle, clock-latency or uncertainty adjustment is specified.
Characterized clock-cell timing is propagated. Latches retain their supplied library timing; no latch remapping is performed. Complete clock and timing-path coverage is required for a valid measurement.

For each capture domain j, let Tj be its constrained period and Sj its worst setup slack. The graded delay proxy is `D = Tref × max_j(max(0, 1 − Sj/Tj))`.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 8192-second wall-time limit.
