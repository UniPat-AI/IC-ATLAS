This is the single opamp simulation implementation for both task families and
the fixed-netlist public self-check. It returns a full measurement superset;
normalization, reward aggregation and fixed-netlist LVS stay outside this
directory. `measurement.run` owns single-input acquisition;
`measurement.measure_pair` owns candidate/live-oracle scheduling and returns
`vals, bvals, log, blog, identity`. It receives explicit input paths from the
grader, and the public helper contains no private oracle or oracle lookup.

Run `bash run_perf.sh --pex /absolute/layout.gds` for GDS or
`bash run_perf.sh --netlist /absolute/given_netlist.spice` for the public source.
A positional `.spice` path remains compatible with the old source self-check.
Both use the exact same fixtures, solver setup, wrapper, analysis completion,
functional contract and warm OP power measurement. Only the representation
adapter differs: GDS requires native extraction; source hierarchy is expanded
positionally before the common DUT preparation.

Strict identity ignores only GDS creation/modification timestamp payloads.
After one complete live-oracle measurement passes the common function and full
metric-domain checks, identical inputs may share that observation within the
same call. Other inputs are measured separately through the same code, as two
concurrent independent invocations (a candidate error takes precedence). No
measurements are cached across calls. Both score adapters re-export the same
`InvalidPEXError` and `InvalidPerfError` classes from `measurement`.

`simulation_contract.json` describes the conditions and metric meanings;
`analysis_contract.json` binds exact native analyses;
`functional_contract.json` is the shared gate source. `functional_contract.py`
exports gate rows for both score adapters and records the same verdict in the
retained audit. A complete functional rejection remains a circuit outcome.
Its required measurement set is validated for presence and finiteness by both
the public runner before publication and the common acquisition before scoring.
Candidate and oracle must provide that complete set, including power. Missing/nonfinite required data is an error;
finite data outside functional bounds remains a circuit failure. Conditional
diagnostics are separately declared and do not replace mandatory data.

The sibling `physical_checks` package is required, with the same bytes in all
materialized destinations.
The spec agent receives only testing documentation. The netlist public helper
contains this tree and the required physical support, but no oracle or scores.

This canonical tree is staging. Native acceptance belongs to a frozen
materialized revision and its exact build/runtime/evidence chain.
