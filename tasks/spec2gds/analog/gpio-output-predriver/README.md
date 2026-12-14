This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# gpio-output-predriver — spec to GDS

Design the sky130 GPIO output-predriver macro described in TESTING.md (all DM_H drive modes, output disable and hold), with 1.8 V core and 5 V IO domains, choosing the topology, devices, dimensions and routing, and submit only `/app/layout.gds` with one top-level cell named `layout`. No reference-netlist LVS or fixed device inventory applies.

## Files

- [instruction.md](instruction.md): agent task statement; it points at TESTING.md for the specification and the reward formula.
- [TESTING.md](environment/TESTING.md): common physical/electrical test specification, shared with the netlist-to-GDS variant and installed in the agent image as `/app/TESTING.md`.
- `environment/`: agent image (Dockerfile, TESTING.md and the extracted-netlist ordering script `canonical_flat_pex.py`); no task-specific checker, target circuit or oracle is included.
- `tests/`: private verifier, scoring declaration (`perf_spec.txt`) and oracle layout.
- `solution/`: oracle layout and `solve.sh`, which installs it as `/app/layout.gds`.

## Scoring

Physical or functional failure: 0. Passing physical qualification and all 1249 functional gates (including drive droop `drive_droop.droop_pd` in [0, 0.2] V, fast-mode break-before-make `bbm_rise` >= 1 ns and `bbm_fall` >= 1.1 ns, slow-mode `bbm_rise_slow` >= 8.6 ns and `bbm_fall_slow` >= 22 ns, slow/fast turn-on ratios `slow_rise_ratio` >= 4.4 and `slow_fall_ratio` >= 9.3, static levels of all ten driver controls PU_H_N[3:0], PD_H[4:0], DRVHI_H in 22 output-mode states, and every device within 1.1 x its rated voltage (`predrive_dynamics.device_overstress_thin_v` <= 1.98 V, `..._3v3_v` <= 3.63 V, `..._thick_vgs_v` <= 5.6 V, `..._thick_vds_v` <= 11.55 V)): `area_ratio * turn_on_delay_ratio * drive_droop_ratio * power_ratio`, using exact, uncapped ratios against the live oracle measurement.

| Axis | Metric | Ratio |
| --- | --- | --- |
| area | layout bounding-box area, µm² | oracle / candidate |
| turn_on_delay | `predrive_dynamics.turn_on_delay_worst`, the largest max(`td_rise_pu`, `td_fall_pd`) over TT and the ss, ff, sf and fs global FET corners, s | oracle / candidate |
| drive_droop | `drive_droop.droop_pd_worst`, the largest magnitude over TT and the ss, ff, sf and fs global FET corners, V | (oracle + 1e-7 V) / (candidate + 1e-7 V) |
| power | `predrive_dynamics.positive_input_power_w`, W | oracle / candidate |

Turn-on delay and drive droop trade off: a stronger PD_H[4] hold-down that lowers droop loads the driven node and slows its turn-on.

Both variants run the same simulations and score the same metrics; the netlist variant additionally requires strict LVS against the given netlist and an exact device inventory, and the reward formula differs. The oracle is measured live during grading.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
