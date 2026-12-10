# Reconstruct the circuit

This circuit performs field-oriented control of an electric motor.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. Submit a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact DUT port names, directions and widths listed in `/app/OBSERVE.md`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, experiment format and sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Every output bit defined for comparison must match at every specified sample. Reference `x` or `z` bits are excluded from comparison; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. A structurally legal netlist outside supported replay semantics produces an explicit unsupported result without a final reward. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted DUT; the external environment is excluded.

## Power measurement

For power measurement only, unknown initial sequential state is estimated as zero, followed by actual input-driven initialization and workload warm-up. For this measurement, external input drivers start at their defined binary levels before the original scheduled events. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

All-one and fixed-random initial-state checks must remain within 1% per window.

## PPA operating point

Measurement uses the supplied Nangate45 typical Liberty corner (process 1, 1.10 V, 25 °C). Times below are in ns and loads in pF; 0.01 pF is 10 fF. Input and clock transition times are 0.05 ns, and each output bit has a 0.01 pF load. Clocks propagate through characterized cells. There are no asynchronous clock groups, false-path exceptions or separately declared generated clocks.

| Clock | Port | Period | Rising edge | Following falling edge |
| --- | --- | ---: | ---: | ---: |
| clk | clk | 27.123287671232877 | 0 | 13.561643835616438 |

All non-clock inputs, including the input side of `inout0`, have 0 ns input delay relative to `clk`. All outputs, including the output side of `inout0`, have 0 ns output delay relative to `clk`. The same transition and load rules apply to the corresponding sides of the bidirectional port. `Tref = 27.123287671232877 ns`.

`A` is the sum of fixed-library cell areas in µm². `D`, in ns, is the normalized required-period proxy: `Tref * max_c(max(0, 1 - worst_setup_slack_c / period_c))` over constrained capture domains. `P` includes internal, switching and leakage power, in W.

Interconnect is estimated with the Liberty wire-load model `5K_hvratio_1_1`; measurements do not include placement or routing.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.
