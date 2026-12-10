# Reconstruct the circuit

This circuit is a programmable GPU compute core for parallel workloads.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. The reference is a core connected to 20 SRAMs. Submit the core only, without the SRAMs: a structural Verilog netlist mapped to the supplied Nangate45 standard-cell library under `/app/submission`, with top module `dut` and the exact ordered interface returned by `probe info` as `submission`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, the SRAMs, the experiment format and sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

Besides its functional ports (`clk`, `rst`, `input0` … `input8`, `output0` … `output9`), the core has the pins of each SRAM. Each SRAM k = 0 … 15 has the outputs `sram<k>_we`, `sram<k>_re`, `sram<k>_addr[5:0]`, `sram<k>_wdata[31:0]` and the input `sram<k>_rdata[31:0]`. Each SRAM k = 16 … 19 has the outputs `sram<k>_we`, `sram<k>_re`, `sram<k>_addr[9:0]`, `sram<k>_wdata[31:0]`, `sram<k>_wmask[3:0]` and the input `sram<k>_rdata[31:0]`. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. The reference connects `dut` to the 20 SRAM instances with these parameters:

| SRAM | Model | `WORDS` | `ABITS` | `WIDTH` | `LANES` | `INIT_ZERO` | `RESET_CLEAR` |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 … 15 | `sram_sp` | 64 | 6 | 32 | – | 0 | 0 |
| 16 … 19 | `sram_sp_mask` | 1024 | 10 | 32 | 4 | 0 | 0 |

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Hidden tests replay the submitted core alone: they drive the functional inputs and, 1 ns later in every row, the SRAM read data the reference's SRAMs returned, as described in `OBSERVE.md`. Every output bit defined for comparison must match at every specified sample, including the SRAM request outputs. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core; the SRAMs and the rest of the environment are excluded.

## Power measurement

The power-only simulation installs the external driver registers at their already-defined initial binary values before procedural input replay begins. Designated external-storage responses covered by the power-only zero estimate are zero from time zero. All original input events, reset and warm-up transactions, and measurement times are retained. Internal derived-clock and latch behavior follows the cell models; this startup rule does not guarantee binary internal activity for every submission.

For power measurement only, unknown initial sequential state and unknown (`x`) bits of the replayed SRAM read data are estimated as zero, followed by actual input-driven initialization and workload warm-up. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

## PPA operating point

Measurement uses the supplied Nangate45 typical Liberty corner (process 1, 1.10 V, 25 °C). Times below are in ns and loads in pF; 0.01 pF is 10 fF. Input and clock transition times are 0.05 ns, and each output bit has a 0.01 pF load. Clocks propagate through characterized cells. There are no asynchronous clock groups, false-path exceptions or separately declared generated clocks.

| Clock | Port | Period | Rising edge | Following falling edge |
| --- | --- | ---: | ---: | ---: |
| clk | clk | 50 | 25 | 50 |
| io_low | virtual | 50 | 0 | 25 |
| sample_low | virtual | 50 | 25 | 50 |
| sample_high | virtual | 50 | 0 | 25 |

All four clocks are related. Every SRAM read-data input `sram<k>_rdata` has 1.0 ns input delay relative to `clk` (the read data is launched 1 ns after the rising edge); every other non-clock input has 0 ns input delay relative to `io_low`. Every SRAM request output (`sram<k>_we`, `sram<k>_re`, `sram<k>_addr`, `sram<k>_wdata`, `sram<k>_wmask`) has 0 ns output delay relative to `clk` (it must arrive by the next rising edge); every other output has 0 ns output delay relative to both `sample_low` and `sample_high`; both constraints apply. `Tref = 50 ns`.

`A` is the sum of fixed-library cell areas in µm². `D`, in ns, is the normalized required-period proxy: `Tref * max_c(max(0, 1 - worst_setup_slack_c / period_c))` over constrained capture domains. `P` includes internal, switching and leakage power, in W.

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 16384-second wall-time limit.
