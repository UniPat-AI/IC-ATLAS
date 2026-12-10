# Reconstruct the circuit

This circuit performs lossless data compression in the GZIP format.

This task is part of an authorized research benchmark of agents' ability to reconstruct black-box digital circuits from benchmark-provided reference models; it does not require access to any third-party private chip or confidential design.

## Submission

Observe the reference through `probe` and reproduce its behavior. The probed reference is a chip made of a core plus ten SRAMs (`sram0` to `sram9`). Reproduce the core only; the SRAMs are not part of the submission. Submit a structural Verilog netlist of the core, mapped to the supplied Nangate45 standard-cell library, under `/app/submission`, with top module `dut` and exactly the ports listed in `/app/OBSERVE.md` (`probe info` also returns them as `submission`). The ports are the functional ports plus, for each SRAM `k`, its request outputs (write enable `sram<k>_we`, `sram0_re`, the addresses and the write data) and its read-data input `sram<k>_rdata`. Multiple `.v` or `.sv` files and modules are allowed. See `/app/OBSERVE.md` for the ports, the SRAMs, the experiment format and the sampling rules. You have 21600 seconds.

To avoid out-of-memory (OOM) kills, check your container's cgroup memory quota and current usage, and choose compilation and simulation parallelism accordingly.

The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. The SRAM behavior and connections are specified in `/app/OBSERVE.md`. Every SRAM word and every SRAM read-data output is 0 at power-up. The SRAMs use these parameters:

| SRAM | Model | Words | Width | Address bits | Parameters |
| --- | --- | --- | --- | --- | --- |
| `sram0` | `sram_1rw_en` | 4096 | 14 | 12 | `WORDS=4096, ABITS=12, WIDTH=14, INIT_ZERO=1` |
| `sram1` | `sram_1w1r` | 4096 | 8 | 12 | `WORDS=4096, ABITS=12, WIDTH=8, INIT_ZERO=1` |
| `sram2` | `sram_1w1r` | 4096 | 8 | 12 | `WORDS=4096, ABITS=12, WIDTH=8, INIT_ZERO=1` |
| `sram3` | `sram_1w1r` | 4096 | 8 | 12 | `WORDS=4096, ABITS=12, WIDTH=8, INIT_ZERO=1` |
| `sram4` | `sram_1w1r` | 4096 | 8 | 12 | `WORDS=4096, ABITS=12, WIDTH=8, INIT_ZERO=1` |
| `sram5` | `sram_1w1r` | 16384 | 26 | 14 | `WORDS=16384, ABITS=14, WIDTH=26, INIT_ZERO=1` |
| `sram6` | `sram_1w1r` | 1024 | 66 | 10 | `WORDS=1024, ABITS=10, WIDTH=66, INIT_ZERO=1` |
| `sram7` | `sram_1w1r` | 4096 | 18 | 12 | `WORDS=4096, ABITS=12, WIDTH=18, INIT_ZERO=1` |
| `sram8` | `sram_1rw` | 172 | 18 | 8 | `WORDS=172, ABITS=8, WIDTH=18, BASE=1, INIT_ZERO=1` |
| `sram9` | `sram_1w1r` | 1024 | 35 | 10 | `WORDS=1024, ABITS=10, WIDTH=35, INIT_ZERO=1` |

The hidden tests do not simulate the SRAMs. They replay each case open loop on your core: every 25 ns row drives the functional inputs (`clk` included) at its start and every `sram<k>_rdata` 1 ns later, with the read data the reference chip's SRAMs produced, and every core output is sampled at the end of the row. `output2`, `output3` and `output0` are masked only when `output4` is a known 0. An SRAM write address and write data are masked only when its write enable is a known 0; `sram0_addr` is masked only when both `sram0_we` and `sram0_re` are known 0. Otherwise their reference-known bits are compared.

The same submitted hardware is evaluated for functionality, power, area and delay, without synthesis, optimization or remapping. Functional state starts unspecified and is established through actual input events. Submitted initial-state overrides are not accepted.

The directives `timescale`, `default_nettype`, `celldefine` and `endcelldefine` are ignored. Macro definitions or calls, conditional compilation and `include` are rejected.

Undeclared identifiers used as instance connections or assignment targets are implicit one-bit wires, as in standard Verilog.

## Scoring

`F` is the cycle-weighted fraction of hidden test cases passed completely: `F = sum(N_i * pass_i) / sum(N_i)`. Here `N_i` is the fixed number of test cycles, and `pass_i` is 1 only when the whole case passes. Nonempty subcycle-only cases count as one test cycle; candidate runtime does not affect the weights. Every output bit defined for comparison must match at every specified sample. The probe reports undefined or unscored bits as `x`; a candidate `x` or `z` does not match a reference `0` or `1`. Different cases are scored independently.

