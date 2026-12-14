# Oracle for opamp-high-gbw (both variants)

**Replaced 2026-11-09** (owner: "opamp也看看", then "换离线opus r1"). The previous oracle measured
29,744.5792 µm² and is what every score before this date was computed against; it is kept at
`../../_work/oracle_swap_20261109/` together with the self-check evidence.

- GDS SHA-256 `aa17ac50579a630e...` (full value in `../tests/reference_layout.gds`; 269,766 bytes).
- Provenance: trial `opamp-high-gbw__VUHgufW` of job `opamp-high-gbw--claude-opus-5-5--r1`, operation
  `analog9_261104` on host 10.0.0.133. Claude Opus 5.5 with Claude Code, harness
  `ic-atlas-offline-claude-code` 2.1.273, 6 h agent limit. Its grade under the previous oracle was
  `final_score` 22.484, `otq_score` 27.221. 116 FETs.
- **Clean room**: `network_mode: "none"`, and the agent transcript contains no `git clone`, no `curl`, no
  `wget`, no `pip install` and no reference to github.com or efabless.
- Self-qualification as the live spec oracle (`_work/oracle_swap_20261109/run.opamp-high-gbw.oracle`):
  **reward 1.0**, every axis exactly 1, all functional and physical gates pass. nop: **0.0**.

Measured by the final spec verifier, this oracle vs the previous oracle (ratio > 1 means this one is better):

| Axis | Key | Previous oracle | This oracle | Ratio |
| --- | --- | --- | --- | --- |
| area | bbox µm² | 29,744.5792 | **1,049.2576** | **28.348×** |
| power | `av0.dut_quiescent_input_power_w` | 1.35620e-03 | **3.9784696126855893e-04** | **3.408×** |
| gain | `av0.av0_lin_worst` | 89,518.0 | **41,719.44** | **0.466×** |
| unity_gain_bandwidth | `av0.ugf_worst` | 2.35186e+07 | **2.2965307581974924e+07** | **0.976×** |

**Two known regressions, accepted deliberately.** Open-loop gain drops to 0.466× (less than half the previous
oracle's) and unity-gain bandwidth to 0.976×. Unlike the other three tasks swapped today, **this swap does not
fully compress the scores**: re-scoring every scored opamp trial against each candidate gives

| Oracle choice | area µm² | resulting scores (sorted) | above 1.0 |
| --- | --- | --- | --- |
| **this one (offline opus r1)** | 1,049 | **3.22, 1.21, 1.01, 1.00**, 0.55, 0.55, 0.50, 0.50, 0.50, 0.50 | **3** |
| online opus r2 (`GhHgxBm`) | 591 | 1.00, 0.63, 0.59, 0.59, 0.51, 0.51, 0.50 ×4 | 0 |
| online opus r1--oom-a2 | 2,218 | 2.40, 1.00, 0.86, 0.85, 0.54, 0.53, 0.50 ×4 | 1 |
| offline opus r2 | 1,640 | 3.14, 1.19, 1.00, 0.99, 0.55, 0.55, 0.50 ×4 | 2 |

The only candidate that compresses everything to 1.00 is the 591 µm² networked trial `GhHgxBm`, whose agent
transcript references `sky130_ef_ip` 35 times, github.com 15 times and runs 24 `curl` calls; the owner chose
the clean-room 1,049 µm² layout instead and accepted the three remaining results above 1.0 (3.22, 1.21, 1.01).

Note that this task's axes do not all point the same way: `gain` and `unity_gain_bandwidth` are
higher-is-better, so a smaller oracle does not by itself compress the scores - the yardstick also has to be
strong on gain and bandwidth. That is why offline opus r1, which is small but only reaches a gain of 41,719,
still leaves offline opus r2 (gain 132,999) above it at 3.22.
