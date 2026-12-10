# Circuit reconstruction tasks

Each of the two settings contains 18 Harbor tasks. Matching codes denote the same circuit. The anonymous setting gives the external interface and operating rules. The other setting also describes the circuit function and port roles. Both settings put submission requirements, scoring, PPA constraints and time limits in `instruction.md`. The second setting adds one purpose sentence there and describes the ports in `environment/public/OBSERVE.md`. The probe protocol, memory contracts and scoring rules are shared.

Use Harbor on a provisioned Linux Docker host. Supply one task directory per run. Harbor gives the agent the instructions and the client image. Keep the complete task tree, solution and operator assets away from the agent. The reference service shares a probe socket. The separate verifier receives the submitted files and reports the reward and numeric diagnostics.

Internal names in the solution are replaced consistently within each scope. Cell types, connections, hierarchy and the public interface remain visible to whoever can read the solution. A distinctive circuit can still be recognized. Anyone with Docker administration rights can inspect private runtime data.

The runtime lock records one content digest per private volume. The installer verifies file contents, names, permissions, ownership and symbolic links without publishing a file listing.

The images use the local registry at 127.0.0.1 on port 5000. The operator installs the images and read-only volumes once. The original task tree is not needed. The installation guide and encrypted runtime are supplied separately.

Example on a provisioned host

```sh
harbor trials start -p anonymous-v2/t001 -a nop --trial-name check-empty
harbor trials start -p anonymous-v2/t001 -a oracle --trial-name check-solution
```

The grader retains the original tests, masking, cycle weighting, wire load and hold checks. Internal identifier changes can slightly affect measured power. Where a metric changed, the independent package uses the measurement of its own solution as the reference for every submission. See validation.json in the distribution kit for affected task codes. Detailed internal traces stay in the trusted grading process. The final numeric report is in `verifier/wlm-stage.json`. Treat host trial logs and any failed or interrupted run directories as private.

The supplied notices cover the relevant contributions. Renaming the files does not change their licenses.
