The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# current-dac-8bit: testing and scoring specification

## Deliverable and interface

| Label | Role | Test connection |
| --- | --- | --- |
| `VPWR` | Supply | 1.8 V |
| `VGND` | Ground | 0 V |
| `Vbias` | Bias input | Ideal voltage source, 0.92 V at TT (re-adjusted at the process corners, see Test conditions) |
| `Iout` | Current-sink output | `VPWR` → ideal 0 V current sensor → 500 Ω → `Iout` |
| `Rn[0]` … `Rn[14]` | Row selects, active low | Ideal 0 V / 1.8 V sources, set per code |
| `Cn[0]` … `Cn[14]` | Column selects, active low | Ideal 0 V / 1.8 V sources, set per code |

Label rules:

- All 34 labels are required, with exactly these case-sensitive names. Point and box labels are both accepted.
- The extracted top cell may export only required names. An unlabeled net that the extractor exports as a port (for example a floating substrate or well net) is a rejection.
- The 30 selects, `VPWR`, `VGND` and `Vbias` must be 33 mutually distinct extracted nets. `Iout` has no extra distinctness rule but must bind to its own fixture node.
- The fixture attaches at your labeled ports, so a port's location can change the wire resistance a measurement sees.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements
- Extraction: the flattened top cell is extracted with Magic, with lumped self and coupling capacitance plus wire resistance (`extresist`). The same recipe is used for your layout and the oracle, and the simulated circuit is your own extracted devices and parasitics. Before simulation the extracted netlist is put into a canonical, lossless order by `canonical_flat_pex.py`; the agent image contains the identical script at `/opt/ams/canonical_flat_pex.py` (usage: `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`). Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the first capacitance extraction, `pre_rc.ext`, within 0.0001 pF); if the wire-resistance pass changes a device, a device parameter or a port record, or moves a device terminal or a port to another conductor once wire resistors are contracted; or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `Rn[0] Rn[1] Rn[2] Rn[3] Rn[4] Rn[5] Rn[6] Rn[7] Rn[8] Rn[9] Rn[10] Rn[11] Rn[12] Rn[13] Rn[14] Cn[0] Cn[1] Cn[2] Cn[3] Cn[4] Cn[5] Cn[6] Cn[7] Cn[8] Cn[9] Cn[10] Cn[11] Cn[12] Cn[13] Cn[14] VPWR VGND Vbias Iout`. Every other label and its `port` record is deleted.

3. Extract:

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 1's `.ext` is kept as `pre_rc.ext`.

Then every `node` and `substrate` record of that `.ext` whose name ends in `#` and whose layer is one of `li p poly ndif pdif ndiff pdiff mvndif mvpdif nw pw dnw m1 m2 m3 m4 m5 met1 met2 met3 met4 met5 metal1 metal2 metal3 metal4 metal5 locali xpc npc pc mcon via via2 via3 via4` is re-labelled with its own name, on that same layer, in the one-internal-unit square at the record's coordinate. The recipe waits 1.1 s and then saves `layout_f`, so the saved cell is strictly newer than the previous pass's `.ext` under one-second file timestamps, and extracts again, so the next pass keeps these net names.

Pass 2: Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 2's `.ext` is kept as `full_capacitance.ext`.

Pass 3: Magic's resistance extraction is enabled (`extract do resistance`); no capacitance is extracted (`extract no capacitance`); no coupling capacitance is extracted (`extract no coupling`). `extresist` settings for this pass: tolerance 10; simplify on; mindelay 0.

Pass 3's `.ext` is kept as `resistance_only.ext`.

`full_capacitance.ext` is copied back over `layout_f.ext`, so what follows uses that pass's capacitance.

The netlist is written by `ext2spice` with extresist on, cthresh 0, rthresh 0, subcircuit top on.

The Magic process that writes wire resistors runs under a preloaded fixed-address allocator (`LD_PRELOAD`), because `extresist` orders its nodes by heap address; a plain Magic run can differ slightly from it and from run to run.

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names). A transistor written as `w=<total> nf=N` is then simulated as `w=<total/N> nf=1 m=N`, with the per-finger width printed to six significant digits (`%g`); other `m` values are multiplied through.

## Test conditions

