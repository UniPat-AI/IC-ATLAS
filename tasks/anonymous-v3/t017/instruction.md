# Reconstruct the circuit

This circuit is a 32-bit RISC-V processor.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its core. The probed circuit is a core plus 36 SRAMs; submit the core only, without the SRAMs: a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact ordered interface listed under `submission` by `probe info`. That interface is the functional ports followed by, for every SRAM k from 0 to 35, `sram<k>_we`, `sram<k>_addr`, `sram<k>_wdata` (outputs) and `sram<k>_rdata` (input). The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, the SRAMs, the experiment format and the sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. The hidden tests drive the submitted core directly with recorded functional inputs and recorded SRAM read data (`sram<k>_rdata`, installed 1 ns after each row start) and compare every core output, including the SRAM request outputs. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core; the SRAMs and the external environment are excluded.

## Power measurement

For power measurement only, unknown initial sequential state and unknown SRAM read data (`x` bits of `sram<k>_rdata` in the recorded inputs) are estimated as zero, followed by actual input-driven initialization and workload warm-up. For power measurement only, external clock and input drivers begin at their workload-defined initial values before procedural replay. The original event times and measurement windows are retained. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

## PPA operating point

PPA uses the supplied Nangate45 fixed library at its `typical` condition: process 1.00, voltage 1.10 V and temperature 25 degrees C. Time is in ns, external loads are in pF, area is in square micrometres, and power is in W. The Liberty's intrinsic pin-capacitance tables use fF; these are converted to pF for the external-load settings. Interconnect is estimated with the Liberty wire-load model `5K_hvratio_1_1`. Area counts the original submitted leaf cells; timing projections do not add hardware to area or power.

The following clock waveforms define the PPA operating point, independently of the probe's experiment protocol. Rise and fall are offsets from time zero, repeating with the period; a fall offset beyond the period denotes the same phase in the next cycle. A virtual clock has no DUT port.

| Clock | DUT port | Period (ns) | Rise (ns) | Fall (ns) |
| --- | --- | ---: | ---: | ---: |
| `clk1` | `clk1` | 50 | 25 | 50 |
| `clk0` | `clk0` | 100 | 0 | 50 |
| `io_low` | virtual | 50 | 0 | 25 |
| `sample_low` | virtual | 50 | 25 | 50 |
| `sample_high` | virtual | 50 | 0 | 25 |

The group `{clk1, io_low, sample_low, sample_high}` is phase-related internally and asynchronous to `{clk0}`. Timing paths between these groups are cut in both directions. There are no other asynchronous groups or explicitly declared generated clocks. Characterized clock-cell propagation is retained. The default I/O clock is `io_low`: every functional non-clock input, including all reset inputs, has 0 ns input delay relative to it. Every `sram<k>_rdata` input has 1.0 ns input delay relative to the rising edge of `clk1`. Every functional output bit has 0 ns output delay relative to both `sample_low` and `sample_high`. Every SRAM request output bit (`sram<k>_we`, `sram<k>_addr`, `sram<k>_wdata`) has 0 ns output delay relative to the rising edge of `clk1`. Input transitions are 0.05 ns on non-clock inputs; clock transitions are 0.05 ns on all clocks. Each output bit has a 0.01 pF load.

The reference period is 50 ns. `D = 50 ns * max_c(max(0, 1 - WNS_c / T_c))`, where `WNS_c` is the worst setup slack in ns and `T_c` is that constrained capture domain's period in ns. Thus the two real clock periods remain distinct in the normalization. This is a normalized required-period proxy, not a functional latency or a direct Fmax measurement. Unconstrained clocks/endpoints, ambiguous clocks, unsupported timing or timing loops do not receive a fabricated numeric delay.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 16384-second wall-time limit.
