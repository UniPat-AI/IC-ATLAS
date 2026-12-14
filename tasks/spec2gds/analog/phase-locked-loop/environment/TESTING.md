The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# phase-locked-loop: testing and scoring specification

The macro is an integer-N frequency synthesizer: `clk` is the reference (period T_ref), `ua[1]` is the oscillator control voltage (the loop-filter node when the loop is closed), and `ua[0]` is the measured output.

## Deliverable and interface

The 30 terminals are `clk`, `ena`, `rst_n`, `ua[0]` … `ua[7]`, `ui_in[0]` … `ui_in[7]`, `uio_in[0]` … `uio_in[7]`, `uo_out[1]`, `VDPWR` and `VGND`.

| Terminal | Test connection |
| --- | --- |
| `VDPWR`, `VGND` | 1.8 V, 0 V |
| `clk` | Reference clock, 0 → 1.8 V pulse, 0.5 ns edges, 50 % duty, period T_ref: 50 ns at the open-loop points, a private fixed value at each lock point |
| `ena` | 1.8 V |
| `rst_n` | 0 V until 90 ns, rising to 1.8 V at 110 ns |
| `ua[0]` | Output fout; 1 GΩ to ground (plus 1 pF at the loaded point) |
| `ua[1]` | Open-loop points: driven, 0.45 V or 0.80 V. Lock points: undriven (only 1 GΩ to ground); the loop closes inside the macro |
| `ua[2]` … `ua[7]` | Each 1 GΩ to ground |
| `ui_in[3:0]` | Divider field (MSB `ui_in[3]`): 1000 at the open-loop points; a private fixed code at each lock point |
| `ui_in[7:4]` | Oscillator trim field (MSB `ui_in[7]`): 1111 at the trim point, 1000 at every other point |
| `uio_in[0]` … `uio_in[7]` | Each tied to ground |
| `uo_out[1]` | 1 GΩ to ground; not independently qualified |

Logic 1 is 1.8 V and logic 0 is 0 V. The divider field selects N(code) = 2 × (48 + ((code + 1) mod 16)), where code is the unsigned value of `ui_in[3:0]`; in lock, `ua[0]` runs at f_ref × N/100, so its expected period is 100 × T_ref/N. The trim field sets the free-running oscillator frequency: a larger trim code adds loading and must lengthen the `ua[0]` period at a fixed `ua[1]`.

Label rules:

- All 30 labels are required, with exactly these case-sensitive names; each indexed bit is a separate label. Point and box labels are both accepted.
- The extracted top cell may export only required names. An unlabeled net that the extractor exports as a port (for example a floating substrate or well net) is a rejection.
- Ports that the fixture drives incompatibly at any test point must be distinct extracted nets: every pair among `clk`, `ena`, `rst_n`, `ua[1]`, `ui_in[0:7]`, `uio_in[0:7]`, `VDPWR` and `VGND`, except pairs within one of the groups (`VDPWR`, `ena`, `ui_in[7]`), (`ui_in[4]`, `ui_in[5]`, `ui_in[6]`) and the compatible-alias group (`uio_in[0:7]`, `VGND`), which are driven identically at every point. In particular the divider bits `ui_in[0:3]` must be distinct from every other port. `ua[0]`, `ua[2:7]` and `uo_out[1]` have no distinctness rule.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements
- Extraction: the flattened top cell is extracted with Magic, with lumped self and coupling capacitance and no wire resistance. The same recipe is used for your layout and the oracle, and the simulated circuit is your own extracted devices and parasitics. Before simulation the extracted netlist is put into a canonical, lossless order by `canonical_flat_pex.py`; the agent image contains the identical script at `/opt/ams/canonical_flat_pex.py` (usage: `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`). Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike. Only device instances (`X`, model names starting with `sky130_fd_`) and R/C elements are supported in the extracted netlist.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the first capacitance extraction, `pre_rc.ext`, within 0.0001 pF); or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `clk ena rst_n ua[0] ua[1] ua[2] ua[3] ua[4] ua[5] ua[6] ua[7] ui_in[0] ui_in[1] ui_in[2] ui_in[3] ui_in[4] ui_in[5] ui_in[6] ui_in[7] uio_in[0] uio_in[1] uio_in[2] uio_in[3] uio_in[4] uio_in[5] uio_in[6] uio_in[7] uo_out[1] VDPWR VGND`. Every other label and its `port` record is deleted.

