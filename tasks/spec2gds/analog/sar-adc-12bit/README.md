This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# sar-adc-12bit — spec to GDS, version 3.0.0

Design a 12-bit SAR charge-DAC/comparator core in sky130 with a topology of
your choice and submit only `/app/layout.gds` (one top-level cell `layout`).
The verifier checks physical qualification, then runs the common forced-code
boundary measurement (private fixed inputs in both code directions plus ±10%
digital-supply corner cases and global FET and R/C process-corner cases, on
C-only extracted PEX) on the submission and on the live
private oracle layout. It also requires a monotonic converter, an input held by
`adc_hold` and devices within their voltage ratings. The finite forced-code test does not establish ENOB,
full-code linearity or autonomous SAR conversion.

Files: [instruction.md](instruction.md) (short task statement),
[TESTING.md](environment/TESTING.md) (interface, test method and scoring; installed at `/app/TESTING.md`),
[task.toml](task.toml) (limits and resources), `environment/` (agent image),
`tests/` (verifier) and `solution/` (reference solution).

Reward: a physical or functional failure earns 0; passing both earns
`r_area^0.5 × r_boundary_error × r_process_corner_shift × r_power^0.5`,
using exact, uncapped live-oracle ratios (o/c for area and power, (o+1)/(c+1)
for boundary error and process-corner shift with their fixed 1 LSB offset).

Axes: area (top-cell bounding box, lower), boundary_error
`adc_multi_boundary.boundary_error_max_lsb` (LSB, lower, nonnegative),
process_corner_shift `adc_multi_boundary.process_corner_shift_max_lsb` (worst
process-corner boundary drift from nominal, LSB, lower, nonnegative) and power
`adc_multi_boundary.maximum_positive_input_power_w` (W, lower).

Agent limit: 21600 s (6 hours). Resource allocations and verifier limits are in `task.toml`.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
