# Oracle for switched-cap-2to1-converter (both variants)

This oracle is derived from the upstream oracle (2026-10-31 oracle optimization): the same architecture and floorplan with resized devices and the connectivity changes listed below. The spec and netlist variants use the same GDS, and the netlist variant's given netlist is the matching edited copy of the upstream netlist.

- GDS SHA-256 `44e16e1bfafd0c92a6203f347ac896d5fa46aecdb8484bada3d3b05d41e0c826`; given netlist SHA-256 `f2ff2da9bd12f522c5eb87de4409ab1ac7c3171c56a80d22f021e8e57d495a88`.
- Source: `_work/oracle_opt/switched-cap-2to1-converter/final/` (report in `REPORT.md` there).
- Self-qualification as the live spec oracle (`runs/r3_G4c_selfcheck`): reward 1.0. Netlist-variant self-check with this netlist (`runs/r3_G4c_netlist`): reward 1.0 (strict LVS and exact inventory pass).
- Connectivity vs the upstream oracle: Round 3 (G4c): same 2:1 series-parallel topology, cross-coupled NAND non-overlap clock and MIM2 stack as F5. The seven varactors join the flying capacitor (mimtop1-mimbot1) instead of loading the output, the transmission gates become single devices driven directly by the clock inverters (buffers removed), the rail-side switches are strengthened and the middle switches trimmed so the plates never leave the rails at start-up, and the routing channel shrinks from 16 to 5 tracks.
- Every functional gate passes in the final spec verifier.

Final spec verifier, this oracle vs the upstream oracle (`runs/r3_G4c_vs_cur`; ratio > 1 means better):

| Axis | Key | Upstream oracle | This oracle | Ratio |
| --- | --- | --- | --- | --- |
| area | bbox µm² | 4,099.1 | 3,214.4 | 1.275× |
| power | `converter_measurements.dut_total_input_power_nw` | 30.908262927072492 | 35.25402417581987 | 0.8767× |
| efficiency | `converter_measurements.load_efficiency_worst` | 0.7392950587063762 | 0.8640017235601759 | 1.169× |
| output_impedance | `converter_measurements.output_impedance_ohm` | 785020.3290359041 | 92529.34571619255 | 8.404× |