3. Extract:

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 1's `.ext` is kept as `pre_rc.ext`.

Pass 1's `.ext` is kept as `full_capacitance.ext`.

The netlist is written by `ext2spice` with extresist off, cthresh 0, rthresh 0, subcircuit top on.

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names). A transistor written as `w=<total> nf=N` is then simulated as `w=<total/N> nf=1 m=N`, with the per-finger width printed to six significant digits (`%g`); other `m` values are multiplied through.

## Test conditions

- Simulator: ngspice 42, `$PDKPATH/libs.tech/combined/sky130.lib.spice`, 25 °C, `.options trtol=20 reltol=2e-3`, one thread, no `.spiceinit`; everything else is an ngspice default. Each point is a fresh process starting from the ordinary power-up operating point: no `.ic`, `.nodeset`, UIC, preset or acquisition aid. A node connected to the rest of the circuit only through capacitors (for example a floating metal island) makes the DC matrix singular; if the operating point then does not finish, that counts as a functional failure.
- Open-loop points (TT): `tran 20p 0.5u 0.14u` with `ua[1]` forced to 0.45 V (`pll_osc`) and 0.80 V (`pll_control_080`); the trim point (`pll_trim_1111`, trim 1111, 0.45 V) runs to 0.6 µs; the loaded point (`pll_osc_load`, 0.45 V) adds 1 pF on `ua[0]`.
- Lock points: `tran 20p 3.2u 1.99u` with `ua[1]` undriven. The macro must acquire lock by itself before 2 µs and hold it to 3.2 µs; all lock measurements use the late window W = [2 µs, 3.2 µs]. Lock is checked at private fixed combinations of divider code and reference period, chosen to exercise several divider codes. At TT the `ua[0]` lock frequency lies within 22.7–26.6 MHz. The points are private and do not change; design the loop and every divider code for the whole ranges, not for particular points.
- Process corners: the open-loop decks and ratios also run at the global FET corners `ss`, `ff`, `fs` and `sf`, and lock is also checked at each of them, at private points whose `ua[0]` lock frequencies lie within that range. At a lock point only the `.lib` section changes; the open-loop corner decks also run the longer `tran 20p 0.8u 0.14u`.

- Open-loop period: `per5` = (t₇ − t₂)/5 from the second and seventh 0.9 V rising crossings of `ua[0]` after 150 ns. Swing = max − min of `ua[0]` over the last 120 ns of the deck's transient (W at the lock points).
- Lock measurements: `per20` = mean period over 20 cycles from the first 0.9 V rising crossing at or after 2 µs; `lock_period_ratio` = `per20`/(100 × T_ref/N); `period_spread` = (max − min)/mean of the complete periods in W; `vcon_drift` = mean `ua[1]` over [2.6, 3.2] µs minus mean over [2, 2.6] µs.
- Output waveform (`output_response_valid`): over [150 ns, end] (W at the lock points), every `ua[0]` sample within [−0.10, 2.00] V; at least six complete periods between 0.9 V rising crossings; every period within 0.5–1.5 × the median; in each period at least 10 % of the time at or below 0.36 V and at least 10 % at or above 1.44 V; no gap longer than 1.5 median periods at either end of the window.
- Device voltage: every device must stay within 1.1 × its rated voltage at every lock point (TT and corners) and the loaded point. A MOSFET's stress is the largest of |Vgs|, |Vgd| and |Vds| and a varactor's the voltage across it; a level counts only when it is held for at least 1 ns. Bulk junctions are not checked; an absent class reads 0 V.
- Power: for each terminal, V × I into the macro is integrated over its positive part (energy returned at one terminal never cancels input at another) over W and divided by its length; the power axis is the largest such sum over the TT lock points, in W.

## Functional gates

All gates must pass, at TT and, with the corner suffix, at each corner where that deck runs. `range a b` is inclusive.

