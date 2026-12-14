The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# bandgap-reference: testing and scoring specification

## Deliverable and interface

| Label | Role | Test connection |
| --- | --- | --- |
| `vdd` | Supply | 1.8 V in every temperature sweep; five fixed values in 1.62–1.98 V in the supply OPs |
| `vss` | Ground | 0 V |
| `vbg` | Reference output | 100 fF capacitor to `vss`, no other load |
| `bias` | Bias input | Drain of an external NMOS current mirror (see Test conditions) |
| `trim[15]` … `trim[0]` | Trim inputs (16 labels) | `trim[8]` at `vdd`, every other bit at `vss` |
| `vsub` | Substrate terminal | Tied externally to `vss`; no separate substrate domain |

Label rules:

- All 21 labels are required, with exactly these case-sensitive names. Point and box labels are both accepted.
- The extracted top cell may export only required names. An unlabeled net that the extractor exports as a port (for example a floating substrate or well net) is a rejection.
- Ports in different groups must be on different extracted nets: {`vdd`, `trim[8]`}, {`vbg`}, {`vss`, `vsub` and the other fifteen `trim` bits}. A shared net inside one group is allowed, because the fixture drives those ports alike; `bias` is in no group but must still bind compatibly to its fixture node.
- The fixture attaches at your labeled ports, so a port's location can change the wire resistance a measurement sees.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements
- Extraction: the flattened top cell is extracted with Magic, with lumped self and coupling capacitance plus wire resistance (`extresist`). The same recipe is used for your layout and the oracle, and the simulated circuit is your own extracted devices and parasitics. Before simulation the extracted netlist is put into a canonical, lossless order by `canonical_flat_pex.py`; the agent image contains the identical script at `/opt/ams/canonical_flat_pex.py` (usage: `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`).
- Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the first capacitance extraction, `pre_rc.ext`, within 0.0001 pF); if the wire-resistance pass changes a device, a device parameter or a port record, or moves a device terminal or a port to another conductor once wire resistors are contracted; or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `vdd vbg vss bias trim[15] trim[14] trim[13] trim[12] trim[11] trim[10] trim[9] trim[8] trim[7] trim[6] trim[5] trim[4] trim[3] trim[2] trim[1] trim[0] vsub`. Every other label and its `port` record is deleted.

3. Extract:

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 1's `.ext` is kept as `pre_rc.ext`.

Then every `node` and `substrate` record of that `.ext` whose name ends in `#` and whose layer is one of `li p poly ndif pdif ndiff pdiff mvndif mvpdif nw pw dnw m1 m2 m3 m4 m5 met1 met2 met3 met4 met5 metal1 metal2 metal3 metal4 metal5 locali xpc npc pc mcon via via2 via3 via4` is re-labelled with its own name, on that same layer, in the one-internal-unit square at the record's coordinate. The recipe waits 1.1 s and then saves `layout_f`, so the saved cell is strictly newer than the previous pass's `.ext` under one-second file timestamps, and extracts again, so the next pass keeps these net names.

Pass 2: Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 2's `.ext` is kept as `full_capacitance.ext`.

Pass 3: Magic's resistance extraction is enabled (`extract do resistance`); no capacitance is extracted (`extract no capacitance`); no coupling capacitance is extracted (`extract no coupling`). `extresist` settings for this pass: tolerance 10; simplify on; mindelay 0.

Pass 3's `.ext` is kept as `resistance_only.ext`.

`ext2sim` with labels on writes a `.sim` netlist from the `.ext` that is on disk at this point.

`extresist all` then solves the wire-resistance network from the `.ext` and `.sim` that are on disk at this point.

`full_capacitance.ext` is copied back over `layout_f.ext`, so what follows uses that pass's capacitance.

The netlist is written by `ext2spice` with extresist on, cthresh 0, rthresh 0, subcircuit top on.

The Magic process that writes wire resistors runs under a preloaded fixed-address allocator (`LD_PRELOAD`), because `extresist` orders its nodes by heap address; a plain Magic run can differ slightly from it and from run to run.

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names). A transistor written as `w=<total> nf=N` is then simulated as `w=<total/N> nf=1 m=N`, with the per-finger width printed to six significant digits (`%g`); other `m` values are multiplied through.

## Test conditions

