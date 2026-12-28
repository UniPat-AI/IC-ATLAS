# Task: I2C master with AXI4-Lite control on sky130hd

## 1. Goal

Implement `i2c_master_axil`, an I2C master controlled through AXI4-Lite. Author
the Verilog RTL and Yosys/OpenROAD flow for a routed sky130hd implementation.
Improve effective payload throughput, die area and benchmark workload energy while preserving
the specified host, queue and serial-bus behavior.

## 2. Inputs and design freedom

Read `/app/spec/interface.md` and `/app/spec/functional.md` for the fixed
interface, parameters, legal behavior and timing. `/app/README.md` covers tools,
PDK data, manuals and workspace rules. No RTL is supplied; choose any internal
implementation permitted by the specs.

Write RTL in `/app/src/`, synthesis in `/app/flow/synth.tcl`, and physical
implementation settings in `/app/flow/flow.tcl`. You may edit
`/app/constraint.sdc` and create your own tests and outputs. The fixed
measurement constraints are in `/etc/ic_atlas/measure.sdc`. Specifications,
PDK/tool assets, measurement constraints and checkpoint machinery are protected.

## 3. Required deliverable

Leave the final routed database at **`/app/out/6_final.odb`**. Rebuild and
self-check it after the last RTL, constraint or flow edit. All derived netlist,
layout and measurement artifacts must describe that same implementation.
The grader derives its evidence from this ODB without repairing it; an earlier
best checkpoint does not replace the final deliverable.

## 4. Acceptance criteria

The final design and admitted checkpoints are checked for:

- Spec-compliant functionality on the derived gate netlist, with the correct
  top module and trusted technology/cells.
- Complete, legal placement and routing; zero hold, slew, capacitance, fanout
  and antenna violations; clean supplied BEOL/off-grid GDS DRC.
- Correct `VDD`/`VSS` pin assignments and both supply grids; actual signal
  and power/ground metal/via connectivity covering required terminals, without
  opens or shorts.
- Device-level GDS/CDL LVS, including top ports and modeled body/well
  connections; successful parasitic extraction and finite, positive scored
  measurements.

Checks use sky130hd TT/25C/1.8V. A failed or incomplete required check fails
acceptance. Setup slack need not be nonnegative: the SDC target is not
achieved post-route performance.
Use the installed simulation and physical tools to self-check, with your own
testbenches under `/app/tb/`; model locations are in `/app/README.md`.
Official tests and verification code remain hidden.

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

    Q = (A_reference / A) * (R / R_reference) * (E_reference / E)

A is `die_area_um2`, the entire routed floorplan die box including whitespace.
The die must contain the entire core, every placement row, and all placed
cells, including fillers. Cell footprints must match the supplied library
and may touch the die boundary but must not overlap one another.
R is `payload_throughput_bytes_per_ns`: four successfully transferred payload
bytes divided by the time from the first START to the final STOP, including
all waits and host activity between those boundaries. Address and ACK bits are
not payload. The fixed workload is a three-byte write followed by a one-byte
read, with the same host sequence and an acknowledging, non-stretching slave.
The achieved post-route effective period is rounded up to the next even number
of picoseconds for this independent gate-level replay. The grader programs
`Prescale = max(1, ceil(20 ns / replay_period))`, preserving the original
synthetic bus ceiling of 12.5 MHz and minimum SCL high/low widths of 40 ns.
This is a synthetic test mode, not a claim of a standard I2C speed grade.
Observed clock and bus timing must satisfy these bounds and the specification.
The mean START-to-STOP duration of the two short transactions is reported as
`short_transaction_latency_ns`; it is not an additional score term.
All original functional and physical checks remain mandatory.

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

Build and test your implementation, run your flow, then register completed
improvements with `ic_atlas_checkpoint --note "completed flow"`.
Use `ic_atlas_checkpoint --status` to inspect usage. Registration is not
verification and returns no official functional, physical or PPA feedback.

Author and run your own synthesis and place-and-route scripts from the first
attempt. Prepackaged ORFS orchestration and AutoTuner are unavailable;
`ic_atlas_checkpoint --bootstrap` is disabled. Use the installed Yosys,
OpenROAD, PDK and general tool documentation. Reference flows and configurations
are private evaluation assets and are not available during solving.

Only the first **50 registered checkpoints** are admitted. Duplicate calls
consume this allowance without extra credit; unregistered experiments do not.
The final deliverable is evaluated separately from checkpoint history.

You have **16 wall-clock hours**. Make full use of the available time to
iteratively explore alternative designs and flow settings, run synthesis and
place-and-route, self-test, and improve PPA. Continue optimizing after obtaining
a working design, and reserve enough time to rebuild, self-check, and deliver
your best design before the deadline.

Progress uses actual
CPU time summed across container processes and cores until termination;
environment setup and hidden verification are excluded. There is no independent
CPU cutoff. Reserve time to rebuild and self-check the final database.

Respect storage limits. Use only the documented writable areas in `/app`;
do not alter protected tools, evaluation inputs, logs or checkpoint records.
The container is offline: no downloads or web search. Model access uses
the trusted host agent and does not enable container networking.

