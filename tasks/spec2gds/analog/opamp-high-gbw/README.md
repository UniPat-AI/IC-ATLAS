This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# opamp-high-gbw — spec to GDS

Design a high-bandwidth sky130 amplifier with a topology of your choice and
submit only `/app/layout.gds` (one top-level cell `layout`). The verifier checks
physical qualification, then runs the common opamp measurement (av0 and cmrr
fixtures on C-only extracted PEX, plus the supply-rail integrity ramp on a
supply-net-R netlist) on the submission and on the live private oracle layout.

Files: [instruction.md](instruction.md) (short task statement),
[TESTING.md](environment/TESTING.md) (interface, test method and scoring; installed at `/app/TESTING.md`),
[task.toml](task.toml) (limits and resources), `environment/` (agent image),
`tests/` (verifier) and `solution/` (reference solution).

Reward: a physical or functional failure earns 0; passing both earns
`product(ratio ** exponent)` over all four axes (exponents below), using exact, uncapped live-oracle
ratios (o/c for lower-is-better, c/o for higher-is-better).

Each ratio is raised to its exponent before the product is taken: 1 for gain; 1/2 for area, power, unity_gain_bandwidth.

Axes: area (recursive bounding box, lower), gain `av0.av0_lin_worst` (higher),
unity_gain_bandwidth `av0.ugf_worst` (higher), each the lowest value over TT and
the ss, ff, sf and fs global FET corners, and power
`av0.dut_quiescent_input_power_w` (W, lower). Gain and unity-gain bandwidth
trade off against each other and against stability.

Functional gates include input offset within ±1 mV, phase margin 54.4–180
degrees and 100 kHz CMRR `cmrr.cmrr_100k_bounded` (dB, native value clipped at a
120 dB measurement ceiling) of at least 82.1 dB; CMRR is not a scored axis. A
supply-rail integrity gate keeps `pi.rails_offset_v`, the offset of a
quasi-static input ramp on a second netlist with wire resistance on the supply
nets only, within ±0.1 mV (the ramp step).
At TT and those corners the amplifier must turn on within 20 µs of `ena` rising and
off within 5 µs of it falling, and draw at most 1 µA from avdd while disabled.
Devices must stay within 1.1 x their rated voltage
(`av0.`/`cmrr.`/`ena_toggle.device_overstress_thin_v` <= 1.98 V, `..._3v3_v` <= 3.63 V,
`..._thick_v` <= 5.5 V).

Agent limit: 21600 s (6 hours). Resource allocations and verifier limits are in `task.toml`.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
