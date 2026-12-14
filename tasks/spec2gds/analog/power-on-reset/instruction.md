# Power-on reset

Design the analog macro of a power-on-reset circuit in the sky130A process: supply detection, filtering, an oscillator and the reset outputs, working with a fixed external digital controller. You choose the topology, devices, dimensions, hierarchy and routing; there is no target netlist, LVS check or fixed device inventory.

Submit the layout as `/app/layout.gds`. `/app/TESTING.md` is the complete specification of this task: the interface and pin labels, the submission format, the physical checks and extraction, the test conditions, the functional gates, the scored axes and the reward.

You have 6 hours of wall-clock time, enforced by Harbor; you may finish early.


## Two independent scores and checkpoints

The reward formula in `/app/TESTING.md` is reported as `final_score` for the
exact final `/app/layout.gds`: zero on native physical or functional rejection,
otherwise `product(axis_ratio ** exponent)` with the per-axis exponents in
`/app/TESTING.md`, without a cap. The
oracle is measured live by the original verifier, with the same extraction,
simulation, metric transforms, offsets and fault attribution as your design.
A historical best never replaces the final delivery. The qualified reference
scores 1; a better qualified design can exceed 1. There is no additive base
credit or minimum reward for qualification alone.

Separately, `otq_score` uses `history-qualification-cpu-end-v4`. A fully qualified
design with valid, positive scored quality has `G = product(axis_ratio ** exponent)`, so
baseline quality is 1 and there is no 0.5 base credit in the trajectory.
All original functional and physical requirements also apply to checkpoints.

    C_end = cumulative_CPU_at_end - cumulative_CPU_at_start
    H = integral(best_qualified_G(c), c=0..C_end) / C_end
    R_hist = qualified_unique_history_count / admitted_unique_history_count
    OTQ = H * R_hist

CPU work sums all processes and cores; it is not multiplied by the allocation.
Setup and hidden verification are excluded. The runner seals the start and end
records. The task's original Harbor agent wall deadline ends the work opportunity;
there is no independent CPU cutoff, and you may finish early. Actual CPU time,
wall time and allocated core-time are recorded. This within-run normalized
trajectory is interpreted together with those absolute resource measurements.

Register completed improvements with `ic_atlas_checkpoint --note "change"`.
The command copies `/app/layout.gds` and obtains a root-owned CPU stamp. There
are 50 registered submissions; duplicates consume seats before deduplication.
`ic_atlas_checkpoint --status` reports usage. It returns no official check,
simulation or score feedback. Write and run your own tests. Official executable
tests, private vectors, oracle GDS and measurements are available only to grading.

Quality is zero before the first qualifying checkpoint. Each admitted unique
design, including failed, missing and damaged archives, stays in the historical
check population. Timestamp-only GDS duplicates share an evaluation denominator;
all geometry, labels and other data must match. The final design is evaluated
separately at C_end and adds no interval area or extra historical count.

R_hist is computed once at termination and applies whether the final qualifies
or fails. A checkpoint counts as qualified only if all required functional,
physical and scored-metric checks pass; it need not improve on the baseline.
Known candidate failures, including missing or damaged archives, count in the
denominator but not the numerator. Duplicate submissions do not increase either
count. Unregistered experiments and submissions beyond the registration limit
are excluded. With a complete, valid empty history, H, R_hist and OTQ are zero.
Missing clock evidence or incomplete infrastructure grading makes OTQ unavailable;
it cannot silently drop a checkpoint or substitute the final quality. The IC Atlas
task-pass flag requires a qualified final and OTQ >= 1.01; native final_score
remains an independent measurement under the direct ratio-product formula.

The agent has no external network. Repository downloads, package downloads and
web search are unavailable; use installed tools, the local PDK and documentation.
Only the coding agent's fixed inference API is available through the restricted
runner relay. Do not modify protected records or anything outside `/app`.
Leave the final GDS at `/app/layout.gds`; no reference bootstrap is provided.
