# Altered OpenSTA annotation-source activity revision 2

This is an explicitly modified OpenSTA 3.1.0 build from upstream commit f2f431abf02a409f3e46aa8d95557353ef6f6a3a. It adds annotation source seeding and read-only activity audit commands. Original timing/power, Liberty table interpolation, slew limiting, units and voltage formulas are unchanged. The old toolchain remains untouched.

Run `bin/sta -no_init -exit script.tcl`. The wrapper uses only bundled runtime/loader/Tcl. Copy the complete bin/install/rootfs trees and pin all regular files and symlink targets from pins.json. Public consumers should use relative pins rooted at their neutral deployment, with exact bytes/link parity; private evidence paths are not public assets.

## Audit ABI (fixed revision 2)

After read_vcd, enumerate the exact connected physical-pin ledger and take **all raw snapshots before any power computation**. `get_pins -hierarchical *` also returns library-internal IQ/IQN state pseudo-pins: those are not netlist connections and must not be silently included in or confused with the physical-pin coverage ledger. Top ports can be converted with `sta::get_port_pin $port`. Leaf pins are Pin objects from `get_pins`.

- `sta::power_activity_audit_version` returns 2.
- `sta::power_activity_annotation_values $pin` returns `[annotated density_per_s duty origin_enum]` without ensureActivities or mutation. Missing annotation returns `[0 -1 -1 8]`.
- Invoke ordinary `report_power` or `sta::design_power [sta::cmd_scene]` to run native Sta setup and propagation.
- `sta::power_activity_consumed_values $pin [sta::cmd_scene]` returns `[annotated_now current_map_density_per_s current_map_duty current_map_origin findActivity_density_per_s findActivity_duty findActivity_origin native_min_rf_slew_seconds]`.

The current-map columns may already have been changed by the original native slew clamp. They are not an independent original-VCD record. Compare the pre-propagation snapshot and actual findActivity against an independently counted/cropped VCD with complete name/physical-pin closure. Require every physical pin to be annotated; fail closed on clock/global/input/unknown substitutes. A native constant override is only consistent with zero transitions and matching constant duty. Native original cap is density <= 1/min_rf_slew; this unchanged native behavior must be explicit and checked, never used to invent activity. Our actual fixture exercised no clamp, not a full empirical validation of extrapolated slew behavior.

Origin enum: global=0, input=1, user=2, vcd=3, saif=4, propagated=5, clock=6, constant=7, unknown=8. Native densities are transitions/s; duty is unitless; min_rf_slew is seconds. `sta::design_power` returns six groups [internal_W switching_W leakage_W total_W], first group is design total.

## Exact qualification scope

Actual RID 20261103T033512-315dc072 built the isolated revision in 74.24s, exit0 and owned-container cleanup passed. RID 20261103T035003-29a7978f exercised an original autonomous counter's retained own VCD and a freshly compiled/replayed 100-cycle mixed DFF/XOR circuit. Old/new use identical Liberty, input transitions, loads, constraints and VCD. All 77 counter / 7 mixed physical pins independently match pre-annotation and actual consumed values including clock pins; internal pseudo-pins are explicitly listed. Counter old internal/switching =0/0; revised=5.592803972831462e-6 / 2.22611561184749e-6 W. Mixed gold and full physical-pin activity audit passed. Seven pure negative guards reject absent pin/annotation, changed density/duty and clock/unknown fallback. See private release evidence references; this does not claim full task P qualification, model/gold equivalence beyond these fixtures, or repair any X-knownness failure.

## Sources / rebuilding / licenses

sources contains the original pinned OpenSTA and CUDD archives, all three complete modified Power source files, a unified diff, original full build instructions and exact incremental actual-build package/compiler evidence. To rebuild from original source, extract the two archives under /work and overlay sources/modified/power/* into OpenSTA's power directory (or apply the diff). Build CUDD and then OpenSTA using sources/build-source.sh, replacing its -j4 by -j2 if using the same 2 CPU tiny envelope; the actual revision used preserved fixed ABI object copies and sources/incremental-build-activity.sh, with the original Ubuntu24.04 base image sha256:69f919497cada9a8611f3de61df902d9f94bf20f84552ef5bd93125c38608ef9 and GCC13. No host compiler/runtime is borrowed at execution. Build package trace is retained, but apt dependency archives were not all archived and rebuilding on mutable apt mirrors is not claimed bit-identical.

OpenSTA is GPLv3; complete original corresponding source plus modifications are included. CUDD/Eigen/Tcl/runtime notices are in licenses and rootfs/usr/share/doc. Nangate license is included for original-library provenance; this tool package does not change or embed the Liberty contents. Preserve notices on redistribution.
