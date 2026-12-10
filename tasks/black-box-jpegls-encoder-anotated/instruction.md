# Reconstruct the circuit

This circuit performs JPEG-LS image compression.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference chip through `probe` and reproduce its core. The chip is the core plus two synchronous SRAMs; the SRAMs are fixed and are not part of your submission. Submit a structural Verilog netlist of the core alone, mapped to the supplied Nangate45 standard-cell library, under `/app/submission`, with top module `dut` and exactly the core interface listed in `/app/OBSERVE.md`: the functional ports, and for each SRAM `k` the request outputs `sram<k>_we`, `sram<k>_waddr`, `sram<k>_wdata`, `sram<k>_raddr` and the read-data input `sram<k>_rdata`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, the SRAMs, the experiment format and sampling rules. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. The two SRAMs use these parameters:

| SRAM | Words | Width | Address bits | Instance parameters |
| --- | ---: | ---: | ---: | --- |
| `sram0` | 16384 | 8 | 14 | `WORDS=16384, ABITS=14, WIDTH=8, INIT_ZERO=0` |
| `sram1` | 366 | 13 | 9 | `WORDS=366, ABITS=9, WIDTH=13, INIT_ZERO=0` |

You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

The hidden tests replay each case open loop on the submitted core: the functional inputs and the read data the reference SRAMs returned are driven, and the functional outputs and SRAM requests are compared (see "Hidden tests" in `/app/OBSERVE.md`). `F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core; the SRAMs and the rest of the external environment are excluded.

## Power measurement

For power measurement only, unknown initial sequential state and unknown SRAM read data (`sram<k>_rdata`) are estimated as zero, followed by actual input-driven initialization and workload warm-up. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates. For power measurement only, clock and other external input drivers start from deterministic declared values before procedural stimulus; designated SRAM read inputs start at zero. All scheduled input events and clock edges retain their original times.

## PPA operating point

Use the supplied Nangate45 typical Liberty corner: process 1.0, 1.10 V, 25 °C. Time is in ns, capacitance in pF, area in µm² and power in W. Timing uses the submitted cells directly, characterized clock-cell propagation and the Liberty wire-load model `5K_hvratio_1_1`. Area sums every physical leaf cell, including unused instances; the SRAMs and the rest of the external environment are outside the DUT PPA boundary.

| Clock | Target | Period (ns) | Rising offset (ns) | Falling offset (ns) |
| --- | --- | ---: | ---: | ---: |
| `clk` | port `clk` | 10 | 5 | 10 |
| `drive` | virtual | 10 | 0 | 5 |
| `sample` | virtual | 10 | 4 | 9 |

Offsets repeat every period; falling offsets are shown after their corresponding rising offset, extending into the next cycle when needed. All listed clocks are related. There are no asynchronous groups, generated clocks, false-path or multicycle exceptions. Clock transitions are 0.05 ns; non-clock input transitions are 0.05 ns. Every output bit has a 0.01 pF load.

| Ports | Constraint |
| --- | --- |
| `rst`, `input4`, `input1`, `input3`, `input0`, `input2` | input delay 0 ns relative to `drive` |
| `sram0_rdata`, `sram1_rdata` | input delay 1.0 ns relative to the rising edge of `clk` (the SRAM read register) |
| `output0`, `output1`, `output2` | output delay 0 ns relative to `sample` |
| `sram<k>_we`, `sram<k>_waddr`, `sram<k>_wdata`, `sram<k>_raddr` | output delay 0 ns relative to the next rising edge of `clk` |

D is the normalized required-period proxy, `D = 10 ns × max_d(max(0, 1 − s_d/T_d))`, where `s_d` is the worst setup slack and `T_d` the capture-clock period for each timed capture domain. Unconstrained endpoints, timing loops or ambiguous clocks make timing unavailable. Power sums internal, switching and leakage components under the implementation’s own activity; missing activity or unexplained physical-pin X/Z makes power unavailable.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 32768-second wall-time limit. Each case process has a 5000-second wall-clock budget.