- Fixture: `vdd` supply, `vss` = 0 V, `vsub` tied to `vss`, 100 fF from `vbg` to `vss`, `trim[8]` at `vdd` and the other trim bits at `vss` (one fixed trim code). No other output load; the power-up runs below are the only transient stimulus.
- Bias peripheral (outside your GDS): a 250 nA current source from `vdd` feeds a diode-connected `sky130_fd_pr__nfet_01v8`; a matching NMOS with its drain on `bias` mirrors it and sinks current from your `bias` port. Both have W=1 µm, L=2 µm, nf=1, mult=4 and m=4, with sources and bulks at `vss`. The peripheral is present at every supply, temperature and process corner, and it follows the corner of the analysis.
- Models: `$PDKPATH/libs.tech/combined/sky130.lib.spice` with `MC_SWITCH=0`, section `tt` unless stated otherwise.
- TT temperature sweep: VDD = 1.8 V, -40 to 125 °C in 1.0 °C steps (166 points).
- Supply operating points: five independent TT operating points at 27 °C, at five fixed VDD values that span 1.62–1.98 V (1.8 V ± 10 %); both limits are among them. The values inside the range are the same in every grading run, so design for the whole supply range, not for particular values.
- Process corners: the same 1.8 V temperature sweep (166 points) with library section `ss`, `ff`, `sf` or `fs` instead of `tt` (first letter NMOS, second PMOS). These are the global FET corners; no resistor/capacitor, mixed or mismatch corner is simulated. The selected section applies to every device in that analysis, including the bias peripheral.
- Solver: ngspice 42 DC temperature sweeps, operating points and the power-up transients below; each analysis is its own process starting from ngspice's default initial state, with `.option rshunt=1e12 gminsteps=0 reltol=1e-5 vntol=1e-8 abstol=1e-14`.
- Power-up and stability: `vdd` starts at 0 V and ramps linearly to 1.8 V, over 1 ms (slow ramp) or 20 µs (fast ramp). The transient starts from the ordinary DC operating point with `vdd` at 0 V (no `.ic`, `.nodeset` or UIC) and adds `.option method=gear maxord=2` to the options above. Once at 1.8 V, `vdd` steps up by 10 mV over 100 ns, holds for 10 µs and steps back over 100 ns: slow `vdd` = PWL(0 0, 1m 1.8, 2m 1.8, 2.0001m 1.81, 2.01m 1.81, 2.0101m 1.8) with `tran 1u 3m`; fast `vdd` = PWL(0 0, 20u 1.8, 1m 1.8, 1.0001m 1.81, 1.01m 1.81, 1.0101m 1.8) with `tran 1u 2m` (1 µs output step, which also bounds the internal step). Over the final window, 2.4–3 ms (slow) or 1.6–2 ms (fast), `vbg_win_min` and `vbg_win_max` are the minimum and maximum of `vbg` and `vbg_win_pp` their difference. `dc_mismatch_v` is the larger distance of those two values from the DC value of the same library section and temperature, read from that section's 1.8 V temperature sweep (its −40, 27 or 125 °C point). The runs use private fixed combinations of library section (`tt`, `ss`, `ff`, `sf`, `fs`), temperature (−40, 27 or 125 °C) and ramp, the same in every grading run, so the design must power up and settle to its DC solution at every section, temperature and ramp. An output that oscillates, keeps drifting or settles in another state fails.
- MOS junction bias: at every point of the five temperature sweeps, no MOSFET source or drain junction may be forward biased by more than 0.3 V (`junction_forward_v`, the largest V(source or drain) − V(bulk) of any p-channel device and V(bulk) − V(source or drain) of any n-channel device, 0 when none is forward biased). The models give a MOS junction only a diode, with no parasitic bipolar collector current, so a forward-biased MOS junction is outside what they describe; use the PDK bipolar devices for a junction-based reference. PDK diodes and bipolars are not MOSFETs and are not checked.
- Measured quantities, all required and finite (80): the gated values below except the derived `dc_mismatch_v`, the VBG of each of the five temperature sweeps at −40, 27 and 125 °C (`vbg_m40`, `vbg_27`, `vbg_125`), the TT span `dc_bandgap_simple.delta` (maximum minus minimum VBG over the 166 TT points), `dc_bandgap_simple.idd_max` and the power `dc_bandgap_simple.dut_total_input_power_w`. `idd_max` is the maximum of the VDD source current `-i(vdd)` over the TT sweep; this current includes the fixture branches, so it is neither DUT power nor bias-port current.
- Power: at each TT temperature point, the positive input power `max(V_g*I_into_DUT_g, 0)` of every DUT port group (supply, ground, bias, trims, output and `vsub`) is summed; the power is the largest of these 166 sums, in W. Power returned at one port does not cancel input at another, and energy consumed only in the external mirror is excluded. The supply OPs and the corner sweeps do not enter the power.

