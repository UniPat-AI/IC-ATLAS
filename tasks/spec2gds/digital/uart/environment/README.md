# Environment

Toolchain and workspace reference for this task. See `instruction.md` for the
task itself.

## Toolchain

- `yosys`, `openroad`, `klayout`, `iverilog`/`vvp` are on `PATH`. (If a bare name
  is not found, source `/OpenROAD-flow-scripts/env.sh`.) There is **no** ORFS
  push-button flow (`make finish`) in this image — you author and run the flow.
- sky130 gate-level simulation models for your own functional sim are at
  `$IC_ATLAS_GLSIM_LIB`.

## Workspace

- `/app/src/*.v` — your RTL (write it from scratch against the spec).
- `/app/spec/` — the frozen interface and functional contract (read-only).

## Read-only PDK scaffold — `/app/pdk/`

- `/app/pdk/setup.tcl` — sources the sky130hd platform: sets `PLATFORM_DIR` and
  every platform tool variable, and provides read helpers `edb_read_lefs` and
  `edb_read_libs`. `source` it at the top of both your synth and flow scripts.
- `/app/pdk/` also holds the platform LEF/LIB/GDS/DRC and the source-able stage
  TCLs (`make_tracks.tcl`, `tapcell.tcl`, `pdn.tcl`, `setRC.tcl`,
  `fastroute.tcl`). The flow stub header lists which to source at which stage.

## Reference manuals — `/app/docs/` (read-only)

- `yosys_reference.txt` / `openroad_reference.txt` — full command references
  generated from the in-image binaries (version-exact). See `PROVENANCE.md`.
- These are syntax/semantics facts only; all tuning judgment is yours.

## Self-tests

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

## Iterating

- Run your own `yosys -c /app/flow/synth.tcl` and `openroad -exit /app/flow/flow.tcl`
  as often as you like while developing — those runs do not consume a checkpoint,
  and there is no CPU compute budget. CPU work does not affect scoring
  eligibility; actual CPU work defines the OTQ trajectory (see
  `ic_atlas_checkpoint --status`).
- `ic_atlas_checkpoint --note "..."` submits the routed database your flow last
  wrote to `/app/out/6_final.odb` for later hidden evaluation and records the submission to
  `/logs/agent/checkpoints.jsonl`. Registered checkpoints form the OTQ history;
  the final delivered database receives a separate design-quality score.

A successful checkpoint registers a database; it does not run official tests
or return a correctness, signoff or PPA verdict. All official checks
are in the grader-only `tests/` package.

## Time and network

Use the 16-hour wall-clock allowance for repeated design improvement,
reserving time to rebuild and check the final design. Actual CPU work is
recorded from agent start to termination for OTQ, with no independent
CPU cutoff. Container tools have no external network access. The
trusted host-side agent provides model access through the shared repository
adapter in `adapters/`. See [launch instructions](../../../../../adapters/README.md).

## Backend flow policy

Author and run your own synthesis and place-and-route scripts from the first
attempt. Prepackaged ORFS orchestration and AutoTuner are unavailable;
`ic_atlas_checkpoint --bootstrap` is disabled. Use the installed Yosys,
OpenROAD, PDK and general tool documentation. Reference flows and configurations
are private evaluation assets and are not available during solving.
