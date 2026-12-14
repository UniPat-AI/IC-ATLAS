This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# low-dropout-regulator — spec to GDS

Design a sky130 low-dropout regulator with the four ports `ldo_out`, `VDD`, `GND` and `en` that meets the external requirements in TESTING.md, choosing the topology, devices, sizes and hierarchy, and submit only `/app/layout.gds` with one nonempty top-level cell named `layout`. No reference-netlist LVS or fixed device inventory applies.

## Files

- [instruction.md](instruction.md): agent task statement; it points at TESTING.md for the specification and the reward formula.
- [TESTING.md](environment/TESTING.md): common physical/electrical test specification, shared with the netlist-to-GDS variant and installed in the agent image as `/app/TESTING.md`.
- `environment/`: agent image (Dockerfile, TESTING.md and the extracted-netlist ordering script `canonical_flat_pex.py`); no task-specific checker, target circuit or oracle is included.
- `tests/`: private verifier, scoring declaration (`perf_spec.txt`) and oracle layout.
- `solution/`: oracle layout and `solve.sh`, which installs it as `/app/layout.gds`.

## Scoring

Physical or functional failure: 0. Passing physical qualification and all 49 functional gates (17 nominal, including three device voltage-rating gates, and 32 at the ss/ff/sf/fs process corners): `product(axis ratios)` over the four axes below, using exact, uncapped ratios against the live oracle measurement.

| Axis | Metric | Ratio |
| --- | --- | --- |
| area | layout bounding-box area, µm² | oracle / candidate |
| supply_feedthrough | `regulator_measurements.psrr_band_max_lin`: largest \|vout/vdd\| over the 31 AC samples 1 kHz–1 MHz, V/V | oracle / candidate |
| load_regulation | `regulator_measurements.load_regulation`: largest \|vout_noload − vout_100ma\| / 0.1 A over the nominal TT and ss/ff/sf/fs load decks, ohm | (oracle + 0.001 ohm) / (candidate + 0.001 ohm) |
| power | `regulator_measurements.p_bias_en18_net`, W | oracle / candidate |

Both variants run the same simulations and score the same metrics; the netlist variant additionally requires strict LVS against the given netlist and an exact device inventory, and the reward formula differs. The oracle is measured live during grading.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
