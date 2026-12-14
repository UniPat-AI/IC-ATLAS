# Hidden Evaluation Assets

The supported launcher exposes this directory as `/tests` only after the
solver has terminated and the submitted artifacts have been sealed.

`measure/reference_tb.v` and `measure/smoke_tb.v` are independent hidden
functional suites. Both execute against the same derived gate netlist;
passing both is required for functional qualification. The fixed registry in
`measure/grading_checks.json` defines the required groups and members.
The supplemental suite contributes `F_private_regression` to final and
checkpoint qualification. Missing, changed, incomplete, or failed evidence
cannot pass that group.

The primary suite provides operation counters. The fixed activity workload
provides the power and useful-work energy measurement window. Supplemental
suite counters do not replace those inputs. Functional simulation is
zero-delay gate-level simulation without SDF.

Checkpoint registration archives and stamps submissions. The
`PENDING_HIDDEN_EVALUATION` status is not a passing test result. Final design
quality and OTQ are reported separately under the root task configuration.