| Key | Predicate | Meaning |
| --- | --- | --- |
| `pll_osc.swing`, `pll_control_080.swing`, `pll_trim_1111.swing`, `pll_osc_load.swing` | range 1.70 2.00 | Output swing, V (with 1 pF at `pll_osc_load`) |
| `pll_osc.per5`, `pll_control_080.per5`, `pll_trim_1111.per5` | positive | Open-loop period, s |
| `pll_osc.output_response_valid`, `pll_control_080.output_response_valid`, `pll_trim_1111.output_response_valid`, `pll_osc_load.output_response_valid` | = 1 | Output waveform valid |
| `pll_control_response.frequency_ratio` | range 1.005 1.30 | f(`ua[1]` = 0.80 V)/f(0.45 V) = `per5`(0.45 V)/`per5`(0.80 V) at trim 1000 |
| `pll_trim_response.period_ratio` | range 1.03 1.35 | `per5`(trim 1111)/`per5`(trim 1000) at 0.45 V |
| `pll_lock_<point>.swing` | range 1.70 2.00 | Swing over W, V |
| `pll_lock_<point>.output_response_valid` | = 1 | Output waveform valid over W |
| `pll_lock_<point>.lock_period_ratio` | range 0.999 1.001 | Locked to f_ref × N/100 within 0.1 % |
| `pll_lock_<point>.period_spread` | range 0 0.015 | Late-window period spread |
| `pll_lock_<point>.vcon_drift` | \|value\| <= 0.01 V | No settling left in W |
| `pll_lock_response.device_overstress_thin_v` | range 0 1.98 | Thin-oxide 1.8 V devices and varactors, V |
| `pll_lock_response.device_overstress_3v3_v` | range 0 3.63 | `nfet_03v3_nvt`, V |
| `pll_lock_response.device_overstress_thick_v` | range 0 5.5 | 5 V devices, V |

At each lock point the loop must lock: `ua[0]` must follow the point's divider code and reference, with no cycle slips and no settling left in W. The value of `ua[1]` itself is not gated.

## Scored axes

| Axis | Key | Definition | Direction | Offset |
| --- | --- | --- | --- | --- |
| area | (layout) | Width × height of the bounding box of the top cell `layout` (KLayout `dbbox()`: all layers, full hierarchy, including label text origins, so a label outside the drawn geometry enlarges the area), µm² | lower | none (positive axis) |
| lock_jitter | `pll_lock_response.worst_period_spread` | Largest `period_spread` over every lock point, TT and corners | lower | 1e-3 (nonnegative axis) |
| tuning_range | `pll_control_response.worst_frequency_ratio` | Smallest `frequency_ratio` over TT and the corners, each gated to [1.005, 1.30] | higher | none (positive axis) |
| power | `pll_lock_response.worst_settled_input_power_w` | Largest settled lock-mode input power over the TT lock points, W | lower | none (positive axis) |

The two performance axes trade off: a larger oscillator gain widens the tuning range but makes the closed loop more sensitive to control-voltage ripple, which widens the period spread.

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

c is your value and o is the oracle's value of the same quantity, measured in the same grading job with the same extraction and simulations.

The physical checks and all functional gates form one qualification; if either fails, the reward is 0. A qualified layout earns

`reward = r_area^0.5 × r_lock_jitter × r_tuning_range^0.5 × r_power^0.5`

with exact, uncapped ratios: r = o / c for area and power, r = c / o for tuning_range, and r = (o + 1e-3) / (c + 1e-3) for lock_jitter. A missing value, or a finite value outside an axis's domain, gives r = 0, so the reward is 0. Neither the ratios nor the reward is capped: a product above 1 gives a reward above 1. Missing or nonfinite required data counts as a functional failure. Each ratio is raised to its exponent before the product is taken: 1 for lock_jitter; 1/2 for area, power, tuning_range.

## Tools

Magic 8.3.681, Netgen 1.5.323, KLayout 0.30.10, ngspice 42 and Xschem 3.4.6, with sky130A at `$PDKPATH=/root/.volare/sky130A`.

Python 3.10 with numpy, scipy and matplotlib.
