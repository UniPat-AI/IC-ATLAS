# Oracle for sar-adc-12bit (spec variant)

**Replaced 2026-11-09** (owner: "要保证禁网的reward都低一点，你看看那边的adc"). The previous oracle measured
63,449.4482 µm² and is what every score before this date was computed against; it is kept at
`../../_work/oracle_swap_20261109/` together with the self-check evidence. The fixed-netlist variant is **not**
changed: its 210 published rollouts were scored against its own oracle.

- GDS SHA-256 `e89068a540d2563399e20891d979a5d997541a331154a9553055f3754d6d8e13` (126,294 bytes).
- Provenance: trial `sar-adc-12bit__vmaQwL7` of job `sar-adc-12bit--claude-opus-5-5--r1`, operation
  `analog9_261104` on host 10.0.0.133. Claude Opus 5.5 with Claude Code, harness
  `ic-atlas-offline-claude-code` 2.1.273.
- **It is that trial's checkpoint-2 submission, not its final one.** The final layout lost its boundary
  measurement and graded `final_score` 0.0; checkpoint 2 passed all nine functional gates and all physical
  checks with quality product 8549.47, which is also the trial's `otq_score` 3347.96. The file is
  byte-identical to `agent/checkpoint_inputs/iter_002/layout.gds` and to the `input_sha256` the verifier
  recorded for that measurement, so it is the agent's own submitted geometry, not a re-export.
- **Clean room**: the container recorded `network_mode: "none"` with
  `model_transport: fixed-inference-unix-socket`, and the whole agent directory plus `trial.log` contain no
  `git clone`, `curl`, `wget`, `pip install`, `ls-remote`, and no reference to github.com, efabless or
  `sky130_ef_ip`.
- Self-qualification as the live spec oracle (`_work/oracle_swap_20261109/run.sar-adc-12bit.oracle`):
  **reward 1.0**, all four axes exactly 1, nine of nine gates pass. nop: **0.0**. The four values it
  re-measures are digit-for-digit identical to the archived checkpoint report of six days earlier, which is
  why the re-score below is exact arithmetic and needed no candidate re-simulation.

Measured by the final spec verifier, this oracle vs the previous oracle (ratio > 1 means this one is better):

| Axis | Key | Previous oracle | This oracle | Ratio |
| --- | --- | --- | --- | --- |
| area | bbox µm² | 63,449.4482 | **974.18** | **65.131×** |
| power | `adc_multi_boundary.maximum_positive_input_power_w` | 7.388442204834431e-04 | **6.754352267118739e-06** | **109.388×** |
| boundary_error | `adc_multi_boundary.boundary_error_max_lsb` | 3.5 | **1.5** | **1.800×** |
| process_corner_shift | `adc_multi_boundary.process_corner_shift_max_lsb` | 1.0 | **2.0** | **0.667×** |

**One known regression, accepted deliberately.** Corner robustness halves: the worst code boundary moves 2 LSB
across process corners instead of 1 LSB. Every other axis improves, two of them by about two orders of
magnitude.

## Why this layout, read from its extracted netlist

272 devices: **159 `cap_mim_m3_1` unit cells (1 µm × 1 µm, 2.650 fF each, 421.4 fF in total)**, 105 1.8 V FETs
and 8 thick-oxide 5 V FETs. It is a textbook **split binary charge-redistribution DAC with bottom-plate
sampling**, and the extraction shows every piece of it:

- Two summing nodes, `a_60_3136#` (upper) and `a_5542_3136#` (lower), joined by **one bridge capacitor**
  (1.045 units, `X25`). Each node carries six binary plate groups of 32 / 16 / 8 / 4 / 2 / 1 units - 6 + 6 = 12
  bits, 63 units a side, 159 with the bridge and the sampling plate.
- A **32-unit sampling plate** on the upper node, driven from `adc_in` through a complementary thick-oxide
  transmission gate (`X142` nfet_g5v0d10v5 and `X256` pfet_g5v0d10v5, both w=1 l=0.5), which is what makes the
  input path good for the full 3.3 V swing.
- 24 FETs gated by `adc_dac_val[0..11]`, two per bit: one CMOS inverter per bit driving its plate group.
- An inverter-chain comparator ending in `X119`/`X255` on `adc_comp_out`, with eight `adc_hold`-gated devices
  for the sample/hold.

