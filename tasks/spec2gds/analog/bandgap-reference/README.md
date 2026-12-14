This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# bandgap-reference — spec to GDS

Design a temperature-stable 1.2 V bandgap reference in sky130A, choosing the topology, devices, dimensions and routing, and submit only `/app/layout.gds` with one top-level cell named `layout`. No reference-netlist LVS or fixed device inventory applies.

## Files

- [instruction.md](instruction.md): agent task statement; it points at TESTING.md for the specification and the reward formula.
- [TESTING.md](environment/TESTING.md): common physical/electrical test specification, shared with the netlist-to-GDS variant and installed in the agent image as `/app/TESTING.md`.
- `environment/`: agent image (Dockerfile, TESTING.md and the extracted-netlist ordering script `canonical_flat_pex.py`); no task-specific checker, target circuit or oracle is included.
- `tests/`: private verifier, scoring declaration (`perf_spec.txt`) and oracle layout.
- `solution/`: oracle layout and `solve.sh`, which installs it as `/app/layout.gds`.

## Scoring

Physical or functional failure: 0. Passing physical qualification and all 76 functional gates (VBG window over temperature at TT and at the ss/ff/sf/fs process corners and at five TT 27 °C supply OPs across 1.62–1.98 V, power-up settling to the DC solution without oscillation, and MOS junction forward bias at most 0.3 V): `product(axis ratio ** exponent)` (exponents below), using exact, uncapped ratios against the live oracle measurement.

Each ratio is raised to its exponent before the product is taken: 1 for temperature_span, line_regulation; 1/2 for area, power.

| Axis | Metric | Ratio |
| --- | --- | --- |
| area | layout bounding-box area, µm² | oracle / candidate |
| power | `dc_bandgap_simple.dut_total_input_power_w`, W | oracle / candidate |
| temperature_span | `dc_bandgap_simple.delta_worst`, V: worst temperature span over the TT and ss/ff/sf/fs sweeps | (oracle + 1e-8 V) / (candidate + 1e-8 V) |
| line_regulation | `line_supply_19.line_regulation`, V: max − min of VBG over VDD = 1.62–1.98 V (five OPs), TT, 27 °C | (oracle + 1e-5 V) / (candidate + 1e-5 V) |

Both variants run the same simulations and score the same metrics; the netlist variant additionally requires strict LVS against the given netlist and an exact device inventory, and the reward formula differs. The oracle is measured live during grading.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
