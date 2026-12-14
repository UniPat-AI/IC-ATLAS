The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# sar-adc-12bit: testing and scoring specification

The design is a code-driven charge-DAC/comparator macro of a 12-bit SAR ADC. The fixture supplies the code, reset, hold and enable signals, the supplies and the references; it supplies no internal DAC, comparator or conversion controller. The conversion reference is `adc_vrefH`/`adc_vrefL`; the code, reset, hold and enable levels are logic levels of the external controller's digital domain. The tests below exercise forced codes; they do not establish autonomous conversion, full-code linearity, ENOB or SINAD.

## Deliverable and interface

| Label | Test connection |
| --- | --- |
| `adc_dac_val[0]` … `adc_dac_val[11]` | Twelve separate ideal bit drivers switching between 0 V and the digital-domain level VD; bit 0 is least significant |
| `adc_ena` | VD (same source as `vccd`) |
| `adc_reset` | Reset waveform (timing table below) |
| `adc_hold` | Hold waveform (timing table below) |
| `adc_comp_out` | Comparator output, voltage probe only, no explicit load |
| `adc_vrefL` | 0 V (same source as `vssa`) |
| `adc_vrefH` | 3.3 V (same source as `vdda`) |
| `adc_trim` | 0 V (same source as `vssa`) |
| `adc_vCM` | 1.65 V |
| `adc_in` | The input level of the case, DC |
| `vccd` | VD: 1.8 V; 1.62 V or 1.98 V in the digital-supply corner cases |
| `vdda` | 3.3 V |
| `vssa`, `vssd` | 0 V |

Every fixture driver is an ideal voltage source to simulator node 0 with no series resistance; the fixture has no other element (no resistor, capacitor, current source, load or digital model). The compatible same-net groups are (`vdda`, `adc_vrefH`), (`vccd`, `adc_ena`) and (`vssa`, `vssd`, `adc_vrefL`, `adc_trim`); ports of one group may be separate nets, each then driven by the same source through its own meter.

Label rules:

- All 25 labels are required, with exactly these case-sensitive names. Point and box labels are both accepted.
- The extracted top cell may export only required names. An unlabeled net that the extractor exports as a port (for example a floating substrate or well net) is a rejection.
- No two of the 24 ports other than `adc_comp_out` may share an extracted net unless both are in one compatible group; the twelve bit inputs are always separate nets. An aliased `adc_comp_out` is simply observed as the shared net.
- The fixture attaches at your labeled ports, so a port's location can change the parasitics a measurement sees.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements
- Extraction: the flattened top cell is extracted with Magic, with lumped self and coupling capacitance and no wire resistance. The same recipe is used for your layout and the oracle, and the simulated circuit is your own extracted devices and parasitics. Before simulation the extracted netlist is put into a canonical, lossless order by `canonical_flat_pex.py`; the agent image contains the identical script at `/opt/ams/canonical_flat_pex.py` (usage: `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`). Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike. Only device instances (`X`) and R/C elements are supported in the extracted netlist.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the first capacitance extraction, `pre_rc.ext`, within 0.0001 pF); or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `adc_dac_val[0] adc_dac_val[1] adc_dac_val[2] adc_dac_val[3] adc_dac_val[4] adc_dac_val[5] adc_dac_val[6] adc_dac_val[7] adc_dac_val[8] adc_dac_val[9] adc_dac_val[10] adc_dac_val[11] adc_ena adc_reset adc_comp_out adc_hold adc_vrefL adc_vrefH adc_trim adc_vCM adc_in vccd vdda vssa vssd`. Every other label and its `port` record is deleted.

3. Extract:

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 1's `.ext` is kept as `pre_rc.ext`.

Pass 1's `.ext` is kept as `full_capacitance.ext`.

The netlist is written by `ext2spice` with extresist off, cthresh 0, rthresh 0, subcircuit top on.

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names). A transistor written as `w=<total> nf=N` is then simulated as `w=<total/N> nf=1 m=N`, with the per-finger width printed to six significant digits (`%g`); other `m` values are multiplied through.

## Test conditions

