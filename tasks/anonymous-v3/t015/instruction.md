# Reconstruct the circuit

This circuit is a programmable GPU compute core for integer and floating-point workloads.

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

For power measurement only, unknown initial sequential state and designated unknown external-storage state are estimated as zero, followed by actual input-driven initialization and workload warm-up. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

Power is unavailable if a measured standard-cell pin remains X or Z, activity is incomplete, or the prescribed all-1 and fixed-seed random initial-state checks change a window by more than 1%.

## PPA operating point

PPA uses the supplied Nangate45 fixed library at its `typical` condition: process 1.00, voltage 1.10 V and temperature 25 degrees C. Time is in ns, external loads are in pF, area is in square micrometres, and power is in W. The Liberty's intrinsic pin-capacitance tables use fF; these are converted to pF for the external-load settings. Interconnect is estimated with the Liberty wire-load model `5K_hvratio_1_1`. Area counts the original submitted leaf cells.

The following clock waveforms define the PPA operating point, independently of the probe's experiment protocol. Rise and fall are offsets from time zero, repeating with the period; a fall offset beyond the period denotes the same phase in the next cycle. A virtual clock has no DUT port.

| Clock | DUT port | Period (ns) | Rise (ns) | Fall (ns) |
| --- | --- | ---: | ---: | ---: |
| `clk` | `clk` | 10 | 5 | 10 |
| `drive0` | virtual | 10 | 0 | 5 |
| `drive6` | virtual | 10 | 6 | 11 |
| `sample4` | virtual | 10 | 4 | 9 |
| `sample7` | virtual | 10 | 7 | 12 |

All five clocks are phase-related; there are no asynchronous clock groups or explicitly declared generated clocks. The default I/O clock is `drive0`. Inputs `rst`, `input0` and `input1` have 0 ns input delay relative to `drive0`; `input2` and `input3` each have 0 ns input delay relative to both `drive0` and `drive6`. Every output bit has 0 ns output delay relative to both `sample4` and `sample7`. Clock and primary-input transitions are 0.05 ns. Each primary-output bit has an additional 0.01 pF load. Clock-cell propagation uses the library characterization. The mechanical setup recognizes verified binary toggle dividers to a maximum depth of 4.

`D`, in ns, is the required-period proxy from standard static timing analysis under the operating-point constraints above: `10 ns × max_c max(0, 1 − s_c / T_c)`, where `s_c` is the worst retained maximum-delay slack for capture clock `c` and `T_c` is its period. The analysis uses the original characterized sequential cells, propagated clocks and the declared relationships between clocks. It includes latch timing under those clocks; it does not replace latches with propagation-only clones or enumerate held-latch views.

All clocked state and timing endpoints must be covered. Unsupported or missing clocks, unconstrained endpoints, timing loops, or unavailable measurements do not receive zero delay or an optimization bonus. This is a fixed-constraint timing metric, not a post-layout frequency measurement.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 32768-second wall-time limit.
