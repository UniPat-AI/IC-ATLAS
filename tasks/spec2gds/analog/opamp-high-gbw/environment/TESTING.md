The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# opamp-high-gbw: testing and scoring specification

## Deliverable and interface

These nine labels are required:

| Label | Role | Connection in the tests |
| --- | --- | --- |
| `avdd` | analog supply | 3.3 V |
| `avss` | analog ground | 0 V |
| `dvdd` | digital (enable-logic) supply | 1.8 V |
| `dvss` | digital ground | 0 V |
| `ena` | enable input, active high | held at `dvdd`, except in the enable test, which has its own `ena` drive |
| `ibias` | bias input | an ideal 100 nA current source from `avdd` into `ibias`, in every test |
| `vinp`, `vinn` | non-inverting and inverting inputs | set per test (Test conditions) |
| `vout` | output | 5 kΩ in parallel with 30 pF to a fixed 1.65 V reference; the enable test has its own load level |

Label rules:

- A required label's string equals the name exactly (case-sensitive, no whitespace). Point and box labels are accepted.
- The extracted top cell may export only the nine names; any extra exported port is a rejection.
- Hard-distinct ports: `avdd`, `vinn`, `vinp`, {`dvdd`, `ena`} and {`avss`, `dvss`} must be five mutually distinct native nets. {`dvdd`, `ena`} and {`avss`, `dvss`} are the declared compatible alias groups, so the physical check accepts a shared net inside a group, but tying `ena` to `dvdd` fails the enable gates. `vout` and `ibias` have no additional distinctness rule.
- The fixture attaches at your labeled port locations. In the scored C-only netlist only the attached net matters; in the supply-rail netlist of the `pi` gate, the location of the supply and ground ports sets where supply current enters the rail resistance.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements

- Rejected input (score 0): a missing, unattached or floating required port; an extra exported port.
- Scored extraction: Magic full self- and coupling-capacitance extraction, **C-only** (no wire resistance), so each net, including every supply and ground net, is one ideal node. The same recipe is applied to the oracle. Before simulation the extracted netlist is put into a canonical, lossless order by `canonical_flat_pex.py`; the agent image contains the identical script at `/opt/ams/canonical_flat_pex.py` (usage: `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`). Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the first capacitance extraction, `pre_rc.ext`, within 0.0001 pF); if the wire-resistance pass changes a device, a device parameter or a port record, or moves a device terminal or a port to another conductor once wire resistors are contracted; or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.
- Supply-rail netlist: a second extraction keeps wire resistance inside `avdd`, `avss`, `dvdd` and `dvss` only (every signal net stays C-only). It is used only by the supply-rail gate `pi.rails_offset_v`, never for a scored value.
- Rated device voltage (TT `av0`, `cmrr` and enable tests): every device must stay within 1.1 × its rated voltage: thin-oxide 1.8 V devices at most 1.98 V, `nfet_03v3_nvt` at most 3.63 V, 5 V devices at most 5.5 V. A MOSFET's stress is the largest of |Vgs|, |Vgd| and |Vds|; a varactor's is the voltage across it. In a transient a level counts only when it is held for at least 1 ns. A device class the design does not use reads 0 V.

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `avdd vout ibias vinn vinp dvdd dvss ena avss`. Every other label and its `port` record is deleted.

3. Extract:

Every test except the supply-rail gate `pi.rails_offset_v` uses the capacitance-only run.

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

The netlist is written by `ext2spice` with extresist off, cthresh 0, rthresh 0, subcircuit top on.

The supply-rail netlist adds the wire-resistance run, in its own scratch directory after steps 1 and 2.

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 1's `.ext` is kept as `pre_rc.ext`.

Then every `node` and `substrate` record of that `.ext` whose name ends in `#` and whose layer is one of `li p poly ndif pdif ndiff pdiff mvndif mvpdif nw pw dnw m1 m2 m3 m4 m5 met1 met2 met3 met4 met5 metal1 metal2 metal3 metal4 metal5 locali xpc npc pc mcon via via2 via3 via4` is re-labelled with its own name, on that same layer, in the one-internal-unit square at the record's coordinate. The recipe waits 1.1 s and then saves `layout_f`, so the saved cell is strictly newer than the previous pass's `.ext` under one-second file timestamps, and extracts again, so the next pass keeps these net names.

Pass 2: Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 2's `.ext` is kept as `full_capacitance.ext`.

Pass 3: Magic's resistance extraction is enabled (`extract do resistance`); no capacitance is extracted (`extract no capacitance`); no coupling capacitance is extracted (`extract no coupling`). `extresist` settings for this pass: tolerance 10; simplify off; mindelay 0; wire resistance only on `avdd`, `avss`, `dvdd`, `dvss`, every other net excluded with `extresist ignore`.

Pass 3's `.ext` is kept as `resistance_only.ext`.

`ext2sim` with labels on writes a `.sim` netlist from the `.ext` that is on disk at this point.

`extresist all` then solves the wire-resistance network from the `.ext` and `.sim` that are on disk at this point.

`full_capacitance.ext` is copied back over `layout_f.ext`, so what follows uses that pass's capacitance.

