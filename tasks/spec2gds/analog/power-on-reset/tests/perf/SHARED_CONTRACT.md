This directory is the single POR scientific engine used by both task adapters.
It accepts physical GDS only, via `run_perf.sh [--pex] [layout.gds]`; `--pex`
is a compatibility spelling and does not select a different simulation.

The engine is independent of branch and reference topology. Its sibling
`physical_checks` directory supplies the common native-interface and namespace
support. Candidate names come only from the candidate's extracted topology.
The same C-only extraction, deterministic ordering, 26-port current-meter
boundary, external digital controller, two source decks, explicit solver
settings and functional requirements apply to every invocation. The same two
decks also run at the ss, ff, sf and fs global FET corners (only `.lib`
differs; own work directory each), with the same functional gates and no corner
power. Corner assert_delay and reset_window also enter
`supply_ramp_power.worst_assert_delay` and `.worst_reset_window`; corner otrip_r
and otrip_f also enter the `trip_otrip100.worst_hysteresis` floor. Each
worst-case value exists only when all five conditions have its inputs; absence
fails function or scores 0 on its axis and is never a grading ERROR. The nominal
supply deck also saves the terminal nets of every rated DUT device;
`device_stress.py` reduces them to the three device-voltage ceilings (1 ns
sustained; missing data from a completed deck is an ERROR).

All three reset outputs are required. The existing startup and recovery pulses,
valid logic levels, trip thresholds, force controls, supply histories and
measurement windows are unchanged. No `.ic`, `.nodeset` or `uic` is added.
The avdd source card contains both DC3.3 and PWL; existing actual transient
initial-solution records start avdd at0 V with dvdd1.8 V. A DC field alone does
not demonstrate a3.3 V precharged transient state. This is not an unpowered
cold-start qualification.

Every supply invocation emits both power metrics from one actual trajectory:

- `p_all_ports_positive_mean`: sum of each physical terminal's positive
  Vport*I_into_DUT energy over0–4 ms, divided by4 ms; external-controller own
  loss is outside the boundary, while energy it delivers into macro pins counts.
- `p_active`: -(3.3*mean I(Vavdd)+1.8*mean I(Vdvdd)) over1.90–2.10 ms, reduced
  from the complete saved rail-current vector. It preserves the original nominal
  voltage weighting, signed currents and window; it is not an integral of
  instantaneous supply voltage times current and has no positive clipping.
- `p_static` and original rail currents retain their historical fixed window;
  original native scalar metrics remain under `legacy_native_metrics`.

Power, timing, functions and mandatory data have the same implementation for
both adapters. Each task retains its own physical eligibility policy and reward
formula outside this directory. Fixed-netlist LVS/inventory belongs to the R4
adapter and does not replace or reconfigure these scientific tests.

Status: STAGED, SCIENCE_HOLD. Same-GDS gen2 S3 nominal and the one250 ns probe
missed recovery reset; the probe additionally exposed an invalid internal
voltage trajectory. R4's old hierarchy passed two nominal executions. Sharing
one generalized engine removes the execution-form mismatch; it does not make
the current seed scientifically qualified. No native execution or new acceptance
is claimed by this staged source.

Common acquisition API: `perf.measurement.run` and `measure_pair` own completion, resources, evidence, error types and strict timestamp-only invocation-local live-oracle reuse. Score adapters import the same exception objects and cannot select a different harness or experiment. Every live oracle must pass the same six functional gates and common positive delay/two-power domains before identity reuse. Whole-leg6600s, two concurrent5400s native budgets,64MiB retained evidence per invocation; no cross-job cache. Distinct candidate/oracle GDS legs run concurrently (at most four native decks at once); an identical pair runs one leg.

Required-data validation is independent of function outcome. The three status
metrics sequence_ok/outputs_ok/trip sequence_ok and p_active/p_static/
p_all_ports_positive_mean must always be present and finite in a completed
acquisition; candidate_function_failed cannot waive them. Every provided metric
must be finite. Supply sequence_ok=1 requires assert_delay and reset_window;
trip sequence_ok=1 requires otrip_r and otrip_f. A failed corresponding sequence
may omit timing/threshold values for genuinely absent edges, but cannot omit
power/status data or encode undefined edges as NaN. A complete functional failure
retains the task's existing score; missing required data is ERROR. An invalid
oracle remains ERROR in every case.
