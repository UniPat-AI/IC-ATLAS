# Reconstruct the circuit

This circuit is a Reed-Solomon error-correcting decoder.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. The reference is a core connected to four SRAMs. Submit the core only, without the SRAMs: a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact interface returned by `probe info` (`ports`). Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, the SRAMs, the experiment format and sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

Besides its functional ports (`clk`, `rst`, `input0[7:0]`, `input1`, `output0[7:0]`, `output1`, `output2`), the core has six ports for each SRAM k = 0..3: the outputs `sram<k>_we`, `sram<k>_waddr[7:0]`, `sram<k>_wdata[7:0]`, `sram<k>_re`, `sram<k>_raddr[7:0]` and the input `sram<k>_rdata[7:0]`. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. The reference connects `dut` to the four SRAM instances with these parameters:

| SRAM | `WORDS` | `ABITS` | `WIDTH` | `INIT_ZERO` |
| --- | --- | --- | --- | --- |
| 0 | 205 | 8 | 8 | 1 |
| 1 | 205 | 8 | 8 | 1 |
| 2 | 188 | 8 | 8 | 1 |
| 3 | 188 | 8 | 8 | 1 |

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Hidden tests replay the submitted core alone: they drive the functional inputs and, 1 ns after each rising clock edge, the SRAM read data the reference's SRAMs returned, as described in `OBSERVE.md`. Every output bit defined for comparison must match at every specified sample, including the SRAM request outputs. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core; the SRAMs and the rest of the environment are excluded.

## Power measurement

For power measurement only, unknown initial sequential state and unknown (`x`) bits of the replayed SRAM read data are estimated as zero, followed by actual input-driven initialization and workload warm-up. For this measurement, external input drivers start at their defined binary levels before the original scheduled events; designated external storage read responses start at zero. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

## PPA operating point

PPA uses the submitted fixed-library cell graph without synthesis, optimization or remapping. The single operating profile below applies to both implementations. Clock labels without a port are virtual timing references. These constraints specify measurement conditions; probe drive and sample operations are described in `OBSERVE.md`.

| Quantity | Fixed condition |
| --- | --- |
| Library corner | Supplied fixed Liberty, `typical`; process 1.00, 1.10 V, 25 °C |
| Units | Time: ns; capacitance: pF; area: μm²; power: W |
| Reference period | 10 ns |
| Clock transition | 0.05 ns on all timing clocks |
| Input transition | 0.05 ns on every non-clock input bit |
| Output load | 0.01 pF on every output bit |
| Interconnect | Liberty wire-load model `5K_hvratio_1_1`; no placement, routing or clock-tree synthesis |

| Timing clock | Port | Period (ns) | Rise (ns) | Following fall (ns) |
| --- | --- | --- | --- | --- |
| `clk` | `clk` | 10 | 5 | 10 |
| `event0` | virtual | 10 | 0 | 5 |
| `event1` | virtual | 10 | 9 | 14 |

Waveforms repeat each period. A following fall beyond 10 ns denotes the next repetition. All listed clocks are mutually related with the specified phase offsets. Characterized cell clock arcs are propagated. There are no asynchronous clock-group cuts, false-path or multicycle exceptions, added source latency, clock uncertainty or timing derates. No generated clocks or autonomous-divider inference are configured. Unresolved clock relations make PPA unavailable.

Input delays are relative to the listed launch clocks; output delays are relative to the listed capture clocks. Each row applies to all bits of its ports. Minimum and maximum I/O delays are both the listed delay. The SRAM read data is launched 1 ns after the rising edge of `clk`, and the SRAM request outputs must arrive by the next rising edge of `clk`:

| Pins | Launch / capture clock | Delay (ns) |
| --- | --- | --- |
| inputs `sram0_rdata`, `sram1_rdata`, `sram2_rdata`, `sram3_rdata` | `clk` | 1.0 |
| all other inputs except `clk` | `event0` | 0 |
| outputs `output0`, `output1`, `output2` | `event1` | 0 |
| outputs `sram<k>_we`, `sram<k>_waddr`, `sram<k>_wdata`, `sram<k>_re`, `sram<k>_raddr` (k = 0..3) | `clk` | 0 |

A is the sum of Liberty cell areas over every expanded submitted leaf instance. D is the normalized required-period proxy, in ns: `D = 10 ns × max_c max(0, 1 − s_c / T_c)`, where `s_c` is the worst maximum-delay setup slack for constrained capture domain `c` and `T_c` is that domain’s capture period. It is a timing proxy, not a measured physical maximum frequency. Missing timing coverage, ambiguous clocks or timing loops make the measurement unavailable.

P includes internal, switching and leakage power at the same library corner and I/O conditions. It is measured from each implementation’s own physical-cell activity over the fixed workload windows and combined as total energy divided by total window duration. No default switching activity or area/delay-only substitute is used.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 6000-second wall-time limit. The functional stage has 1500 seconds, each complete case has 300 seconds, and the PPA stage has 4200 seconds.
