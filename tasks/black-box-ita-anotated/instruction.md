# Reconstruct the circuit

This circuit accelerates attention computations for neural networks.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. The reference is a core connected to one SRAM, SRAM 0. Submit the core only: a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact interface returned as `submission_ports` by `probe info`. These are the functional ports `clk`, `rst`, `input0`–`input7` and `output0`–`output5`, plus the SRAM 0 ports `sram0_we`, `sram0_re`, `sram0_waddr`, `sram0_raddr` and `sram0_wdata` (outputs) and `sram0_rdata` (input). Do not include SRAM 0 itself. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, SRAM 0 behavior, experiment format and sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. SRAM 0 parameters and connections:

| SRAM | Model | WORDS | ABITS | WIDTH | BYTE | MBITS | INIT_ZERO | RDATA_RST | Byte mask | Reset pin |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 0 | `sram_1r1w` | 16 | 4 | 416 | 8 | 52 | 0 | 0 | all ones | `rst` |

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the sum of clock-cycle weights of completely passed hidden test cases divided by the sum of clock-cycle weights of all hidden test cases. The hidden tests replay your `dut` alone: each test applies the functional inputs and, 1 ns after each row of inputs, the SRAM 0 read data `sram0_rdata` recorded from the reference. Every `dut` output, including the SRAM 0 request ports, is compared at the samples and with the qualification described in `/app/OBSERVE.md`. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core; SRAM 0 and the external environment are excluded.

## Power measurement

For power measurement only, primary clock drivers and external input drivers start at their existing deterministic initial levels before procedural stimulus begins. External memory responses already covered by the power initialization estimate are stable from time zero. All original stimulus events, their timestamps, and measurement windows are preserved. Derived clocks and latches retain the fixed library semantics; later internal unknowns remain visible and are not overwritten.

For power measurement only, unknown initial sequential state is estimated as zero, followed by actual input-driven initialization and workload warm-up. Unknown (x) bits of the replayed `sram0_rdata` are also estimated as zero for power measurement only. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

## PPA operating point

Use the supplied Nangate45 typical Liberty corner: process 1.0, 1.10 V, 25 °C. Time is in ns, capacitance in pF, area in µm² and power in W. Timing uses the submitted cells directly, characterized clock-cell propagation and the Liberty wire-load model `5K_hvratio_1_1`. Area sums every physical leaf cell, including unused instances; SRAM 0 and the external environment are outside the DUT PPA boundary.

| Clock | Target | Period (ns) | Rising offset (ns) | Falling offset (ns) |
| --- | --- | ---: | ---: | ---: |
| `clk` | port `clk` | 50 | 25 | 50 |
| `io_low` | virtual | 50 | 0 | 25 |
| `sample_low` | virtual | 50 | 25 | 50 |
| `sample_high` | virtual | 50 | 0 | 25 |

Offsets repeat every period; falling offsets are shown after their corresponding rising offset, extending into the next cycle when needed. All listed clocks are related. There are no asynchronous groups, generated clocks, false-path or multicycle exceptions. Clock transitions are 0.05 ns; non-clock input transitions are 0.05 ns. Every output bit has a 0.01 pF load.

The default I/O clock is `io_low`. Every non-clock input except `sram0_rdata` has 0 ns input delay relative to `io_low`; `sram0_rdata` has 1.0 ns input delay relative to `clk`. Every functional output (`output0`–`output5`) has 0 ns output delay relative to both `sample_low` and `sample_high`; both constraints apply. Every SRAM 0 request output (`sram0_we`, `sram0_re`, `sram0_waddr`, `sram0_raddr`, `sram0_wdata`) has 0 ns output delay relative to `clk`.

D is the normalized required-period proxy, `D = 50 ns × max_d(max(0, 1 − s_d/T_d))`, where `s_d` is the worst setup slack and `T_d` the capture-clock period for each timed capture domain. Unconstrained endpoints, timing loops or ambiguous clocks make timing unavailable. Power sums internal, switching and leakage components under the implementation’s own activity; missing activity or unexplained physical-pin X/Z makes power unavailable.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 16384-second wall-time limit.