The netlist is written by `ext2spice` with extresist on, cthresh 0, rthresh 0, subcircuit top on.

The Magic process that writes wire resistors runs under a preloaded fixed-address allocator (`LD_PRELOAD`), because `extresist` orders its nodes by heap address; a plain Magic run can differ slightly from it and from run to run.

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names). A transistor written as `w=<total> nf=N` is then simulated as `w=<total/N> nf=1 m=N`, with the per-finger width printed to six significant digits (`%g`); other `m` values are multiplied through.

## Test conditions

All tests use `$PDKPATH/libs.tech/combined/sky130.lib.spice` at 27 °C with no mismatch, run in plain ngspice 42 (no `.spiceinit`, no compatibility mode) with default tolerances and default integration, except that the enable-test transient uses Gear integration. Supplies are `avdd` = 3.3 V, `dvdd` = 1.8 V, `avss` = `dvss` = 0 V, and `ibias` receives 100 nA from `avdd`. The corner copies load the ss, ff, sf or fs global FET corner section of the same library instead of tt and are otherwise unchanged.

| Test | Corners | Configuration and stimulus | Measures |
| --- | --- | --- | --- |
| `av0` | TT, ss, ff, sf, fs | Open loop, `ena` at `dvdd`; inputs at a 1.65 V common mode with a differential `vid` (vinp = 1.65 V + vid/2, vinn = 1.65 V − vid/2); load 5 kΩ ∥ 30 pF to 1.65 V. A transient ramp of `vid` from −10 mV to +10 mV over 10 s (`tran 5m 10`: 5 ms output step) finds the input offset. `vid` is then held at that offset and an AC sweep from 1 Hz to 1 GHz (100 points per decade) gives H(f) = vout/vid. A final operating point in the same run gives the quiescent power. | offset, gain, UGF, phase margin, stability, power, device voltage |
| `cmrr` | TT, ss, ff, sf, fs | Two copies of your layout, each with its own 100 nA `ibias` source and its own 5 kΩ ∥ 30 pF load to 1.65 V. Each copy is a unity-gain follower at DC: `vout` returns to `vinn` through 1 GΩ and `vinp` sits at 1.65 V DC, so the operating point is the `av0` one (inputs and output at about 1.65 V); `vinn` is also tied to the AC source node through 1 F, so the loop is open over the AC sweep from 1 Hz to 1 GHz. The AC source is 1 V on top of the 1.65 V DC. The common-mode copy has `vinp` on the AC source, so both inputs move together; the differential copy has `vinp` on the plain 1.65 V DC source, so only `vinn` moves. | CMRR at 100 kHz, device voltage |
| `ena_toggle` | TT, ss, ff, sf, fs | Unity-gain follower (`vout` tied to `vinn`), `vinp` at 1.65 V, the 5 kΩ ∥ 30 pF load returned to 1.95 V. `ena` is low to 2 µs, rises in 10 ns to `dvdd`, stays high to 42 µs, falls in 10 ns and stays low to 82 µs. | turn-on and turn-off time, disabled `avdd` current, device voltage |
| `pi` | TT | The `av0` fixture with a DC sweep of `vid` from −3 mV to +3 mV in 0.1 mV steps, first on the C-only netlist, then on the supply-rail netlist. | input offset with supply-rail resistance |

Measurements:

- `input_offset_voltage`: the `vid` at which `vout` last rises through 1.65 V during the `av0` ramp.
- `av0_lin`: |H(1 Hz)| in V/V. `ugf`: the first downward 0 dB crossing of |H|, in Hz.
- `phase_margin`: the phase of H is unwrapped continuously from its principal value at 1 Hz; every 0 dB crossing, in either direction, has margin 180° + phase, and `phase_margin` is the smallest of them, in degrees. `stability_valid` is 1 only if H(1 Hz) has a positive real part and magnitude above 1, |H(1 GHz)| is below 1, no crossing is ambiguous (plateau, tangential touch, unity at a sweep end, phase step indistinguishable from ±180°) and every crossing margin lies in (0°, 180°].
- `cmrr_100k`: dB of the differential copy's output minus dB of the common-mode copy's output at 100 kHz. `cmrr_100k_bounded` = min(`cmrr_100k`, 120 dB): the mismatch-free fixture is clipped at a 120 dB measurement ceiling.
- `dut_quiescent_input_power_w`: at the final `av0` operating point (TT), the sum over all nine ports (ports on one shared net count once) of max(V × I into the layout, 0), in W.
- `turn_on_s`, `turn_off_s`: time from the 50 % point of the `ena` edge until `vout` last enters ±10 mV of its settled level for that `ena` state, the mean of `vout` over 35–41 µs (enabled) or 72–82 µs (disabled). Enabled, the settled level must be within 0.1 V of `vinp`; disabled, it must be more than 0.1 V from `vinp` and more than 10 mV from the enabled level (a high-impedance output pulled by the load, or a clamped output, both count as off). An output that never settles, never follows or never changes level is charged the whole `ena` interval and fails.
- `iavdd_off_a`: the mean current of the 3.3 V `avdd` source while disabled, over 72–82 µs. It includes the 100 nA bias source, which stays on.
- `rails_offset_v`: the `vid` at which `vout` last rises through 1.65 V in the `pi` sweep on the supply-rail netlist, interpolated linearly between the 0.1 mV sweep points. A high-gain output swings across most of the supply between two adjacent points, so the value is only known to lie between them: the gate asks that the last rising crossing lie between the -0.1 mV and +0.1 mV sweep points. It is an absolute offset, not a change from the C-only offset. `rails_valid` is 1 when the supply-rail extraction, both sweeps and that crossing completed; 0 (unavailable) fails the gate.