- Simulator and models: ngspice 42 with `${PDKPATH}/libs.tech/combined/sky130.lib.spice` section `tt`, plus the `sky130_fd_sc_hvl` and `sky130_fd_sc_hd` standard-cell SPICE libraries; 27 °C, no mismatch, no `.spiceinit`. The only option is `.option method=gear maxord=2`; otherwise ngspice defaults apply. Each stage is a fresh `ngspice -b` process with no initial conditions carried over.
- Inputs. Boundaries are judged at private fixed inputs across the full scale, in both code directions. The inputs are not disclosed and are the same in every grading run, so design for the whole `adc_in` range from 0 V to 3.3 V, not for particular inputs. The ideal boundary code of an input is 4096 × `adc_in`/3.3 V.
- Code search: each case runs a coarse stage on the coarse 256 LSB grid 0, 256, 512, …, 3840, 4095 (17 codes), then a 16-LSB and a 1-LSB refinement around the bracket found, each padded by one grid step on both sides and clipped to [0, 4095]. The decreasing direction runs the same codes in reverse order. A completed functional failure stops the refinement of that case.
- Per-code cycle: every tested code gets its own 500 ns reset/sample/hold cycle. Transient with a 1 ns output step and maximum step, from 0 to 500 ns × (number of codes), no UIC. All edges take 5 ns; high levels equal VD. Times are offsets within the cycle:

| Signal | Waveform within each 500 ns cycle |
| --- | --- |
| `adc_reset` | 0 V to 50 ns; high from 55 ns to 200 ns; low from 205 ns |
| `adc_hold` | 0 V to 150 ns; high from 155 ns to 450 ns; low from 455 ns |
| `adc_dac_val[11]` | 0 V to 100 ns; high from 105 ns (preload code 2048) to 305 ns; the tested code's MSB from 310 ns to 450 ns; 0 V from 455 ns |
| `adc_dac_val[10:0]` | 0 V to 305 ns; the tested code's bits from 310 ns to 450 ns; 0 V from 455 ns |
| Comparator sample | `adc_comp_out` at 400 ns, linearly interpolated between the two adjacent saved time points |

- Classification: a sample is high when it is > 0.9 V (equality is low). Every sample must lie in [−0.5, 2.5] V. In the coarse stage code 0 must read in [1.26, 2.5] V and code 4095 in [−0.5, 0.54] V. In ascending code order a stage must begin high, end low and have no low-to-high inversion; the last high and first low codes form its bracket, and the final bracket must be exactly 1 LSB wide.
- Boundary: B(i, d) is the final bracket midpoint for input i and direction d. The boundaries of adjacent inputs must not overlap: max(B(i, up), B(i, down)) < min(B(i+1, up), B(i+1, down)), strictly, so an input-independent boundary fails.
- Digital-supply corner cases: the controller's digital domain has a ±10 % tolerance. Selected cases repeat the complete acquisition. Only the digital-domain level VD changes, to 1.62 V or 1.98 V: `vccd`, `adc_ena` and every logic high; the references, `adc_vCM` and `adc_in` are unchanged. Each must pass every stage predicate and its boundary must stay within 2 LSB of the nominal boundary of the same input and direction. A DAC whose full scale follows VD fails this.
- Process-corner cases: selected cases repeat the complete acquisition with the model section changed from `tt` to `ss`, `ff`, `sf` or `fs` (global FET corners, typical R and C) and to `ll` and `hh` (global R/C corners, typical FETs); the section applies to every device. Each must pass every stage predicate; for each section the boundary must increase strictly with the input and stay within 32 LSB of the nominal boundary P(c, i) vs B(i, d).
- Monotonicity: the forced-code response must be monotonic.
- Input hold: after `adc_hold` rises, later changes of `adc_in` must not move the decision boundary by more than 2 LSB. In a separate deck the codes from 3 below to 4 above the nominal increasing-direction boundary of two of the private inputs are repeated with `adc_in` stepped, once by +0.2 V and once by −0.2 V: in every cycle `adc_in` ramps to the stepped level over 170–175 ns (15 ns after `adc_hold` reaches its high level), stays there through the comparator sample at 400 ns and returns over 440–445 ns, before `adc_hold` falls. `hold_shift_lsb` is the largest distance between a stepped boundary and the nominal one; a stepped run whose decisions are not one high-to-low transition inside its codes counts as 16 LSB.
- Device voltage: every device must stay within 1.1 × its rated voltage. A device's stress is the largest |V| between its terminal pairs, evaluated on the extracted devices during nominal boundary-search transients; a level counts only when it is held for at least 1 ns. Bulk junctions are not checked. A class the design does not use reads 0 V.
- Power: a 0 V meter sits in series with every DUT port group. For each nominal case, the positive part of V × I of every port group is integrated over its coarse stage (0 to 8.5 µs; 17 codes × 500 ns) and divided by 8.5 µs; energy returned at one port or time never cancels energy delivered at another. The power is the largest of these averages over the nominal cases, in W.
- Completion: an ngspice failure, a log with `timestep too small`, `doAnalyses:`, `simulation aborted`, `analysis aborted` or `fatal error`, a transient that does not reach its endpoint, or a missing or nonfinite sample counts as a functional failure. This applies to every stage that is reached, in every case.

