# Reconstruct the circuit

This circuit is a DMA controller that transfers data over Wishbone buses.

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

## PPA operating point

D is `normalized_required_period_proxy`: for each capture domain compute `max(0, 1 - worst_setup_slack / capture_period)`, take the largest value, then multiply by the reference period below.

Clock phases are rising/falling edge times modulo the stated period. These are measurement constraints.

| Item | Fixed setting |
| --- | --- |
| Units | Constraint time ns and capacitance pF; area µm², delay ns, power W. |
| Library corner | Nangate45, default `typical`: process 1.00, 1.10 V, 25 °C. Liberty units: 1 ns, 1 fF, 1 V, 1 mA, 1 kΩ; leakage 1 nW. |
| Functional cell profile | Official model; `TETRAMAX` defined, `NTC`/`RECREM` undefined, specify timing disabled, no SDF. |
| Reference period | 10 ns. |
| Clock | Port `clk`: period 10 ns, rising phase 0 ns, falling phase 5 ns. |
| Clock propagation | Propagate characterized clock paths; clock transition 0.05 ns. |
| Inputs | Every non-clock input: delay 0 ns relative to `clk`, transition 0.05 ns. |
| Outputs | Every output: delay 0 ns relative to `clk`, load 0.01 pF per bit. |
| Clock relationships | Default I/O clock `clk`; no additional related-clock pairs, asynchronous groups, generated clocks or timing exceptions are configured. |
| Physical estimate | Liberty wire-load model `5K_hvratio_1_1`; no placement/routing parasitics or physical glitch-power estimate. |

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 8400-second wall-time limit. Snapshot preparation has 30 seconds, each structural-tool invocation 180 seconds, and model compilation 300 seconds. Each complete case has 600 seconds. The functional stage, including intake, compilation and required waveform capture, has 4000 seconds; the PPA stage has 3600 seconds.
