# Oracle for bandgap-reference (both variants)

**Replaced 2026-11-09** (owner: "bandgap就换成这个最新的493的", then "换a" after the re-scoring below). The
previous oracle measured 15,598.865 µm² and is what every score before this date was computed against; it is
kept at `../../_work/oracle_swap_20261109/` together with the self-check evidence.

This oracle is a rollout submission, promoted to compress this task's scores, which is what the owner asked
the swap to achieve.

- GDS SHA-256 `df79ac51b9760dd0...` (full value in `../tests/reference_layout.gds`; 81,526 bytes).
- Provenance: trial `bandgap-reference__vb7UkF3` of job `bandgap-reference--claude-opus-5-5--r1`, operation
  `analog9_261104` on host 10.0.0.133. Claude Opus 5.5 with Claude Code, harness
  `ic-atlas-offline-claude-code` 2.1.273, 6 h agent limit. Its grade under the previous oracle was
  `final_score` 802.415, `otq_score` 166.621 - the 802 that prompted this review.
- **Clean room**: `network_mode: "none"`, and the agent transcript contains no `git clone`, no `curl`, no
  `wget`, no `pip install` and no reference to github.com or efabless.
- Self-qualification as the live spec oracle (`_work/oracle_swap_20261109/run.bandgap-reference.oracle`):
  **reward 1.0**, every axis exactly 1, all functional and physical gates pass. nop: **0.0**.

Measured by the final spec verifier, this oracle vs the previous oracle (ratio > 1 means this one is better):

| Axis | Key | Previous oracle | This oracle | Ratio |
| --- | --- | --- | --- | --- |
| area | bbox µm² | 15,598.865 | **503.5096** | **30.980×** |
| line_regulation | `line_supply_19.line_regulation` | 2.0262564099993163e-04 | **5.117107000129906e-06** | **14.065×** |
| power | `dc_bandgap_simple.dut_total_input_power_w` | 9.12475944910922e-06 | **1.4037117587571493e-06** | **6.500×** |
| temperature_span | `dc_bandgap_simple.delta_worst` | 0.004190000000000138 | **0.007400000000000073** | **0.566×** |

**Known regression, accepted deliberately, and it is on this task's core axis.** The worst temperature span
goes from 4.19 mV to 7.40 mV - **1.77× worse**. Temperature stability is the reason a bandgap exists, so this
yardstick is weaker at the thing the task is about. No available candidate avoids this: re-scoring every
scored bandgap trial against each one gives

| Oracle choice | area µm² | temperature_span | resulting scores | above 1.0 |
| --- | --- | --- | --- | --- |
| **this one (offline opus r1)** | 504 | 0.00740 | **1.00, 0.63, 0.50, 0.50, 0.50, 0.50** | **0** |
| online opus r2--transport-a3 (the 493) | 3,593 | 0.00550 | 2.43, 1.00, 0.50, 0.50, 0.50, 0.50 | 1 |
| offline kimi r2 | 5,854 | 0.00228 | 1117.83, 289.59, 1.00, 0.52, 0.50, 0.50 | 2 |
| offline gpt-6-astra r2 | 2,052 | **0.00135** | 1.39e11, 3.60e10, 6.22e7, 1.91e6, 6492, 1.00 | 5 |

Note the fourth row: gpt-6-astra r2 is the only submission with a temperature span **better** than the
previous oracle (3.1× better), but its area and power are poor enough that promoting it would inflate every
other score to absurdity. So on this task "best design" and "best yardstick" point at different layouts, and
the swap chose the yardstick. If temperature drift is later made a gate rather than only an axis, this
oracle has to be revisited first.