## Functional gates

Every gate requires a finite value. `range a b` means a ≤ value ≤ b (inclusive); `positive` means value > 0.

| Key | Predicate | Requirement |
| --- | --- | --- |
| `av0.input_offset_voltage` | range -0.001 0.001 | input offset within ±1 mV |
| `av0.av0_lin` | positive | |
| `av0.ugf` | positive | |
| `av0.phase_margin` | positive; range 54.4 180 | at least 54.4° at every unity crossing |
| `av0.stability_valid` | positive | unambiguous, bracketed response |
| `cmrr.cmrr_100k_bounded` | range 82.1 120 | CMRR at least 82.1 dB at 100 kHz; 120 dB is the ceiling and never fails |
| `pi.rails_valid` | positive | supply-rail result available |
| `pi.rails_offset_v` | range -0.0001 0.0001 | offset with supply-rail resistance within ±0.1 mV (between the -0.1 mV and +0.1 mV sweep points) |
| `av0.device_overstress_thin_v`, `cmrr.device_overstress_thin_v`, `ena_toggle.device_overstress_thin_v` | range 0 1.98 | thin-oxide 1.8 V devices |
| `av0.device_overstress_3v3_v`, `cmrr.device_overstress_3v3_v`, `ena_toggle.device_overstress_3v3_v` | range 0 3.63 | `nfet_03v3_nvt` |
| `av0.device_overstress_thick_v`, `cmrr.device_overstress_thick_v`, `ena_toggle.device_overstress_thick_v` | range 0 5.5 | 5 V devices |
| `ena_toggle.turn_on_s` | range 0 20e-6 | on within 20 µs of `ena` rising |
| `ena_toggle.turn_off_s` | range 0 5e-6 | off within 5 µs of `ena` falling |
| `ena_toggle.iavdd_off_a` | range -1e-6 1e-6 | at most 1 µA from `avdd` while disabled |

Corner copies: `av0.input_offset_voltage`, `av0.av0_lin`, `av0.ugf`, `av0.phase_margin` (both predicates), `av0.stability_valid`, `cmrr.cmrr_100k_bounded`, `ena_toggle.turn_on_s`, `ena_toggle.turn_off_s` and `ena_toggle.iavdd_off_a` each also exist as `<prefix>_<corner>.<key>` (for example `av0_ss.phase_margin`, `cmrr_fs.cmrr_100k_bounded`, `ena_toggle_sf.turn_on_s`) for ss, ff, sf and fs, with the same limits. The device-voltage gates and the two `pi` gates are TT only. A layout that ties `ena` to `dvdd` cannot pass the enable gates.

## Scored axes

| Axis | Key | Definition | Direction | Transform / offset |
| --- | --- | --- | --- | --- |
| area | (layout) | Width × height of the bounding box of the top cell `layout` in µm², over all layers and hierarchy levels, including enclosed empty space and any marker or boundary layer (KLayout `dbbox()`) | lower | identity, none |
| gain | `av0.av0_lin_worst` | Lowest `av0_lin` (V/V) over TT and the ss, ff, sf and fs corners | higher | identity, none |
| unity_gain_bandwidth | `av0.ugf_worst` | Lowest `ugf` (Hz) over TT and the ss, ff, sf and fs corners | higher | identity, none |
| power | `av0.dut_quiescent_input_power_w` | All-port positive input power at the TT `av0` operating point (W) | lower | identity, none |

All four axes have positive domains and no resolution offset. Gain and unity-gain bandwidth trade off against each other and against the phase-margin gate.

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

Physical qualification and all functional gates form one qualification; if either fails, the reward is 0. A qualified layout earns

`reward = r_area^0.5 × r_gain × r_unity_gain_bandwidth^0.5 × r_power^0.5`

with exact, uncapped ratios to the oracle (c is your value, o the oracle's value from the same job): r = o/c for area and power (lower is better) and r = c/o for gain and unity_gain_bandwidth (higher is better). A finite value at or below 0 on an axis gives r = 0, which makes the reward 0. Neither the ratios nor the reward are capped, so a ratio product above 1 gives a reward above 1. Missing or nonfinite required measurements count as a functional failure. Each ratio is raised to its exponent before the product is taken: 1 for gain; 1/2 for area, power, unity_gain_bandwidth.

## Tools

Magic 8.3.483, netgen 1.5.323, KLayout 0.30.10, ngspice 42 and sky130A at `$PDKPATH=/root/.volare/sky130A`; native tools and PDK are unmodified.

Python 3.10 with numpy, scipy and matplotlib.
