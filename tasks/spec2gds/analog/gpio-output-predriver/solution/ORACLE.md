# Oracle for gpio-output-predriver (both variants)

**Replaced 2026-11-09** (owner: "gpio那几个你仔细看看电路，你综合考虑，选一个最好的电路", then "好，选，换"). The
previous oracle measured 3,119.65265 µm²; it and the self-check evidence are kept at
`../../_work/oracle_swap_20261109/`.

Chosen on circuit merit, not only on its score: of the seven submissions with a complete grade it is the only
clean-room one that beats the previous oracle on **all four** axes, and it wins three of them outright.

- GDS SHA-256 `9df6f908f9353576...` (full value in `../tests/reference_layout.gds`; 608,632 bytes).
- Provenance: trial `gpio-output-predriver__U48PUyf` of job `gpio-output-predriver--claude-opus-5-5--r1`,
  operation `analog9_261104` on host 10.0.0.133. Claude Opus 5.5 with Claude Code, harness
  `ic-atlas-offline-claude-code` 2.1.273, 6 h agent limit. Its grade under the previous oracle was
  `final_score` 12.474, `otq_score` 10.432 - the highest no-network score left on the benchmark before this
  swap.
- **Clean room**: `network_mode: "none"`, and the agent transcript contains no `git clone`, no `curl`, no
  `wget`, no `pip install` and no reference to github.com or efabless.
- Self-qualification as the live spec oracle (`_work/oracle_swap_20261109/run.gpio-output-predriver.oracle`):
  **reward 1.0**, every axis exactly 1, all functional and physical gates pass. nop: **0.0**.

Measured by the final spec verifier, this oracle vs the previous oracle (ratio > 1 means this one is better):

| Axis | Key | Previous oracle | This oracle | Ratio |
| --- | --- | --- | --- | --- |
| area | bbox µm² | 3,119.65265 | **2,313** | **1.349×** |
| drive_droop | `drive_droop.droop_pd_worst` | 3.2666e-03 V | **2.513e-04 V** | **12.998×** |
| turn_on_delay | `predrive_dynamics.turn_on_delay_worst` | 2.7973e-09 s | **2.3934769164934803e-09 s** | **1.169×** |
| power | `predrive_dynamics.positive_input_power_w` | 2.2899e-04 W | **1.9592338703251343e-04 W** | **1.169×** |

## Why this layout, read from its extracted netlist

239 devices, **all 239 of them 5 V thick-oxide** (`g5v0d10v5`), total channel width 326 µm, of which only
80 µm sits on the eleven IO-domain outputs - **8.9 µm per output** driving its 100 fF load.

Two deliberate choices make it the best circuit here, and both are visible in the numbers:

- **No separate level shifter.** With zero 1.8 V devices, the core-domain controls (`OUT`, `OE_N`, `SLOW`)
  drive 5 V-rated gates directly (17 devices touch the core rails). Under-driving a thick-oxide gate is safe
  for reliability, and it removes a whole stage: this is why the design is simultaneously the smallest-but-one,
  the lowest-power and the fastest. The usual risk is insufficient overdrive at the slow corner, and
  `turn_on_delay` is already defined as the worst over TT plus ss/ff/sf/fs, which it leads.
- **Modest output drive.** 8.9 µm per output is adequate with margin: slewing 100 fF across 5 V in 2.4 ns needs
  C·dV/dt = 208 µA, and a 5 V nfet at W 8.9 / L 0.5 supplies roughly four times that. Going wider is actively
  counterproductive on this task - `drive_droop` is dominated by the resistance of the output wiring rather
  than by driver strength, so a bigger driver buys a bigger predriver chain, more area and longer wires. The
  submission with nine times this drive (gpt-6-astra r2, 80.9 µm per output) measures 3× worse droop, 78%
  slower turn-on, 52% more power and 2.5× the area.

The contrast that shows this path is not easy: deepseek-flash r1 made the same two choices (all thick-oxide,
7.8 µm per output) and measures **drive_droop 0.12843 V, 500× worse than the previous oracle** - a 128 mV sag
on a pull-down control would partially turn on the external driver finger it is supposed to hold off.

## Effect on past scores

Re-scoring every gpio trial against each candidate yardstick (arithmetic on the stored raw measurements):

| Oracle choice | source | area µm² | resulting offline scores | above 1.0 |
| --- | --- | --- | --- | --- |
| **this one (offline opus r1)** | clean | 2,313 | **1.00, 0.56, 0.52, 0.50, 0.50, 0.50** | **0** |
| online opus r2--oom-a2 | networked | 2,382 | 0.64, 0.52, 0.51, 0.50, 0.50, 0.50 | 0 |
| online opus r1--oom-a2 | networked | 1,799 | 2.09, 0.69, 0.58, 0.51, 0.50, 0.50 | 1 |
| offline opus r2 | clean | 3,089 | 4.72, 1.00, 0.71, 0.53, 0.50, 0.50 | 1 |
| offline gpt-6-astra r2 | clean | 5,860 | 10.79, 1.72, 1.00, 0.57, 0.50, 0.50 | 2 |
| offline glm-5.3 r1 | clean | 76,599 | 17692.61, 2094.45, 860.46, 125.87, 7.32, 1.00 | 5 |

The two networked candidates were rejected for this oracle: `opus r2--oom-a2` has the best droop of all
(6e-05 V) but **loses to the previous oracle on turn_on_delay (0.894×)**, so it does not dominate, and
`opus r1--oom-a2` dominates but is 4× worse on droop than this layout. The last row is a reminder of how much
the choice matters: promoting the worst submission would have inflated the others to five figures.
