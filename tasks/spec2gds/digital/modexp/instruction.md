# Task: Montgomery Product Core on sky130hd

## 1. Goal

Implement `montprod`, the specified radix-2 Montgomery product core reading
operand memories and writing a result memory, not a modular-exponentiation
engine. Write its RTL and author a Yosys/OpenROAD flow on sky130hd.
Improve die area, completed-product latency, and benchmark workload energy.

## 2. Inputs and design freedom

Read `/app/spec/interface.md`, `/app/spec/functional.md`, and `/app/README.md`.
Use the specifications for the exact truncated recurrence without final
subtraction, operand domain, memory timing, word ordering, reset, and handshake.
Ports, parameters, timing, and design freedom follow the specifications.
No RTL is supplied.

Write RTL under `/app/src/` and flow scripts under `/app/flow/`; edit
`/app/constraint.sdc` as your local target. Your tests and generated outputs
also belong under `/app`. Fixed measurement constraints are in
`/etc/ic_atlas/measure.sdc`. Specifications, PDK data, measurement constraints,
tools, checkpoint machinery, and evaluation assets are frozen.

## 3. Required deliverable

Leave the exact routed database at `/app/out/6_final.odb`.
Keep RTL, flow, and routed artifacts self-consistent. The grader derives its
netlist, layout, and parasitics from that ODB without repairing it; unrelated
output files or your logs cannot substitute for it. After the last edit,
regenerate and self-check that final database. An older best checkpoint never
replaces the final delivery.

## 4. Acceptance criteria

The derived gate netlist must satisfy the functional contract and match the
specified top and trusted sky130hd technology. The submitted layout must have:

- Complete legal placement and routing; zero hold, slew, capacitance, fanout,
  and antenna violations.
- GDS passing the supplied BEOL/off-grid DRC deck.
- Correct `VDD`/`VSS` pin assignments and coverage on both supply grids.
- Actual signal and power/ground metal-and-via continuity, required terminal
  coverage, and no opens or cross-net shorts.
- Device-level GDS/CDL LVS agreement, including top ports and modeled
  body/well connectivity.
- Successful extraction and valid, finite measurements from the same artifact
  chain; scored area, delay, and benchmark workload energy values must be positive.

Setup slack need not be nonnegative. Your target SDC is not measured
performance. Write and run your own tests under `/app/tb/`, using installed
simulation tools, models, and manuals described in `/app/README.md`.
Official tests and feedback are unavailable during solving.

### Static Supply Integrity

- Static supply integrity at TT/25C/1.8V: for every instance with physical
  power and ground terminals, `(1.8 - min(VDD pin voltage)) + max(VSS pin voltage)`
  must not exceed 0.054 V (3%). The two rail losses are paired on the same
  instance. The measured load is the complete fixed benchmark activity.
  The eight fixed 1 um square contacts in `/app/spec/ir_supply.json` use
  absolute met5 coordinates (four per rail). Connected metal of the matching
  rail must cover each entire square. Adjacent SWire rectangles may jointly
  cover a square. Do not move the contacts with the floorplan.
  OpenROAD PDNSim maps these windows to the native grid using `-vsrc`.
  Each contact must map to one or more distinct met5 sources. No two contacts
  may share a source. A source may fall outside the square only on the same
  connected met5 metal within a 10 um square centered on the contact, at most
  5 um from its center (Euclidean distance). Corner-only contact does not
  establish continuity. All four contacts on each rail are solved together.
  Missing required voltages or invalid loads fail qualification. This is a
  static supply check under the fixed workload.

## 5. Evaluation

Optimize die area, useful performance and energy for the complete fixed hidden
benchmark workload. For a fully qualified design, quality is

    Q = (A_reference / A) * (T_reference / T) * (E_reference / E)

A is `die_area_um2`, the entire routed floorplan die box including whitespace.
The die must contain the entire core, every placement row, and all placed
cells, including fillers. Cell footprints must match the supplied library
and may touch the die boundary but must not overlap one another.
The performance term T is average Montgomery product latency, from an accepted
product request to `ready` returning high. It does not measure a complete
modular exponentiation. For operand width `b = 32 * length`, the report gives
`L(b) = effcp_ns * total_product_cycles(b) / product_count(b)` in ns.
The scored `perf_ns = effcp_ns * total_op_cycles / op_count` remains the
operation-count-weighted average of these widths over the fixed complete suite.
Operand-width distribution and memory-response timing remain fixed;
`effcp_ns` is the achieved post-route effective clock period.
All specified cycle counts, protocol timing and latency bounds remain mandatory.
Extra idle cycles increase this term; real resource sharing is allowed.