## Functional gates

All gates must pass.

| Key | Predicate | Meaning |
| --- | --- | --- |
| `adc_multi_boundary.function_pass` | range 1 1 | Every nominal case passes all stage predicates and reaches a 1 LSB bracket |
| `adc_multi_boundary.cross_input_order_pass` | range 1 1 | Strict ordering of the boundaries of adjacent inputs |
| `adc_multi_boundary.digital_supply_pass` | range 1 1 | Digital-supply corner cases pass, within 2 LSB |
| `adc_multi_boundary.process_corner_pass` | range 1 1 | Process-corner cases pass, ordered, within 32 LSB |
| `adc_multi_boundary.code_monotonic_pass` | range 1 1 | Monotonic forced-code response |
| `adc_multi_boundary.hold_shift_lsb` | range 0 2 | Boundary movement from `adc_in` changes after hold, LSB |
| `adc_multi_boundary.device_overstress_thin_v` | range 0 1.98 | Thin-oxide 1.8 V devices (`*_01v8*`, `special_*`, `cap_var_lvt`, `cap_var_hvt`), V |
| `adc_multi_boundary.device_overstress_3v3_v` | range 0 3.63 | `nfet_03v3_nvt`, V |
| `adc_multi_boundary.device_overstress_thick_v` | range 0 5.5 | 5 V devices (`*g5v0d10v5*`, `*05v0_nvt*`), V |

## Scored axes

All four axes are lower-is-better and use the identity transform.

| Axis | Key | Definition | Offset |
| --- | --- | --- | --- |
| area | (layout) | Width × height of the bounding box of the top cell `layout` (KLayout `dbbox()`: all layers, full hierarchy, including label text origins, so a label outside the drawn geometry enlarges the area), µm² | none (positive axis) |
| boundary_error | `adc_multi_boundary.boundary_error_max_lsb` | Maximum over the nominal cases of \|B(i, d) − 4096 × `adc_in`(i)/3.3 V\|, LSB | 1 LSB (nonnegative axis) |
| process_corner_shift | `adc_multi_boundary.process_corner_shift_max_lsb` | Maximum over the process-corner cases of \|P(c, i) − B(i, d)\|, LSB | 1 LSB (nonnegative axis) |
| power | `adc_multi_boundary.maximum_positive_input_power_w` | Power as defined above, W | none (positive axis) |

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

c is your value and o is the oracle's value of the same quantity, measured in the same grading job with the same extraction and simulations.

The physical checks and all functional gates form one qualification; if either fails, the reward is 0. A qualified layout earns

`reward = r_area^0.5 × r_boundary_error × r_process_corner_shift × r_power^0.5`

with exact, uncapped ratios: r = o / c for area and power, and r = (o + 1) / (c + 1) for boundary_error and process_corner_shift. A finite value outside an axis's domain (c <= 0 on a positive axis, c < 0 on a nonnegative axis) gives r = 0, so the reward is 0. Neither the ratios nor the reward is capped: a product above 1 gives a reward above 1. Missing or nonfinite required data counts as a functional failure. Each ratio is raised to its exponent before the product is taken: 1 for boundary_error, process_corner_shift; 1/2 for area, power.

## Tools

Magic 8.3.681, Netgen 1.5.323, KLayout 0.30.10, ngspice 42 and Xschem 3.4.6, with sky130A at `$PDKPATH=/root/.volare/sky130A`.

Python 3.10 with numpy, scipy and matplotlib.
