# Structural netlist intake

`intake(config, files, new_work, result, source_root=snapshot_root)` supports flat and hierarchical structural netlists. Source bytes and relative member paths identify the submission. The parser retains escaped identifiers and validates cells, clock connections, and explicit initial state.

For hierarchical designs, the source census uses the native elaborator to resolve array ranges and effective parameters. It checks instance names, cell types, initial values, and the expanded leaf count against the hardware graph. The functional and physical views and the census are hashed in the intake record.

Timing measurement requires valid clock, loop, and coverage checks. Data-enabled latches use the clocks defined by the design.
