# Reconstruct the circuit

This circuit computes fast Fourier transforms (FFTs) on complex-valued data.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. The probed reference is a chip made of a core plus three SRAMs (`sram0`, `sram1`, `sram2`). Reproduce the core only; the SRAMs are not part of the submission. Submit a structural Verilog netlist of the core, mapped to the supplied Nangate45 standard-cell library, under `/app/submission`, with top module `dut` and exactly the ports listed in `/app/OBSERVE.md`. The ports are the functional ports plus, for each SRAM `k`, the request outputs `sram<k>_we`, `sram<k>_waddr`, `sram<k>_wdata`, `sram<k>_re`, `sram<k>_raddr` and the read-data input `sram<k>_rdata`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, the SRAMs, the experiment format and the sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. The SRAMs use these parameters:

| SRAM | Words | Width | Address bits | `INIT_ZERO` |
| --- | --- | --- | --- | --- |
| `sram0` | 512 | 34 | 9 | 0 |
| `sram1` | 256 | 36 | 8 | 0 |
| `sram2` | 128 | 34 | 7 | 0 |

The hidden tests do not simulate the SRAMs. They replay each case open loop on your core: the functional inputs at 0 ns of each 10 ns row and every `sram<k>_rdata` at 6 ns, 1 ns after the rising edge of `clk`, with the read data the reference chip produced. The core's functional outputs and all SRAM requests are compared at the sample times given in `/app/OBSERVE.md`. `output1`, `output3` and `output4` are masked only when `output0` is a known 0; otherwise their reference-known bits are compared. A write address and write data are compared only when write enable is 1, and a read address only when read enable is 1.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core (`dut`) only; the SRAMs and the rest of the environment are excluded.

## Power measurement

For power measurement only, unknown initial sequential state and unknown SRAM state carried by the replayed `sram<k>_rdata` (words never written before they are read, and the SRAM output before its first read) are estimated as zero, followed by actual input-driven initialization and workload warm-up. For this measurement, external input drivers start at their defined binary levels before the original scheduled events; designated external storage read responses start at zero. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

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
| `io_drive` | virtual | 10 | 0 | 5 |
| `sample4` | virtual | 10 | 4 | 9 |
| `sample9` | virtual | 10 | 9 | 14 |

Waveforms repeat each period. A following fall beyond 10 ns denotes the next repetition. All listed clocks are mutually related with the specified phase offsets. Characterized cell clock arcs are propagated. There are no asynchronous clock-group cuts, false-path or multicycle exceptions, added source latency, clock uncertainty or timing derates. No generated clocks are predeclared. A structurally proven, phase-established divide-by-two clock chain can be resolved through at most four stages. Other unresolved clock relations make PPA unavailable.

Input delays are relative to the listed launch clocks; output delays are relative to the listed capture clocks. A clock list adds every listed constraint, rather than choosing one. Each row applies to all bits of its ports. Minimum and maximum I/O delays are both equal to the listed delay. The SRAM read data is launched 1 ns after the rising edge of `clk`, as the hidden tests drive it, and the SRAM requests are captured by the next rising edge of `clk`, where the SRAMs sample them:

| Pins | Launch / capture clock(s) | Delay (ns) |
| --- | --- | --- |
| inputs `sram0_rdata`, `sram1_rdata`, `sram2_rdata` | `clk` (rising edge) | 1 |
| all other inputs except `clk` | `io_drive` | 0 |
| outputs `output0`, `output1`, `output3`, `output4` | `sample9` | 0 |
| output `output2` | `sample4` and `sample9` | 0 |
| outputs `sram<k>_we`, `sram<k>_waddr`, `sram<k>_wdata`, `sram<k>_re`, `sram<k>_raddr` (k = 0, 1, 2) | `clk` (rising edge) | 0 |

A is the sum of Liberty cell areas over every expanded submitted leaf instance. D is the normalized required-period proxy, in ns: `D = 10 ns × max_c max(0, 1 − s_c / T_c)`, where `s_c` is the worst maximum-delay setup slack for constrained capture domain `c` and `T_c` is that domain’s capture period. It is a timing proxy, not a measured physical maximum frequency. Missing timing coverage, ambiguous clocks or timing loops make the measurement unavailable.

P includes internal, switching and leakage power at the same library corner and I/O conditions. It is measured from each implementation’s own physical-cell activity over the fixed workload windows and combined as total energy divided by total window duration. No default switching activity or area/delay-only substitute is used.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 32768-second wall-time limit. Power-stage tool outputs are limited to 8 GiB per file.
