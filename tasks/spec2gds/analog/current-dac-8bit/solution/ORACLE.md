# Oracle for current-dac-8bit (both variants)

This oracle is derived from the upstream oracle (2026-10-31 oracle optimization): the same architecture and floorplan with resized devices and the connectivity changes listed below. The spec and netlist variants use the same GDS, and the netlist variant's given netlist is the matching edited copy of the upstream netlist.

- GDS SHA-256 `5d225a7bf17572f415fd459a8878ba46913f0715255d21d2061ed76e2786c5a6`; given netlist SHA-256 `bf5a910f6c199b413da583431ba3f5f4f086e6c122a0c96e093fb89c9a46bc96`.
- Source: `_work/oracle_opt/current-dac-8bit/final/` (report in `REPORT.md` there).
- Self-qualification as the live spec oracle (`runs/r3m_selfcheck`): reward 1.0. Netlist-variant self-check with this netlist (`runs/r3m_netlist`): reward 1.0 (strict LVS and exact inventory pass).
- Connectivity vs the upstream oracle: Round 3 (r3m): same 16x18 unit array, per-unit decoder, single Vbias (0.92 V at TT), dummy column and 34 pins as C2. The current branch is rebuilt in thin oxide: the source X6 becomes two series long-channel nfet_01v8 (0.42/1.665 + 0.42/0.65, new internal node) for higher output impedance, and the switch/cascode X1 becomes nfet_01v8_lvt 0.42/0.6; dummy current sources now take Vbias instead of floating; VGND vias multiplied and the Iout bus widened. Axis comparison against C2 is computed from the two selfchecks (the live vs run timed out on C2's own ss sweep under host load).
- Every functional gate passes in the final spec verifier.

Final spec verifier, this oracle vs the upstream oracle (`runs/r3m_selfcheck`; ratio > 1 means better):

| Axis | Key | Upstream oracle | This oracle | Ratio |
| --- | --- | --- | --- | --- |
| area | bbox µm² | 3,259.4 | 3,259.4 | 1× |
| linearity | `tb_code_sweep.inl_worst_lsb` | 0.006958231 | 0.006958231 | 1× |
| dnl | `tb_code_sweep.dnl_worst_lsb` | 0.0006160185302609422 | 0.0006160185302609422 | 1× |
| power | `tb_code_sweep.maximum_positive_input_power_w` | 0.0008042487684807834 | 0.0008042487684807834 | 1× |

## Axes against the previous oracle C2

| Axis | Key | C2 | r3m | Ratio |
|---|---|---|---|---|
| area | bbox µm² | 3,178.1 | 3,259.4 | 0.975× |
| linearity | `tb_code_sweep.inl_worst_lsb` (offset 0.01) | 0.09664 (ff) | 0.006958 (ff) | 6.29× |
| dnl | `tb_code_sweep.dnl_worst_lsb` (offset 0.01) | 0.001892 (ff) | 0.000616 (ss) | 1.12× |
| power | `tb_code_sweep.maximum_positive_input_power_w` | 807.53 µW | 804.25 µW | 1.004× |

Spec reward of r3m with C2 as the live oracle, computed from the two selfchecks (`r3m_selfcheck`, `_work/corner_cdac/selfcheck_c2`): 0.5 + 0.5 × 6.896 = 3.948.