If `F < 1`, reward is `0.5 * F` and PPA is skipped. If `F = 1`, reward is `0.5 + 0.5 * (Pref/P) * (Aref/A) * (Dref/D)`, relative to the fixed reference; if the hold check below finds any negative slack, the PPA score is 0 and reward is `0.5`. Matching its PPA gives reward 1; a better product can score above 1. Invalid submissions receive zero. An infrastructure or required measurement failure preserves available functional results but produces no final reward.

`A` is total fixed-library leaf-cell area. `P` includes internal, switching and leakage power, using the submission's own activity over fixed private workload windows and averaging by duration. `D` is the delay metric defined below. Measurements cover the submitted core (`dut`) only; the SRAMs and the rest of the environment are excluded.

## Power measurement

For power measurement only, primary clock drivers and external input drivers start at their existing deterministic initial levels before procedural stimulus begins. External memory responses already covered by the power initialization estimate are stable from time zero. All original stimulus events, their timestamps, and measurement windows are preserved. Derived clocks and latches retain the fixed library semantics; later internal unknowns remain visible and are not overwritten.

For power measurement only, unknown initial sequential state and any unknown bit of the replayed `sram<k>_rdata` are estimated as zero, followed by actual input-driven initialization and workload warm-up. This assumption does not affect functional tests or probe observations. Every measured physical cell pin must be binary during the measurement windows; unexplained X/Z makes power unavailable. Missing activity is not replaced by default toggle rates.

## PPA operating point

D is `normalized_required_period_proxy`: for each capture domain compute `max(0, 1 - worst_setup_slack / capture_period)`, take the largest value, then multiply by the reference period below.

Clock phases are rising/falling edge times modulo the stated period. These are measurement constraints.

| Item | Fixed setting |
| --- | --- |
| Units | Constraint time ns and capacitance pF; area µm², delay ns, power W. |
| Library corner | Nangate45, default `typical`: process 1.00, 1.10 V, 25 °C. Liberty units: 1 ns, 1 fF, 1 V, 1 mA, 1 kΩ; leakage 1 nW. |
| Functional cell profile | Official model; `TETRAMAX` defined, `NTC`/`RECREM` undefined, specify timing disabled, no SDF. |
| Reference period | 50 ns. |
| Clock on `clk` | Period 50 ns; rising phase 25 ns, falling phase 0 ns (the following cycle edge is 50 ns). |
| Virtual clocks | `io_low` and `sample_high`: period 50 ns, rise 0 ns/fall 25 ns. `sample_low`: period 50 ns, rise 25 ns/fall 0 ns (50 ns in the following cycle). These are timing references, not DUT ports. |
| Clock propagation | Propagate characterized clock paths; clock transition 0.05 ns. |
| Inputs | Every functional input except `clk`: launch delay 0 ns relative to `io_low`. Every `sram<k>_rdata`: launch delay 1 ns relative to the rising edge of `clk`, as the hidden tests drive it. Transition 0.05 ns on every non-clock input. |
| Outputs | Functional outputs: capture delay 0 ns relative to both `sample_low` and `sample_high`. SRAM request outputs (`sram<k>_we`, `sram0_re`, addresses, write data): output delay 0 ns relative to the rising edge of `clk`, where the SRAMs sample them. Load 0.01 pF per bit. |
| Clock relationships | Default I/O clock `io_low`. All six pairs among `clk`, `io_low`, `sample_low`, `sample_high` are related. No asynchronous groups, generated clocks or other timing exceptions are configured. |
| Physical estimate | Liberty wire-load model `5K_hvratio_1_1`; no placement/routing parasitics or physical glitch-power estimate. |

## Wire load and hold check

Delay and power use the supplied Liberty's default wire-load model, `5K_hvratio_1_1`, applied with OpenSTA `set_wire_load_model` to every net of the submitted graph: each net's wire capacitance and resistance are estimated from its fanout and added to the connected pin capacitances. All other conditions above are unchanged.

A hold check uses the same graph, library, wire-load model, clocks, transitions, output loads and input/output delays as the delay measurement, but with ideal clocks: clock-network delay is not propagated. Every minimum-delay timing check must have a slack of at least 0 ns: hold checks at register and latch data pins and clock-gating enables, removal checks at asynchronous set and reset pins, and minimum output delays. Inputs, including resets, keep their 0 ns input delay. A single negative slack makes the PPA score 0.

The grader's OpenSTA and Liberty are available in the environment as `/opt/chip/technology-power-v34/bin/sta` and `/opt/chip/library/cells.lib`.

## Verification limits

The complete verifier has a 8192-second wall-time limit.
