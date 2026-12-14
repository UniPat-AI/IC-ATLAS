# Oracle for low-dropout-regulator (both variants)

**Replaced 2026-11-09** (owner: "por ldo先直接换oracle", then "那就换opus"). The previous oracle measured
96,164.3658 µm² and is what every score before this date was computed against; it is kept at
`../../_work/oracle_swap_20261109/` together with the self-check evidence.

This oracle is a rollout submission, not a hand-optimized design: promoted because it is the choice that
compresses this task's scores into a usable range, which is what the owner asked the swap to achieve.

- GDS SHA-256 `1f5ecfed95de0e7b...` (full value in `../tests/reference_layout.gds`; 1,135,760 bytes).
- Provenance: trial `low-dropout-regulator__QUhpRQ2` of job
  `low-dropout-regulator--claude-opus-5-5--r1--retry1`, operation `analog9_261104` on host 10.0.0.133
  (`/mnt/qyyang/ic_tasks_rollout/analog9_261104/jobs/claude-opus-5-5/`). Claude Opus 5.5 with Claude Code,
  harness `ic-atlas-offline-claude-code` 2.1.273, 6 h agent limit. Its grade under the previous oracle was
  `final_score` 136.934, `otq_score` 143.509.
- **Clean room**: that trial's container recorded `network_mode: "none"` and its agent transcript contains no
  `git clone`, no `curl`, no `wget`, no `pip install` and no reference to github.com or efabless. The design is
  the model's own work.
- Self-qualification as the live spec oracle (`_work/oracle_swap_20261109/run.low-dropout-regulator.oracle`):
  **reward 1.0**, every axis exactly 1, all functional and physical gates pass. nop on the same tests: **0.0**.
- Pass device, read from the extracted netlist: 316 devices, of which 274 sit on `ldo_out` for a total channel
  width of 1,255 µm, i.e. about 0.08 mA/µm at the 100 mA load - a conservative, realistic current density, not
  a minimum-size device pretending to carry 100 mA. 7 MIM capacitors, 7 resistors, no floating ports, worst
  thin-oxide stress 1.743 V against the 1.98 V limit.

Measured by the final spec verifier, this oracle vs the previous oracle (ratio > 1 means this one is better):

| Axis | Key | Previous oracle | This oracle | Ratio |
| --- | --- | --- | --- | --- |
| area | bbox µm² | 96,164.3658 | **4,790.59883** | **20.074×** |
| load_regulation | `regulator_measurements.load_regulation` | 0.00172 | **0.0007299999999998974** | **2.358×** |
| power | `regulator_measurements.p_bias_en18_net` | 2.39995e-04 | **3.571409682425608e-05** | **6.720×** |
| supply_feedthrough | `regulator_measurements.psrr_band_max_lin` | 0.0244014 | **0.028448816687060886** | **0.858×** |

**Known regression, accepted deliberately.** This oracle's supply feedthrough is 0.858× the previous
oracle's, i.e. 17% worse: it is the one axis where the old oracle was better. It was promoted anyway because
the owner's goal for the swap was to compress this task's scores, and re-scoring every past trial against each
available candidate (arithmetic on the stored raw measurements) gives:

| Oracle choice | area µm² | resulting offline scores | above 1.0 |
| --- | --- | --- | --- |
| **this one (opus r1--retry1)** | 4,791 | **1.00, 0.78, 0.58, 0.52, 0.50** | **0** |
| gpt-6-astra r2 (dominates on every axis) | 20,104 | 1.41, 1.00, 0.65, 0.53, 0.50 | 1 |
| opus r2 | 3,237 | 3.53, 2.17, 1.00, 0.60, 0.50 | 2 |
| gpt-6-astra r1 | 22,545 | 15.07, 8.52, 2.90, 1.00, 0.50 | 3 |
| deepseek-flash r1 | 22,534 | 133530, 73510, 22029, 4583, 1.00 | 4 |

The alternative that beats the old oracle on all four axes (gpt-6-astra r2) is 4.2× larger in area and leaves
one past trial at 1.41. Note also that the `supply_feedthrough` axis is measured as the largest |vout/vdd| over
only 31 AC samples from 1 kHz to 1 MHz, so a peak between grid points is not seen; the same axis swung from
0.79× to 185× across runs of one model on this task, which is why a 17% difference on it was not treated as
decisive.