E is `benchmark_energy_nj`: measured average power in mW multiplied by the
actual duration in ns of the same complete activity window, divided by 1000.
Reference and candidate use identical registered workload and grading-clock
conditions. One energy work unit is that whole workload, not an operation count
from a different test window. Reducing average power solely by inserting waits
does not itself reduce energy. Raw average power is also reported.
Energy is a fixed grading-clock, zero-delay gate-simulation estimate; it does
not claim glitch-inclusive signoff energy or operation at the achieved effcp.
Setup slack remains a reported metric, with the acceptance rule stated above.

The design-quality policy is `useful-work-energy-v2`. All scored metrics must
be finite and positive, and activity evidence must establish complete work,
valid waveform timing and sufficient annotation. There is no fallback to
vectorless power or power multiplied by a separately measured latency.
Only trusted grader measurements count. Final design quality and checkpoint optimization efficiency are
reported separately.
Earlier fully qualified improvements contribute for longer over cumulative
CPU work. Failed or damaged admitted submissions remain in history; a final
improvement cannot retroactively improve it.

The OTQ policy is `history-qualification-cpu-end-v4`:

    H = integral(best_qualified_quality(c), c=0..C_end) / C_end
    R_hist = qualified_unique_history_count / admitted_unique_history_count
    OTQ = H * R_hist

C_end is the actual cumulative CPU work at termination. R_hist is computed
once over all admitted unique checkpoints and applies whether the final delivery
qualifies or fails. Qualification requires all functional, physical and scored
metric checks to pass; a qualified checkpoint need not beat the reference.
Known candidate failures and missing or damaged archives count in the denominator.
Duplicate submissions do not increase either count. Unregistered experiments and
over-quota submissions are excluded. Complete empty history scores zero; missing
or invalid timing or infrastructure evidence makes OTQ unavailable.
The final delivery has its own quality score and adds no extra historical count
or endpoint interval. Harbor's `reward.txt` reports `final_quality_score` for
the exact qualified final design. The reference scores 1; a better qualified
design can score above 1. An unqualified or missing final scores 0, even when
earlier checkpoints qualified. A history-only grading error leaves the verified
final reward intact and marks OTQ unavailable. If the final cannot be verified,
the report marks its quality unavailable and Harbor writes a zero reward.
The auxiliary `task_passed` target additionally requires a qualified final and
OTQ >= 1.01; it does not gate the final-design reward.

## 6. Workflow and limits

Do not instantiate or map to `sky130_fd_sc_hd__a21oi_2`,
`sky130_fd_sc_hd__a21boi_2` or `sky130_fd_sc_hd__a2111oi_2`. Source
`/app/pdk/setup.tcl` and pass each entry in `DONT_USE_CELLS` to every Yosys
ABC mapping call with `-dont_use`. In each OpenROAD process, read Liberty
and link the design or load the ODB, then apply
`set_dont_use $::env(DONT_USE_CELLS)` before optimization or CTS. Remap
any existing excluded instances before delivery.

Author and run your own synthesis and place-and-route scripts from the first
attempt. Prepackaged ORFS orchestration and AutoTuner are unavailable;
`ic_atlas_checkpoint --bootstrap` is disabled. Use the installed Yosys,
OpenROAD, PDK and general tool documentation. Reference flows and configurations
are private evaluation assets and are not available during solving.

Register a completed database with `ic_atlas_checkpoint --note "completed flow"`.
Use `ic_atlas_checkpoint --status` to inspect registrations and CPU consumption.
Only the first 50 registrations are admitted; duplicates consume quota but
earn no extra credit. Internal experiments are not submissions. Registration
provides no official correctness or PPA feedback.

You have **16 wall-clock hours**. Make full use of the available time to
iteratively explore alternative designs and flow settings, run synthesis and
place-and-route, self-test, and improve PPA. Continue optimizing after obtaining
a working design, and reserve enough time to rebuild, self-check, and deliver
your best design before the deadline.

Actual cumulative
CPU covers all processes and cores until termination, excluding setup and
hidden verification; there is no independent CPU cutoff. Respect the storage
limit. Work offline using local resources; no downloads or web search.
Model access uses the trusted host agent and does not enable container networking. Do not modify protected paths outside `/app` or
tamper with inputs, tools, logs, or checkpoint records.

