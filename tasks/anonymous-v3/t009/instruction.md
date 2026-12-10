# Reconstruct the circuit

This circuit accelerates matrix multiplication and activation functions for neural networks.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. The reference is a core connected to 17 SRAMs. Submit the core only, without the SRAMs: a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact ordered interface returned by `probe info` as `submission`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, the SRAMs, the experiment format and sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

Besides its functional ports (`clk`, `rst`, `input0` … `input3`, `output0` … `output8`), the core has the pins of each SRAM. SRAM 0 has the outputs `sram0_we0`, `sram0_we1`, `sram0_waddr0[11:0]`, `sram0_waddr1[11:0]`, `sram0_raddr0[11:0]`, `sram0_raddr1[11:0]`, `sram0_wdata0[127:0]`, `sram0_wdata1[127:0]` and the inputs `sram0_rdata0[127:0]`, `sram0_rdata1[127:0]`. Each SRAM k = 1 … 16 has the outputs `sram<k>_we`, `sram<k>_waddr[15:0]`, `sram<k>_raddr0[15:0]`, `sram<k>_raddr1[15:0]`, `sram<k>_wdata[31:0]` and the inputs `sram<k>_rdata0[31:0]`, `sram<k>_rdata1[31:0]`. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. The reference connects `dut` to the 17 SRAM instances with these parameters:

| SRAM | Model | `WORDS` | `ABITS` | `WIDTH` | `INIT_ZERO` |
| --- | --- | --- | --- | --- | --- |
| 0 | `sram_2r2w` | 4096 | 12 | 128 | 1 |
| 1 … 16 | `sram_2r1w` | 65536 | 16 | 32 | 1 |

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Hidden tests replay the submitted core alone: they drive the functional inputs and, 1 ns later in every row, the SRAM read data the reference's SRAMs returned, as described in `OBSERVE.md`. Every output bit defined for comparison must match at every specified sample, including the SRAM request outputs. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core; the SRAMs and the rest of the environment are excluded.

## Power measurement

For power measurement only, unknown initial sequential state and unknown (`x`) bits of the replayed SRAM read data and of the replayed `input1` response in the scored rows are estimated as zero, followed by actual input-driven initialization and workload warm-up. A case's setup row is replayed as recorded, including its unknown SRAM read data (the black box has no defined read data before its first clock edge). For power measurement only, external clock and input drivers begin at their workload-defined initial values before procedural replay. The original event times and measurement windows are retained. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

## PPA operating point

Use the supplied Nangate45 typical Liberty corner: process 1.0, 1.10 V, 25 °C. Time is in ns, capacitance in pF, area in µm² and power in W. Timing uses the submitted cells directly, characterized clock-cell propagation and the Liberty wire-load model `5K_hvratio_1_1`. Area sums every physical leaf cell, including unused instances; the SRAMs and the rest of the environment are outside the PPA boundary.

| Clock | Target | Period (ns) | Rising offset (ns) | Falling offset (ns) |
| --- | --- | ---: | ---: | ---: |
| `clk` | port `clk` | 50 | 25 | 50 |
| `io_low` | virtual | 50 | 0 | 25 |
| `sample_low` | virtual | 50 | 25 | 50 |
| `sample_high` | virtual | 50 | 0 | 25 |

Offsets repeat every period; falling offsets are shown after their corresponding rising offset, extending into the next cycle when needed. All listed clocks are related. There are no asynchronous groups, generated clocks, false-path or multicycle exceptions. Clock transitions are 0.05 ns; non-clock input transitions are 0.05 ns. Every output bit has a 0.01 pF load.

Input delays are relative to the listed launch clocks; output delays are relative to the listed capture clocks. Minimum and maximum I/O delays are both the listed delay. The SRAM read data is launched 1 ns after the rising edge of `clk`, and the SRAM request outputs must arrive by the next rising edge of `clk`:

| Pins | Launch / capture clock | Delay (ns) |
| --- | --- | ---: |
| inputs `rst`, `input0`, `input1`, `input2`, `input3` | `io_low` | 0 |
| inputs `sram<k>_rdata*` (k = 0 … 16) | `clk` | 1.0 |
| outputs `output0` … `output8` | `sample_low` and `sample_high` (both apply) | 0 |
| outputs `sram<k>_we*`, `sram<k>_waddr*`, `sram<k>_raddr*`, `sram<k>_wdata*` (k = 0 … 16) | `clk` | 0 |

D is the normalized required-period proxy, `D = 50 ns × max_d(max(0, 1 − s_d/T_d))`, where `s_d` is the worst setup slack and `T_d` the capture-clock period for each timed capture domain. Unconstrained endpoints, timing loops or ambiguous clocks make timing unavailable. Power sums internal, switching and leakage components under the implementation’s own activity; missing activity or unexplained physical-pin X/Z makes power unavailable.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 16384-second wall-time limit.

Residual X/Z during power measurement is retained. Activity uses the fixed native-reader estimate: known binary-one dwell over the full window, weight 1 for binary changes, 0.5 for binary-to-unknown or unknown-to-binary changes, and 0 for X-to-Z or Z-to-X. Every mapped physical pin must still be present; no default activity is injected. The same rule applies to the reference and your submission. Functional four-state comparison is unchanged.
