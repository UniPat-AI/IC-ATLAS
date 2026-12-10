# Reconstruct the circuit

This circuit decodes JPEG-compressed images.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. The reference is a chip made of a core and four SRAMs. Submit the core only: a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact ordered core interface listed in `/app/OBSERVE.md` (also returned as `submission_interface` by `probe info`). Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, experiment format and sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The SRAMs are not part of the submission. The core drives their request pins and receives their read data through its `sram<k>_*` ports. The probe observes the reference core `dut` connected to the four SRAMs. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`.

| SRAM | Model | WORDS | ABITS | WIDTH | INIT_ZERO | Core outputs | Core input |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| sram0 | `sram_1rw` | 256 | 8 | 8 | 0 | `sram0_we`, `sram0_addr`, `sram0_wdata` | `sram0_rdata` |
| sram1 | `sram_1w1r` | 512 | 9 | 32 | 0 | `sram1_we`, `sram1_waddr`, `sram1_raddr`, `sram1_wdata` | `sram1_rdata` |
| sram2 | `sram_1w1r` | 256 | 8 | 32 | 0 | `sram2_we`, `sram2_waddr`, `sram2_raddr`, `sram2_wdata` | `sram2_rdata` |
| sram3 | `sram_1w1r` | 256 | 8 | 32 | 0 | `sram3_we`, `sram3_waddr`, `sram3_raddr`, `sram3_wdata` | `sram3_rdata` |

The hidden tests replay the core alone: each row drives the functional inputs at 0 ns and every `sram<k>_rdata` at 6 ns, 1 ns after the rising clock edge, with the value the reference SRAM held after that edge. The functional outputs and the SRAM request outputs are compared at 4 ns and 7 ns. `/app/OBSERVE.md` gives the exact row timing and the bits that are not compared.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core; the SRAMs and the external environment are excluded.

## Power measurement

For power measurement only, unknown initial sequential state and unknown SRAM read data are estimated as zero, followed by actual input-driven initialization and workload warm-up. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates. For power measurement only, clock and other external input drivers start from deterministic declared values before procedural stimulus; designated SRAM read inputs start at zero. All scheduled input events and clock edges retain their original times.

## PPA operating point

Use the supplied Nangate45 typical Liberty corner: process 1.0, 1.10 V, 25 °C. Time is in ns, capacitance in pF, area in µm² and power in W. Timing uses the submitted cells directly, characterized clock-cell propagation and the Liberty wire-load model `5K_hvratio_1_1`. Area sums every physical leaf cell, including unused instances; the SRAMs and the external environment are outside the core PPA boundary.

| Clock | Target | Period (ns) | Rising offset (ns) | Falling offset (ns) |
| --- | --- | ---: | ---: | ---: |
| `clk` | port `clk` | 10 | 5 | 10 |
| `phase0` | virtual | 10 | 0 | 5 |
| `phase2` | virtual | 10 | 4 | 9 |
| `phase3` | virtual | 10 | 7 | 12 |

Offsets repeat every period; falling offsets are shown after their corresponding rising offset, extending into the next cycle when needed. All listed clocks are related. There are no asynchronous groups, generated clocks, false-path or multicycle exceptions. Clock transitions are 0.05 ns; non-clock input transitions are 0.05 ns. Every output bit has a 0.01 pF load.

The default I/O clock is `phase0`. Input delay is 0 ns relative to `phase0` for `rst`, `input0`, `input1`, `input4`, `input3` and `input2`. Every `sram<k>_rdata` input has 1.0 ns input delay relative to `clk`. Every output `output0` to `output9` has 0 ns output delay relative to both `phase2` and `phase3`; both constraints apply. Every SRAM request output (`sram<k>_we`, `sram0_addr`, `sram<k>_waddr`, `sram<k>_raddr`, `sram<k>_wdata`) has 0 ns output delay relative to `clk`.

D is the normalized required-period proxy, `D = 10 ns × max_d(max(0, 1 − s_d/T_d))`, where `s_d` is the worst setup slack and `T_d` the capture-clock period for each timed capture domain. Unconstrained endpoints, timing loops or ambiguous clocks make timing unavailable. Power sums internal, switching and leakage components under the implementation’s own activity; missing activity or unexplained physical-pin X/Z makes power unavailable.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 65536-second wall-time limit. The functional stage, including compilation, has a 21600-second limit; compilation has 600 seconds and each complete case has 2400 seconds. The PPA stage has a separate 21600-second limit.
