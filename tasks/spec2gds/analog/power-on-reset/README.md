This IC Atlas adaptation reports two independent rewards: `otq_score` and
`final_score`. Reward descriptions below refer to the current `final_score`.
See `instruction.md` for the CPU-end trajectory, 50 checkpoints and offline policy.
Use the shared [Harbor 0.21.0 adapter](../../adapters/README.md) to record trusted
CPU time and switch to the declared verifier resources after the agent exits.

# power-on-reset (spec → GDS)

Design a SKY130 power-on-reset analog macro from its public specification and
submit `/app/layout.gds` (one top cell `layout`). Topology, devices and
hierarchy are free; there is no reference-netlist LVS.

Files: `instruction.md` (task and reward), `environment/TESTING.md` (complete common test:
26-port boundary, disclosed controller/bias fixture, stimuli, solver settings,
48 functional gates (nominal, the ss/ff/sf/fs corners, the trip-hysteresis floor `trip_otrip100.worst_hysteresis` >= 0.12 V, and three device-voltage ceilings: every device within 1.1 times its rated voltage, i.e. 1.8 V devices <= 1.98 V, `nfet_03v3_nvt` <= 3.63 V, 5 V devices <= 5.5 V), metric definitions), `environment/` (agent image: pinned
tools/PDK and TESTING.md only, no testbench), `tests/` (private verifier),
`solution/` (oracle GDS).

Reward: an explicit physical or functional failure scores 0; otherwise
`product(exact oracle ratio ** exponent)` over the four axes below (exponents below), uncapped
(o/c for lower-is-better, c/o for higher-is-better).

Each ratio is raised to its exponent before the product is taken: 1 for assertion_margin, reset_margin; 1/2 for area, power.

| Axis | Measurement | Direction |
| --- | --- | --- |
| area | recursive GDS bounding-box area | lower |
| assertion_margin | `supply_ramp_power.assert_delay_margin` (smallest distance from assert_delay to either edge of its 100-500 us window, over the nominal and ss/ff/sf/fs supply decks) | higher |
| reset_margin | `supply_ramp_power.reset_window_margin` (smallest distance from reset_window to either edge of its 50–300 us window, over the same five supply decks) | higher |
| power | `supply_ramp_power.p_all_ports_positive_mean` (0–4 ms all-terminal positive mean input power) | lower |

Both deck chains (4 ms supply ramp with brownout, 6 ms trip sweep) use Gear-2
integration. Agent limit: 21600 s (6 hours). Resource allocations and verifier limits are in `task.toml`.

Source and license notices: [NOTICE](environment/licenses/NOTICE) and
[SOURCE_ATTRIBUTION.txt](environment/licenses/SOURCE_ATTRIBUTION.txt).
Paths quoted in these notices are relative to the task root.