## Functional gates

All gates must pass. `range a b` means a <= value <= b. Every required measurement must be finite.

| Key | Predicate | Meaning |
| --- | --- | --- |
| `dc_bandgap_simple.vecmin(vbg)` | range 1.15 1.25 | Minimum VBG over the TT temperature sweep, V |
| `dc_bandgap_simple.vecmax(vbg)` | range 1.15 1.25 | Maximum VBG over the TT temperature sweep, V |
| `line_supply_<point>.v(vbg)`, one gate per supply OP | range 1.15 1.25 | VBG at each TT 27 °C supply OP, V |
| `dc_bandgap_<corner>.vecmin(vbg)` and `dc_bandgap_<corner>.vecmax(vbg)` for `<corner>` = `ss`, `ff`, `sf`, `fs` | range 1.15 1.25 | Minimum and maximum VBG over that corner's 166-point temperature sweep, V |
| `dc_bandgap_simple.junction_forward_v` and `dc_bandgap_<corner>.junction_forward_v` for `<corner>` = `ss`, `ff`, `sf`, `fs` | range 0 0.3 | Largest MOS source/drain junction forward bias over that sweep, V |
| `startup_<point>.vbg_win_min`, `startup_<point>.vbg_win_max` at every power-up point | range 1.15 1.25 | Minimum and maximum VBG over the final window, V |
| `startup_<point>.vbg_win_pp` at every power-up point | range 0 0.001 | VBG peak-to-peak over the final window, V |
| `startup_<point>.dc_mismatch_v` at every power-up point | range 0 0.005 | Distance of the final window from the DC value of the same section and temperature, V |

The [1.15,1.25] V window is the nominal output specification, 1.2 V ± 50 mV. It must hold over the full temperature range at TT and at every global FET corner; it is not re-centred per corner and has no corner-specific tolerance.

## Scored axes

All four axes are lower-is-better and use the identity transform.

| Axis | Key | Definition | Offset |
| --- | --- | --- | --- |
| area | (layout) | Width × height of the bounding box of the top cell `layout` (KLayout `dbbox()`: all layers, full hierarchy, including label text origins, so a label outside the drawn geometry enlarges the area), µm² | none (positive axis) |
| power | `dc_bandgap_simple.dut_total_input_power_w` | Maximum simultaneous all-port DUT input power over the TT temperature sweep, W (defined above) | none (positive axis) |
| temperature_span | `dc_bandgap_simple.delta_worst` | Worst temperature span: the largest maximum-minus-minimum VBG over one 166-point sweep, worst over the TT sweep and the `ss`, `ff`, `sf` and `fs` corner sweeps, V | 1e-8 V (nonnegative axis) |
| line_regulation | `line_supply_19.line_regulation` | Maximum minus minimum VBG over the five TT 27 °C supply OPs across VDD = 1.62–1.98 V, V | 1e-5 V (nonnegative axis) |

Both derived axes are computed from the already acquired sweeps and supply OPs; no simulation is added. A candidate zero span or zero line regulation is legal.

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

c is your value and o is the oracle's value of the same quantity, measured in the same grading job with the same extraction and simulations.

The physical checks and all functional gates form one qualification; if either fails, the reward is 0. A qualified layout earns

`reward = r_area^0.5 × r_power^0.5 × r_temperature_span × r_line_regulation`

with exact, uncapped ratios: r = o / c for area and power, and r = (o + d) / (c + d) for the nonnegative error axes, with d = 1e-8 V for temperature_span and d = 1e-5 V for line_regulation. A finite value outside an axis's domain (c <= 0 on a positive axis, c < 0 on a nonnegative axis) gives r = 0, so the reward is 0. Neither the ratios nor the reward is capped: a product above 1 gives a reward above 1. Missing or nonfinite required data counts as a functional failure. Each ratio is raised to its exponent before the product is taken: 1 for temperature_span, line_regulation; 1/2 for area, power.

## Tools

Magic 8.3.483, Netgen 1.5.323, KLayout 0.30.10, ngspice 42 and Xschem 3.4.6, with sky130A at `$PDKPATH=/root/.volare/sky130A`.

Python 3.10 with numpy, scipy and matplotlib.
