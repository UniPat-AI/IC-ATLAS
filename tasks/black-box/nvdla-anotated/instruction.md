# Reconstruct the circuit

This circuit accelerates neural-network convolutions and their output post-processing.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. Submit a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact interface returned by `probe info`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, experiment format and sampling rules. You have 21600 seconds.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the sum of clock-cycle weights of completely passed hidden test cases divided by the sum of clock-cycle weights of all hidden test cases. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted DUT; the external environment is excluded.

## Power measurement

For power measurement only, unknown initial sequential state is estimated as zero, followed by actual input-driven initialization and workload warm-up. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

## PPA operating point

Use the supplied Nangate45 typical Liberty corner: process 1.0, 1.10 V, 25 °C. Time is in ns, capacitance in pF, area in µm² and power in W. Timing uses the submitted cells directly, characterized clock-cell propagation and the Liberty wire-load model `5K_hvratio_1_1`. Area sums every physical leaf cell, including unused instances; the external environment is outside the DUT PPA boundary.

| Clock | Target | Period (ns) | Rising offset (ns) | Falling offset (ns) |
| --- | --- | ---: | ---: | ---: |
| `clk` | port `clk` | 50 | 25 | 50 |
| `io_low` | virtual | 50 | 0 | 25 |
| `sample_low` | virtual | 50 | 25 | 50 |
| `sample_high` | virtual | 50 | 0 | 25 |

Offsets repeat every period; falling offsets are shown after their corresponding rising offset, extending into the next cycle when needed. All listed clocks are related. There are no asynchronous groups, generated clocks, false-path or multicycle exceptions. Clock transitions are 0.05 ns; non-clock input transitions are 0.05 ns. Every output bit has a 0.01 pF load.

The default I/O clock is `io_low`. Every non-clock input has 0 ns input delay relative to `io_low`. Every output has 0 ns output delay relative to both `sample_low` and `sample_high`; both constraints apply.

D is the normalized required-period proxy, `D = 50 ns × max_d(max(0, 1 − s_d/T_d))`, where `s_d` is the worst setup slack and `T_d` the capture-clock period for each timed capture domain. Unconstrained endpoints, timing loops or ambiguous clocks make timing unavailable. Power sums internal, switching and leakage components under the implementation’s own activity; missing activity or unexplained physical-pin X/Z makes power unavailable.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 16384-second wall-time limit.
