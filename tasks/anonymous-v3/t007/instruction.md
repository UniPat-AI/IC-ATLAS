# Reconstruct the circuit

This circuit processes Ethernet, IPv4, ARP and UDP packet streams.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

The reference is a chip made of a core and one SRAM (SRAM 0). Observe the reference through `probe` and reproduce its core: submit the core only, without the SRAM, as a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact ordered interface returned by `probe info` as `submission_interface`. That interface is the chip's functional ports plus the SRAM 0 ports: outputs `sram0_we`, `sram0_re`, `sram0_waddr[10:0]`, `sram0_raddr[10:0]`, `sram0_wdata[9:0]` and input `sram0_rdata[9:0]`.

The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. SRAM 0 parameters:

| SRAM | Model | `WORDS` | `ABITS` | `WIDTH` | `INIT_ZERO` | Clock |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `sram_dp` | 2048 | 11 | 10 | 0 | `clk` |

Hidden tests replay your core alone: each row drives the functional inputs at the row boundary and the recorded SRAM read data into `sram0_rdata` at 6 ns, and compares the outputs at 4 ns and the SRAM requests again at 9 ns. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, the SRAM, the experiment format and sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core; the SRAM and the external environment are excluded.

## Power measurement

For power measurement only, unknown initial sequential state and unknown SRAM read data in the replayed input rows are estimated as zero, followed by actual input-driven initialization and workload warm-up. This assumption does not affect functional tests or probe observations. Residual X/Z is retained and estimated with OpenSTA's native four-state activity convention, identically for the reference and submitted netlists; unknown coverage is reported. Every physical cell pin needs its own waveform activity, with no default toggle-rate fallback. For power measurement only, clock and other external input drivers start from deterministic declared values before procedural stimulus; designated SRAM read inputs start at zero. All scheduled input events and clock edges retain their original times.

## PPA operating point

P is measured in W, A in µm², and D in ns. Area is the sum of the supplied Liberty areas of all expanded submitted cell instances. Timing uses the same submitted graph, with the Liberty wire-load model `5K_hvratio_1_1` and no placement or routing. No synthesis, optimization or remapping is performed for these measurements.

| Condition | Fixed value |
| --- | --- |
| Library corner | Supplied Nangate45 typical: TypTyp, process 1.00, 1.10 V, 25 °C. |
| Units | Timing: ns. I/O capacitance below: pF. The Liberty native capacitance unit is 1 fF. |
| Clock transition | 0.05 ns on every declared clock. |
| Nonclock input transition | 0.05 ns. |
| Output load | 0.01 pF per output bit (10 fF). |
| Normalization period Tref | 10 ns. |

Clock waveform entries are phase offsets modulo the period. A second offset that wraps to zero is in the following period. Virtual clocks define I/O timing references.

| Timing clock | DUT port | Period (ns) | Waveform offsets (ns) |
| --- | --- | --- | --- |
| `clk` | `clk` | 10 | [5, 0] |
| `row_input` | virtual | 10 | [0, 5] |
| `row_sample` | virtual | 10 | [4, 9] |

Every functional nonclock input has a 0 ns delay relative to `row_input`; `sram0_rdata` has a 1.0 ns input delay relative to `clk`. Every functional output has a 0 ns delay relative to `row_sample`; the SRAM request outputs (`sram0_we`, `sram0_re`, `sram0_waddr`, `sram0_raddr`, `sram0_wdata`) have a 0 ns output delay relative to `clk`. The default I/O reference is `clk`.
All listed timing clocks are mutually related. No asynchronous clock groups or explicit generated clocks are configured. No additional false-path, multicycle, clock-latency or uncertainty adjustment is specified.
Characterized clock-cell timing is propagated. Latches retain their supplied library timing; no latch remapping is performed. Complete clock and timing-path coverage is required for a valid measurement.

For each capture domain j, let Tj be its constrained period and Sj its worst setup slack. The graded delay proxy is `D = Tref × max_j(max(0, 1 − Sj/Tj))`.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 8192-second wall-time limit.
