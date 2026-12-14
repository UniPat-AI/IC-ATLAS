# Oracle for power-on-reset (both variants)

**Replaced 2026-11-09** (owner: "por ldo先直接换oracle", then "1693"). The previous oracle was the 2026-10-31
oracle optimization at 26,916.0 µm². It is kept for reference at `../../_work/oracle_swap_20261109/` and its
measurements are what every score before this date was computed against.

This oracle is a rollout submission, not a hand-optimized design: the strongest power-on-reset layout produced
so far, promoted because it beats the previous oracle on **every** scored axis.

- GDS SHA-256 `6a441d3433f8a81e...` (full value in `../tests/reference_layout.gds`; 377,480 bytes).
- Provenance: trial `power-on-reset__77Mkp63` of job `power-on-reset--claude-opus-5-5--r1`, operation
  `analog9_261104` on host 10.0.0.133 (`/mnt/qyyang/ic_tasks_rollout/analog9_261104/jobs/claude-opus-5-5/`).
  Claude Opus 5.5 with Claude Code, harness `ic-atlas-offline-claude-code` 2.1.273, 6 h agent limit.
  Its own grade under the previous oracle was `final_score` 706.054, `otq_score` 1068.458.
- **Clean room**: that trial's container recorded `network_mode: "none"` and its agent transcript contains no
  `git clone`, no `curl`, no `wget`, no `pip install` and no reference to github.com. The design is the model's
  own work, not a derivative of a published POR IP. (The two 24-hour networked POR candidates were rejected
  for this oracle precisely because both cloned `ajcci/sky130_ajc_ip__por`; see
  `_work/logs/review_133_online_opus_20261109.md`.)
- Self-qualification as the live spec oracle (`_work/oracle_swap_20261109/run.power-on-reset.oracle`):
  **reward 1.0**, every axis exactly 1, all functional and physical gates pass. nop on the same tests: **0.0**.
- Architecture, read from the extracted netlist: an internal bandgap reference (`vbg_1v2`) feeds a ~200 nA
  current source (`ibg_200n`) that charges a 12 × 13.25 µm MIM capacitor (~318 fF); a comparator on that ramp
  sets the reset timing. 159 FETs, 9 MIM capacitors, no resistors, with long-channel (L = 2/3/6 µm) mirror
  devices. This is a temperature-compensated timer by construction, which is why it was preferred over the
  smaller networked candidates.
- **Not yet verified over temperature.** The tests fix the temperature at 27 °C (TESTING.md: "Temperature is
  27 °C"), so the timing margins below are a 27 °C result at five process corners. A bandgap-referenced
  current into a MIM capacitor should hold over −40/125 °C, but that has not been measured. Measuring it is
  our own vetting of this yardstick and needs no change to the task.

Measured by the final spec verifier, this oracle vs the previous oracle (ratio > 1 means this one is better):

| Axis | Key | Previous oracle | This oracle | Ratio |
| --- | --- | --- | --- | --- |
| area | bbox µm² | 26,916.0 | **1,693.25153** | **15.896×** |
| assertion_margin | `supply_ramp_power.assert_delay_margin` | 1.82247e-05 | **1.706628040732993e-04** | **9.364×** |
| reset_margin | `supply_ramp_power.reset_window_margin` | 7.37675e-05 | **1.0172537928998315e-04** | **1.379×** |
| power | `supply_ramp_power.p_all_ports_positive_mean` | 7.79858e-06 | **1.134024749211223e-06** | **6.877×** |

Why this one and not the smaller 587.47 µm² networked candidate: re-scoring every past POR trial against both
yardsticks (arithmetic on the stored raw measurements) shows this oracle leaves the offline results spread
across 0.46–1.00, while the 587 µm² oracle compresses all six of them into 0.49–0.59 and the task stops
telling models apart.