**It can actually resolve 12 bits, and that is the reason to prefer it.** With 421.4 fF of PDK capacitance the
sampling noise is √(kT/C) = 99.2 µV, which is 5.5× below the kT/C floor for a 12-bit converter over the task's
3.3 V reference (76.6 fF). Referred to its own summing node the DAC swing is 1.100 V, so one LSB is 268.6 µV
against 127.6 µV of noise - **0.475 LSB, i.e. 12 bits with 2.1× margin.** For contrast, the five-figure
networked submission (`analog9_slack_online_opus55_261106` opus r2, 58624.13) builds its DAC entirely from
routing parasitics: 3.794 fF of signal capacitance on a 14.415 fF node, 536 µV of noise against a 103.6 µV
LSB - **5.2 LSB, about 9.6 effective bits.** The spec scores neither noise nor mismatch, so that design is
not disqualified by any gate; promoting this one simply stops rewarding it.

**The one shortcut it does take**, stated plainly: the plates switch between `adc_vCM` (1.65 V) and `vssa`
rather than between `adc_vrefH` and `adc_vrefL`, so full scale is half the available reference and 6 dB is
given away. `adc_vrefH`, `adc_vrefL`, `adc_trim` and `vssd` touch no device, which is consistent with
TESTING.md's declared compatible same-net groups collapsing them onto `vdda`/`vssa`; `adc_reset`, `adc_ena`
and `vccd` are genuinely unused - the 1.8 V logic is powered from `adc_vCM`, which is also why the worst
thin-oxide stress is 1.89 V against the 1.98 V limit. None of this is hidden from the grade: the nine gates
pass and `process_corner_shift` 2.0 is where the cost shows up.

## Effect on past scores

Because a candidate's own measurements do not change, swapping oracle O1 → O2 multiplies **every** candidate's
axis product by one constant, K = 1 / (the promoted layout's product under the old oracle) = 1 / 8549.467.
So `otq' = otq / 8549.467` and `final' = 0.5 + (final − 0.5) / 8549.467` exactly.

| | trial | old final | old otq | new final | new otq |
| --- | --- | --- | --- | --- | --- |
| offline | claude-opus-5-5 r1 | 0.0 | 3347.9623 | 0.0 | **0.3916** |
| offline | gpt-6-astra r2 | 0.0 | 19.9072 | 0.0 | 0.0023 |
| offline | claude-opus-5-5 r2 | 0.0 | 13.4672 | 0.0 | 0.0016 |
| offline | gpt-6-astra r1 | 2.1628 | 1.8912 | **0.5002** | 0.0002 |
| offline | nine further trials | 0.0 | 0.0 | 0.0 | 0.0 |
| networked | claude-opus-5-5 r2 | 58624.1312 | 43821.0608 | 7.3570 | 5.1256 |
| networked | claude-opus-5-5 r1--oom-a2 | 762.7457 | 646.7710 | 0.5892 | 0.0757 |

**No no-network reward is above 1 any more**: the offline maxima become `final_score` 0.5002 and `otq_score`
0.3916, down from 2.1628 and 3347.96. This candidate is the only choice that achieves it. Every gate-passing
clean-room layout, ranked by its old product, is: this one 8549.47, then opus r1 checkpoint 0 at 256.94,
gpt-6-astra r2 checkpoint 6 at 34.12, opus r2 at 19.40, and nine more below 18. Promoting the runner-up would
leave the offline maximum at `otq` 13.03, and the third choice at 98.13, so nothing weaker than checkpoint 2
clears the 3347.96 it has to beat.

**What this costs, so it is not discovered later.** At this strength `final_score` stops separating the one
offline trial that built a working 12-bit ADC (gpt-6-astra r1, now 0.5002) from a trial that submitted nothing
(0.0) - the product term is 3.9e-4, and 0.5 is the formula's floor for a qualified submission. The ranking
survives only in `otq_score`, which still spreads the four graded offline trials over three orders of
magnitude (0.3916 / 0.0023 / 0.0016 / 0.0002). If the task is later expected to discriminate on
`final_score`, this oracle is the first thing to revisit.
