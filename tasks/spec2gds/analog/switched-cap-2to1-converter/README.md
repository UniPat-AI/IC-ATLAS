This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# switched-cap-2to1-converter — specification to GDS, version 3.0.0

Design a SKY130 midrail generator that produces approximately 0.9 V from 1.8 V, clocked at 32768 Hz. Choose topology, devices, sizes and hierarchy; there is no target netlist, fixed inventory or reference LVS. Submit only `/app/layout.gds`, with exactly one nonempty top-level cell `layout` and physical ports `VDD`, `VSS`, `clk`, `vcm`.

Files:

- [instruction.md](instruction.md): agent task, scoring and time limit.
- [TESTING.md](environment/TESTING.md), installed as `/app/TESTING.md`: the common physical and electrical experiment.
- `environment/`: agent image with the pinned tools/PDK and TESTING.md; task-specific testing code and the oracle remain private.
- `tests/`: private verifier; `tests/perf_spec.txt` declares the functional gates and the scored electrical metrics.
- `solution/`: oracle layout (SHA256 `44e16e1bfafd0c92a6203f347ac896d5fa46aecdb8484bada3d3b05d41e0c826`, bounding-box area 3214.41 um²).
- `tests/native_manifest.json`: integrity hashes checked by the host launcher.

Both variants run the same C-only PEX transient, with up to four fresh refinement runs (Tmax 50 ns down to 6.25 ns), on the candidate and the live oracle. Function requires 48 gates: late-window `vcm_avg`, `vcm_min` and `vcm_max` in [0.85, 0.93] V and `vcm_cycle_drift_v` <= 0.0002 V (0.2 mV); supply tracking from a rerun of the same fixture at VDD = 1.6 V, `vcm_avg_vdd1p6` in [0.755, 0.827] V and `vcm_supply_slope` in [0.40, 0.60]; and, from one loaded run of the accepted fixture with R1 = 4.5 MOhm (about 200 nA), `vcm_avg_load` in [0.70, 0.93] V, `load_efficiency` in [0.55, 1.0] and `load_current_gain` >= 1.41 (any linear divider, diode stack or follower has efficiency <= vcm/VDD and current gain <= 1, so a genuine switched-capacitor converter is required); all nine must also hold at the global FET corners ss, ff, sf and fs (36 more gates `converter_measurements_<c>.*`); no device may exceed its voltage rating over the whole transient from t = 0 (`converter_measurements.device_overstress_thin_v` <= 1.98 V, `device_overstress_3v3_v` <= 3.63 V, `device_overstress_thick_v` <= 5.5 V; 3 gates); the common numerical refinement checks must also qualify, otherwise grading raises a grading exception. Both variants score the same axes:

| Axis | Metric | Direction |
| --- | --- | --- |
| area | GDS bounding-box area, um² | lower |
| power | `converter_measurements.dut_total_input_power_nw`, nW | lower |
| efficiency | `converter_measurements.load_efficiency_worst`: smallest loaded-run efficiency over TT, ss, ff, sf and fs, dimensionless | higher |
| output_impedance | `converter_measurements.output_impedance_ohm`: largest over TT, ss, ff, sf and fs of \|vcm_avg − vcm_avg_load\| / measured load current (100 MOhm light-load run vs 4.5 MOhm loaded run), ohm | lower |

Physical or functional failure earns 0; passing both earns `(oracle_area/candidate_area)^0.5 * (oracle_power/candidate_power)^0.5 * (candidate_efficiency/oracle_efficiency) * ((oracle_impedance + 1000 ohm)/(candidate_impedance + 1000 ohm))^0.5`, uncapped. Agent time is 21600 s; each performance leg is 13335 s including cleanup (distinct candidate and oracle legs run concurrently), the verifier is 61200 s with 8 CPU/16 GiB, and agent resources are 4 CPU/64 GiB.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
