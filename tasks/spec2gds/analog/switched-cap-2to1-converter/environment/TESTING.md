The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# switched-cap-2to1-converter: testing and scoring specification

## Deliverable and interface

| Label | Role | Test connection |
| --- | --- | --- |
| `VDD` | Supply | 1.8 V source to ground (1.6 V in the supply-tracking run) |
| `VSS` | Ground | Global ground (simulator node 0) |
| `clk` | Clock input | 0/1.8 V square wave, `fclk=32768 Hz` |
| `vcm` | Midrail output, about 0.9 V | 6 pF in parallel with 100 MOhm to ground (4.5 MOhm in the loaded run) |

Label rules:

- The label text must equal the port name exactly (case-sensitive). Labels with any other text are ignored; a required name with no label is a physical failure.
- Point and box labels are accepted.
- `VDD`, `VSS` and `clk` are driven by ideal fixture sources and must be three distinct nets: a short between any two of them is a physical rejection. Equal label text or a resistor path is not a short.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements

- Extraction is capacitance-only: Magic extracts self and coupling capacitance, with no distributed wire resistance or RC/IR-drop model. Physical resistor devices remain part of the circuit. Your layout and the oracle use the same recipe, and missing devices or connections are never replaced from a reference circuit. Before simulation the extracted netlist is put into a canonical, lossless order by `canonical_flat_pex.py`; the agent image contains the identical script at `/opt/ams/canonical_flat_pex.py` (usage: `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`).
- Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the capacitance extraction, `layout_f.ext`, within 0.0001 pF); or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.
- A completed physical failure (invalid input, missing or floating port, DRC violation) scores 0. A tool failure counts as a functional failure.

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `VDD VSS clk vcm`. Every other label and its `port` record is deleted.

3. Extract:

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

The netlist is written by `ext2spice` with extresist off, cthresh 0, rthresh 0, subcircuit top on.

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names). A transistor written as `w=<total> nf=N` is then simulated as `w=<total/N> nf=1 m=N`, with the per-finger width printed to six significant digits (`%g`); other `m` values are multiplied through.

## Test conditions

- Models: `$PDKPATH/libs.tech/combined/sky130.lib.spice`, section `tt`. Temperature: ngspice default 27 °C.
- Process corners: every run below is repeated at the pinned library's global FET corners `ss`, `ff`, `sf` and `fs` (first letter NMOS, second PMOS; s = slow, f = fast), changing only the library section.
- Fixture: VDD source 1.8 V; clock `PULSE(0 1.8 {0.5/fclk} 10p 10p {0.5/fclk} {1/fclk})` with `T=1/fclk`; 6 pF and 100 MOhm from `vcm` to ground. `.ic v(vcm)=0` without `uic`: the output is held at 0 V for the initial operating point and then released, so start-up from an empty output is part of the test.
- Transient from 0 to `25T = 762.939453125 us` with output step T/20 (`.tran {T/20} {25T} 0 <maximum step>`, 50 ns unless stated) and the options `.options method=gear maxord=2 chgtol=1e-17 trtol=1 reltol=1e-3 vntol=1e-6 abstol=1e-12`; everything else is an ngspice default.
- Three runs per condition, each the same fixture except as stated: the light-load run; the supply-tracking run at VDD = 1.6 V (clock unchanged at 1.8 V, same load and initial condition); the loaded run with the output resistor lowered to 4.5 MOhm (about 200 nA at 0.9 V), VDD = 1.8 V.
- Windows: output statistics over 610.352–762.939 us; whole-cycle means over `[20T,21T]` through `[24T,25T]`; currents and powers over `[19.75T,24.75T]` = `[602.72216796875,755.31005859375] us`. Start-up before these windows is not checked against the output limits.
- Numerical qualification: the TT light-load run is repeated with maximum time steps 50, 25, 12.5 and 6.25 ns until two adjacent runs agree (VDD current and DUT input power within 0.5%; output mean, minimum, maximum, ripple, cycle drift and each cycle mean within 0.001 V); the TT values come from the finer run of that pair. No agreeing pair by 6.25 ns counts as a functional failure.
- This task has no private test points: every condition is stated here.

## Functional gates

All gates must pass. `range a b` means a <= value <= b (inclusive); `inf` means no upper limit. Missing or nonfinite required data counts as a functional failure.

