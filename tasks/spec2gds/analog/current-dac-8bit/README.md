This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# current-dac-8bit — spec to GDS

Design an 8-bit current-sink DAC with the active-low row/column thermometer interface described in TESTING.md, choosing the topology, devices, dimensions and routing, and submit only `/app/layout.gds` with one top-level cell named `layout`. No reference-netlist LVS or fixed device inventory applies.

## Files

- [instruction.md](instruction.md): agent task statement; it points at TESTING.md for the specification and the reward formula.
- [TESTING.md](environment/TESTING.md): common physical/electrical test specification, shared with the netlist-to-GDS variant and installed in the agent image as `/app/TESTING.md`.
- `environment/`: agent image (Dockerfile, TESTING.md and the extracted-netlist ordering script `canonical_flat_pex.py`); no task-specific checker, target circuit or oracle is included.
- `tests/`: private verifier, scoring declaration (`perf_spec.txt`) and oracle layout.
- `solution/`: oracle layout and `solve.sh`, which installs it as `/app/layout.gds`.

## Scoring

Physical or functional failure: 0. Passing physical qualification and all functional gates (TT and the three bias-restored process corners): `product(axis ratio ** exponent)` (exponents below), using exact, uncapped ratios against the live oracle measurement.

Each ratio is raised to its exponent before the product is taken: 1 for dnl, linearity; 1/2 for area, power.

| Axis | Metric | Ratio |
| --- | --- | --- |
| area | layout bounding-box area, µm² | oracle / candidate |
| linearity | `tb_code_sweep.inl_worst_lsb`, LSB: worst endpoint-fit INL over TT and the ss/ff/fs corners (bias re-adjusted to restore the TT full-scale current) | (oracle + 0.01) / (candidate + 0.01) |
| dnl | `tb_code_sweep.dnl_worst_lsb`, LSB: worst sampled DNL over TT and the three corners (private fixed adjacent code pairs, including carries) | (oracle + 0.01) / (candidate + 0.01) |
| power | `tb_code_sweep.maximum_positive_input_power_w`, W, at TT | oracle / candidate |

Both variants run the same simulations and score the same metrics; the netlist variant additionally requires strict LVS against the given netlist and an exact device inventory, and the reward formula differs. The oracle is measured live during grading.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
