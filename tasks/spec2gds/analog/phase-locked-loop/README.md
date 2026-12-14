This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# phase-locked-loop — spec to GDS, version 3.0.0

Design a sky130 integer-N PLL frequency-synthesizer macro with a topology of
your choice and submit only `/app/layout.gds` (one nonempty top-level cell
`layout`). The verifier checks physical qualification, then runs the common
measurement on C-only extracted PEX of the submission and of the live private
oracle layout at a 20 ps step: open-loop points (control 0.45 V and 0.80 V, a trim
step, and ua[0] driving 1 pF), closed-loop lock points with ua[1] undriven at
private divider-code/reference combinations, and the global FET corners
ss, ff, sf, fs. These tests do not qualify lock range, jitter beyond the
late-window spread, or supply/temperature variation.

Files: [instruction.md](instruction.md) (task), [TESTING.md](environment/TESTING.md)
(common test contract, installed at `/app/TESTING.md`),
[SCORE_SPEC.md](environment/SCORE_SPEC.md) (this variant's scoring),
[SCORE_NETLIST.md](environment/SCORE_NETLIST.md) (clarifies that fixed-netlist scoring does
not apply), [task.toml](task.toml) (limits and resources), `environment/`
(agent image), `tests/` (verifier) and `solution/` (reference solution).

Reward: a physical or functional failure earns 0; passing both earns
`product(axis ratio ** exponent)` over all four axes (exponents below), using exact, uncapped
live-oracle ratios (o/c for lower-is-better, c/o for higher-is-better,
(o + 1e-3)/(c + 1e-3) for lock_jitter).

Each ratio is raised to its exponent before the product is taken: 1 for lock_jitter; 1/2 for area, power, tuning_range.

Axes: area (recursive bounding box, lower), lock_jitter
`pll_lock_response.worst_period_spread` (largest lock-point period spread,
lower), tuning_range `pll_control_response.worst_frequency_ratio` (f at ua[1]=0.80 V
over f at 0.45 V, higher) and power
`pll_lock_response.worst_settled_input_power_w` (W, lower).

Agent limit: 21600 s (6 hours). Resource allocations and verifier limits are in `task.toml`.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