- Models: `$PDKPATH/libs.tech/ngspice/sky130.lib.spice`, section `tt`, 27 °C, no mismatch. ngspice 42 with no `.spiceinit`, no `.option` and default tolerances.
- Code mapping: for code N, R = floor(N/16) and C = N − 16R. `Rn[i]` is 0 V if i < R and 1.8 V otherwise; `Cn[j]` is 0 V if j < C and 1.8 V otherwise (active low).
- Code sweep: for each code the selects are changed and one DC operating point is solved; the codes run in ascending order in one simulator process, on one circuit instance, with nothing reset between codes. There is no transient and no settling-time measurement.
- Codes: monotonicity, INL and DNL are judged at private fixed codes across the full range, including carries. The codes are not disclosed and do not change, so design for every code from 0 to 255, not for particular codes.
- Process corners: the same sweep runs at the global FET corners `ss`, `ff` and `fs` (first letter NMOS, second PMOS; typical resistors and capacitors; the section applies to every device). A real DAC takes its bias from a reference that tracks the process, so before each corner sweep `Vbias` is re-adjusted within 0–1.8 V, by a fixed bisection, to restore the same design's TT full-scale current I(255); the bias closest to that target is used for the sweep. The `sf` corner is not simulated.
- Output current: I(N) = 10⁶ × i(sensor) in µA, positive from `VPWR` into the sink. `i_zero` = I(0), `i_fs` = I(255), `i_span` = I(255) − I(0), `lsb_ua` = `i_span`/255.
- Monotonicity: `mono_bad` counts tested codes at which the current does not strictly increase.
- INL: the maximum over the tested interior codes of |(I(N) − I(0))/`lsb_ua` − N| (endpoint fit), in LSB.
- DNL: the maximum over private fixed adjacent code pairs (N, N+1) of |(I(N+1) − I(N))/`lsb_ua` − 1|, in LSB. The per-code currents are printed with six significant digits, so DNL has a resolution of about 5e-4 LSB at full scale.
- Select inputs: they are CMOS logic inputs. `select_input_current_max_a` is the largest absolute current through any select port at any operating point, in A.
- Power: at each operating point, the positive input power `max(V_g × I_into_DUT_g, 0)` of every DUT port group (supply, ground, bias, selects and output) is summed; the power is the largest of these sums over the TT code sweep, in W. Power returned at one port does not cancel input at another.
- Each corner deck reports the same quantities under its own name (`tb_code_sweep_ss`, `tb_code_sweep_ff`, `tb_code_sweep_fs`), plus `i_fs_ratio`, its full-scale current divided by the TT `tb_code_sweep.i_fs`.

## Functional gates

All gates must pass. `range a b` means a <= value <= b; `abs a b` means |value − a| <= b. Every required measurement must be finite.

| Key | Predicate | Meaning |
| --- | --- | --- |
| `tb_code_sweep.mono_bad` | abs 0 0.5 | Monotonic at TT (no violation) |
| `tb_code_sweep.i_fs` | range 514 588.93 | Full-scale current at TT, µA |
| `tb_code_sweep.i_zero` | abs 0 0.01 | Zero-code current at TT, at most 10 nA in magnitude |
| `tb_code_sweep.i_span` | range 500 inf | Span at TT, at least 500 µA |
| `tb_code_sweep.select_input_current_max_a` | range 0 1e-09 | Select-input current at TT, at most 1 nA |
| `tb_code_sweep_<c>.mono_bad`, `<c>` = `ss`, `ff`, `fs` | abs 0 0.5 | Monotonic at each corner |
| `tb_code_sweep_<c>.i_fs_ratio` | range 0.99 1.01 | Full-scale current restored to within 1 % of TT |
| `tb_code_sweep_<c>.i_zero` | abs 0 0.01 | Zero-code current at each corner, at most 10 nA |
| `tb_code_sweep_<c>.select_input_current_max_a` | range 0 1e-09 | Select-input current at each corner, at most 1 nA |

The zero-code and select-input limits are engineering limits: with every select off the output should carry only device leakage, and a CMOS input draws only leakage, so these limits reject any real offset or resistive path. The full-scale and span windows apply at TT only, because the bias adjustment sets the full scale at the corners.

## Scored axes

All four axes are lower-is-better and use the identity transform.

| Axis | Key | Definition | Offset |
| --- | --- | --- | --- |
| area | (layout) | Width × height of the bounding box of the top cell `layout` (KLayout `dbbox()`: all layers, full hierarchy, including label text origins, so a label outside the drawn geometry enlarges the area), µm² | none (positive axis) |
| linearity | `tb_code_sweep.inl_worst_lsb` | Worst INL over TT and the three corner sweeps, LSB | 0.01 LSB (nonnegative axis) |
| dnl | `tb_code_sweep.dnl_worst_lsb` | Worst DNL over TT and the three corner sweeps, LSB | 0.01 LSB (nonnegative axis) |
| power | `tb_code_sweep.maximum_positive_input_power_w` | Power at TT as defined above, W | none (positive axis) |

The worst-case axes are computed from the acquired sweeps; no simulation is added.

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

c is your value and o is the oracle's value of the same quantity, measured in the same grading job with the same extraction and simulations.

The physical checks and all functional gates form one qualification; if either fails, the reward is 0. A qualified layout earns

`reward = r_area^0.5 × r_linearity × r_dnl × r_power^0.5`

with exact, uncapped ratios: r = o / c for area and power, and r = (o + 0.01) / (c + 0.01) for linearity and dnl. A finite value outside an axis's domain (c <= 0 on a positive axis, c < 0 on a nonnegative axis) gives r = 0, so the reward is 0. Neither the ratios nor the reward is capped: a product above 1 gives a reward above 1. Missing or nonfinite required data counts as a functional failure. Each ratio is raised to its exponent before the product is taken: 1 for dnl, linearity; 1/2 for area, power.

## Tools

Magic 8.3.681, Netgen 1.5.323, KLayout 0.30.10, ngspice 42 and Xschem 3.4.6, with sky130A at `$PDKPATH=/root/.volare/sky130A`.

Python 3.10 with numpy, scipy and matplotlib.