| Gate key | Range | Meaning |
| --- | --- | --- |
| `converter_measurements.vcm_avg` | 0.85 0.93 | Light-load mean output over 610.352–762.939 us, V |
| `converter_measurements.vcm_min` | 0.85 0.93 | Minimum output over the same window, V |
| `converter_measurements.vcm_max` | 0.85 0.93 | Maximum output over the same window, V |
| `converter_measurements.vcm_cycle_drift_v` | 0 0.0002 | Largest absolute difference of adjacent whole-cycle means over cycles 20–24, V (0.2 mV) |
| `converter_measurements.vcm_avg_vdd1p6` | 0.755 0.827 | Mean output over the window in the VDD = 1.6 V run, V (the 1.8 V window scaled by 1.6/1.8) |
| `converter_measurements.vcm_supply_slope` | 0.40 0.60 | `(vcm_avg - vcm_avg_vdd1p6) / 0.2`, V per V of supply (0.5 for a VDD/2 converter) |
| `converter_measurements.vcm_avg_load` | 0.70 0.93 | Mean output over the window in the 4.5 MOhm loaded run, V |
| `converter_measurements.load_efficiency` | 0.55 1.0 | Loaded run: `P_load / P_in`, with P_load the mean power into the 4.5 MOhm resistor and P_in the all-port positive DUT input power, both over `[19.75T,24.75T]` |
| `converter_measurements.load_current_gain` | 1.41 inf | Loaded run: `1.8 V * I_load / P_in`, with I_load (`load_current_na`, nA) the mean current into the 4.5 MOhm resistor over the same interval (no upper limit; ideal 2:1 converter 2) |
| `converter_measurements.device_overstress_thin_v` | 0 1.98 | Thin-oxide 1.8 V devices (`*_01v8*`, `special_*`, `cap_var_*`), V |
| `converter_measurements.device_overstress_3v3_v` | 0 3.63 | `nfet_03v3_nvt`, V |
| `converter_measurements.device_overstress_thick_v` | 0 5.5 | 5 V devices (`*g5v0d10v5*`, `*05v0_nvt*`), V |

Each of the first nine keys also exists as `converter_measurements_<c>.<key>` for c = `ss`, `ff`, `sf` and `fs` with the same limits (for example `converter_measurements_ss.vcm_avg`). The windows are not re-centred per corner. The device-overstress keys have no corner copies: each is already the worst value over every transient at TT and at the four corners.

Device voltage: the limits are 1.1 × the device's rated voltage. A MOSFET's stress is max(|Vgs|, |Vgd|, |Vds|) and a varactor's is |V(c0) − V(c1)|; a device's value is the largest stress held for at least 1 ns in any transient (light-load, 1.6 V and loaded runs, start-up included). A class reports the largest value of its devices, and 0 when the class is absent.

Why the loaded-run gates: a linear (non-switching) midrail source, such as a resistive or transistor divider, a follower or a series regulator fed from VDD or from the clock high level, delivers every coulomb of load charge from a 1.8 V source. Its load-current gain is at most 1 and its efficiency at most about vcm/VDD, so it fails. A 2:1 switched-capacitor converter draws about half of the load charge from VDD (ideal gain 2), so only switched (charge-transfer) conversion that still regulates under the 200 nA-class load can pass.

## Scored axes

| Axis | Key | Definition | Direction | Transform and offset |
| --- | --- | --- | --- | --- |
| area | — | Width × height of the KLayout bounding box (`dbbox()`) of the top cell `layout`, µm², over all layers, labels and the full hierarchy | lower | identity, positive |
| power | `converter_measurements.dut_total_input_power_nw` | TT light-load run: mean over `[19.75T,24.75T]` of the summed positive input power of every DUT port, nW. Clock and output-port energy entering the DUT counts; returned energy does not cancel positive input at another time or port | lower | identity, positive |
| efficiency | `converter_measurements.load_efficiency_worst` | Worst (smallest) `load_efficiency` over TT and `ss`, `ff`, `sf`, `fs` | higher | identity, positive |
| output_impedance | `converter_measurements.output_impedance_ohm` | Worst (largest) over TT and `ss`, `ff`, `sf`, `fs` of `abs(vcm_avg - vcm_avg_load) / (load_current_na * 1e-9)`: the output-voltage change from the light-load to the loaded run per ampere of measured load current, ohm. Zero is a valid value | lower | identity, nonnegative; offset 1000 ohm |

The VDD signed current (`idd_na`) is measured as a diagnostic and is not scored.

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

c is your value and o the oracle's value on an axis, after the axis transform.

The physical checks and all functional gates form one qualification; if either fails, the reward is 0. A qualified layout earns

`reward = r_area^0.5 * r_power^0.5 * r_efficiency * r_output_impedance^0.5`

with exact, uncapped ratios: lower is better, r = o/c (area, power); higher is better, r = c/o (efficiency); the nonnegative output impedance uses the fixed offset of 1000 ohm, `r_output_impedance = (o + 1000)/(c + 1000)`. A finite value outside the axis domain (c <= 0 on a positive axis, c < 0 on a nonnegative axis) gives r = 0, so a qualified design then earns 0. Neither the ratios nor the reward are capped, so the reward exceeds 1 when the product exceeds 1. There is no scoring margin or area cutoff. Each ratio is raised to its exponent before the product is taken: 1 for efficiency; 1/2 for area, power, output_impedance.

## Tools

Magic 8.3.681, netgen 1.5.323, KLayout 0.30.10 (Python module), ngspice 42 and sky130A at `$PDKPATH=/root/.volare/sky130A`.

Python 3.10 with numpy, scipy and matplotlib.
