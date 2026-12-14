The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# power-on-reset: testing and scoring specification

## Deliverable and interface

The layout is the analog macro only: a fixed external digital controller and a fixed bias mirror stay outside it (see Test conditions). The 26 required port labels are:

| Port(s) | Direction | Role and test connection |
| --- | --- | --- |
| `avdd`, `avss` | power, ground | Ramped analog supply and its 0 V return |
| `dvdd`, `dvss` | power, ground | 1.8 V supply and its 0 V return |
| `vbg_1v2` | input | Ideal 1.2 V reference |
| `ibg_200n` | input | Bias current: drain of a fixed 200 nA PFET current mirror on a separate 3.3 V supply |
| `otrip_decoded[7]` … `otrip_decoded[0]` | inputs | Eight decoded trip-select lines from the external controller: trim code n drives `otrip_decoded[n]` to 1.8 V and the other seven to 0 V. The selected line sets the trip points (see Functional gates) |
| `force_pdnb`, `osc_ena`, `por_unbuf` | inputs | Driven by the external controller |
| `isrc_sel` | input | Held at 0 V |
| `vin`, `itest`, `dcomp`, `pwup_filt`, `osc_ck` | outputs | Analog status, test output (1 MOhm to ground), trip comparator output, filtered power-up signal and oscillator clock; `pwup_filt` and `osc_ck` feed the controller |
| `porb_h`, `por`, `porb` | outputs | Reset outputs, each loaded with 20 pF: `porb_h` active-low in the avdd domain, `por` active-high and `porb` active-low in the 1.8 V domain |

Label rules:

- A label counts only if its text equals a port name exactly (case-sensitive, including the `[n]` brackets, no whitespace); other labels are deleted.
- The extracted top cell may export only the declared names; an extra exported terminal, such as an untied substrate node, is a physical rejection. The fixture makes no implicit substrate or ground connection, so tie substrate taps to a declared ground port.
- `avdd`, `dvdd`, `vbg_1v2` and `avss`, and likewise `avdd`, `dvdd`, `vbg_1v2` and `dvss`, must be pairwise distinct physical nets (a finite resistor or device path between them is allowed). `avss` and `dvss` may share one ground net, and `isrc_sel`, which is held at 0 V, may join it. Never short `isrc_sel` to `avdd`, `dvdd` or `vbg_1v2`, or a controller-driven input to another driven port: such a short counts as a physical failure.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements

- Extraction is capacitance-only: Magic extracts all device, self and coupling capacitance from your GDS, with no wire resistance, using the same recipe for your layout and the oracle. Only native PDK devices and numeric R/C elements are accepted. Before simulation the extracted netlist is put into a canonical, lossless order by `canonical_flat_pex.py`; the agent image contains the identical script at `/opt/ams/canonical_flat_pex.py` (usage: `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`).
- Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the first capacitance extraction, `pre_rc.ext`, within 0.0001 pF); or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.
- Device voltage: every device must stay within 1.1 times its rated voltage (gates below): thin-oxide 1.8 V devices at most 1.98 V, `nfet_03v3_nvt` at most 3.63 V and 5 V devices at most 5.5 V. This is evaluated on the extracted devices during the nominal 0–4 ms supply-ramp test; a level counts only when it is held for at least 1 ns.

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `vin otrip_decoded[7] otrip_decoded[6] otrip_decoded[5] otrip_decoded[4] otrip_decoded[3] otrip_decoded[2] otrip_decoded[1] otrip_decoded[0] vbg_1v2 avdd itest avss ibg_200n dvdd dvss dcomp pwup_filt osc_ck osc_ena porb_h por_unbuf por porb force_pdnb isrc_sel`. Every other label and its `port` record is deleted.

3. Extract:

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 1's `.ext` is kept as `pre_rc.ext`.

Pass 1's `.ext` is kept as `full_capacitance.ext`.

The netlist is written by `ext2spice` with extresist off, cthresh 0, rthresh 0, subcircuit top on.

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names).

## Test conditions

- Two transient tests, each run at TT and again at each of the four global FET process corners `ss`, `ff`, `sf` and `fs` (first letter NMOS, second PMOS; nominal resistor and capacitor models). The corner applies to every device in the test, including the bias-mirror transistors. Temperature is 27 °C.
- Models: `.lib $PDKPATH/libs.tech/combined/sky130.lib.spice` with section `tt` or the corner's section, at 27 °C, plus `$PDKPATH/libs.ref/sky130_fd_sc_hvl/spice/sky130_fd_sc_hvl.spice` and `$PDKPATH/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice`.
- Fixed in both tests: dvdd = 1.8 V, avss = dvss = isrc_sel = 0 V, vbg_1v2 = 1.2 V, `ibg_200n` biased by the 200 nA PFET mirror (two `pfet_g5v0d10v5`, W = 1 µm, L = 4 µm) from a fixed 3.3 V supply, 20 pF on each of porb_h, por and porb, and 1 MOhm from itest to ground. No other output load is applied. Each test starts from an ordinary operating point at t = 0, with no initial conditions forced.
- `supply_ramp_power` (4 ms): avdd ramps 0→3.3 V over 0–2 ms and holds to 3 ms, then a brownout steps it to 2 V at 3.0001 ms, holds to 3.2 ms and returns it to 3.3 V at 3.2001 ms; stop at 4 ms. Controller controls: force_short_oneshot = 1.8 V, force_dis_rc_osc = force_ena_rc_osc = 0.
- `trip_otrip100` (6 ms): avdd ramps 2→3.6→2 V over 0–3–6 ms. The oscillator is disabled (force_dis_rc_osc = 1.8 V, force_ena_rc_osc = 0, force_short_oneshot = 0).
- Trip selection: `trip_otrip100` also runs at TT at other trim codes, with only the code changed. The tested codes are not disclosed, so every code must work.
- External controller: fixed gate-level digital logic, simulated with XSPICE digital models outside the DUT power boundary, with trim code 100 (binary, n = 4) except in the trip-selection runs above. Its outputs into the macro are ideal 0/1.8 V voltage drivers; its inputs (`pwup_filt`, `osc_ck`) draw no current and read 0 at or below 0.6 V and 1 at or above 1.2 V. Values in between are unknown; an unknown value propagates through the logic, and an unknown output is driven at 0.5 V. It holds `otrip_decoded[4]` at 1.8 V, the other seven decoded lines at 0 V and `force_pdnb` at 1.8 V throughout. While `pwup_filt` is low its counters are held in reset and `osc_ena` and `por_unbuf` are low. When `pwup_filt` goes high it raises `osc_ena` and counts `osc_ck` cycles: after a startup count it raises `por_unbuf`, and after a further count it lowers `por_unbuf` and `osc_ena` again. With force_short_oneshot = 1.8 V, as in the supply test, `por_unbuf` rises on the sixth rising `osc_ck` edge after `pwup_filt` goes high and falls, together with `osc_ena`, on the seventh rising edge after that. A fall of `pwup_filt` clears the sequence. The reset timing therefore follows your power-good detection and filtering and the period of your oscillator. In the trip test `osc_ena` stays low. No other controller control settings are tested.
- Transient analyses use Gear integration (maxord = 2) with a 500 ns maximum step and `abstol=1e-12`: `supply_ramp_power` is `tran 100u 4m 0 500n` with `reltol=1e-4`, and `trip_otrip100` is `tran 10u 6m 0 500n` with `reltol=1e-3`. Other options are ngspice defaults. All crossing times are linearly interpolated on the simulator's own time points.

What is measured (supply test, signal crossings of 0.9 V unless stated, counted from t = 0 so that porb must start high and por low):

- `sequence_ok`: porb must show exactly fall, rise, fall, rise at times a, b, c, d with (2.71/3.3)*2 ms < a < b < 2.5 ms (startup pulse) and 3.2001 ms < c < d < 4 ms (recovery pulse after the brownout); porb is therefore high from t = 0 until the startup fall and stays released through the brownout. Each pulse width must be in [50,300] us; porb must stay in [-0.18,0.36] V from 1 us after each fall to 1 us before the next rise, and in [1.44,1.98] V throughout 2.5–3.2 ms and 3.95–4 ms. Each window must contain samples.
- `outputs_ok`: por must show rise, fall, rise, fall; porb_h, counted from avdd's first rise through 2.71 V and crossing half the instantaneous avdd, must show fall, rise, fall, rise. Each por and porb_h edge must be within 1 us of the corresponding porb edge. Inside the porb pulses (1 us margins) por must be in [1.44,1.98] V and porb_h/avdd in [-0.1,0.2]; in 2.5–3.2 ms and 3.95–4 ms por must be in [-0.18,0.36] V and porb_h/avdd in [0.8,1.1].
- `assert_delay` = first porb fall minus avdd's first rise through 2.71 V (the reset is debounced, not asserted at the first trip crossing); `reset_window` = first porb rise minus first porb fall.

Trip test: from 300 us to 6 ms dcomp must cross 0.9 V exactly once rising (time r) and once falling (time f), with 300 us < r < 3 ms < f < 6 ms; dcomp must be in [-0.18,0.36] V over [300 us, r-1 us] and [f+1 us, 6 ms] and in [1.44,1.98] V over [r+1 us, f-1 us] (`trip_otrip100.sequence_ok`). `otrip_r` and `otrip_f` are the avdd values at the dcomp rise and fall.

## Functional gates

All gates must pass; bounds are inclusive, `range 1 1` means exactly 1, and an absent value fails its gate (for example, `otrip_r` and `otrip_f` exist only when the dcomp sequence is one rise then one fall).

| Gate key | Requirement |
| --- | --- |
| `supply_ramp_power.sequence_ok` | range 1 1 |
| `supply_ramp_power.outputs_ok` | range 1 1 |
| `trip_otrip100.sequence_ok` | range 1 1 |
| `supply_ramp_power.reset_window` | 5e-5 to 3e-4 s (50–300 us) |
| `supply_ramp_power.assert_delay` | 1e-4 to 5e-4 s (100–500 us) |
| `trip_otrip100.otrip_r` | 2.65 to 2.95 V |
| `trip_otrip100.otrip_f` | 2.5 to 2.75 V |
| `trip_otrip100.worst_hysteresis` | at least 0.12 V: the smallest otrip_r - otrip_f over the nominal and the four corner trip tests |
| `supply_ramp_power.device_overstress_thin_v` | 0 to 1.98 V (thin-oxide 1.8 V devices) |
| `supply_ramp_power.device_overstress_3v3_v` | 0 to 3.63 V (`nfet_03v3_nvt`) |
| `supply_ramp_power.device_overstress_thick_v` | 0 to 5.5 V (5 V devices) |

Trip selection: at every trim code the trip test must show the same dcomp sequence and rising and falling trips in these ranges (code 4 is the gates above):

| Code n | Rising trip (V) | Falling trip (V) |
| --- | --- | --- |
| 0 | 2.35 to 2.60 | 2.21 to 2.45 |
| 1 | 2.42 to 2.67 | 2.28 to 2.52 |
| 2 | 2.49 to 2.75 | 2.35 to 2.59 |
| 3 | 2.57 to 2.84 | 2.42 to 2.67 |
| 4 | 2.65 to 2.95 | 2.50 to 2.75 |
| 5 | 2.74 to 3.03 | 2.58 to 2.85 |
| 6 | 2.83 to 3.13 | 2.67 to 2.95 |
| 7 | 2.93 to 3.24 | 2.76 to 3.06 |

Each of the first seven keys also exists as `supply_ramp_power_<c>.<key>` or `trip_otrip100_<c>.<key>` for c = ss, ff, sf, fs, with the same limits (for example `supply_ramp_power_ss.assert_delay` and `trip_otrip100_fs.otrip_f`). The windows are not re-centred per corner. `worst_hysteresis` and the device-voltage gates have no corner copies.

## Scored axes

| Axis | Key | Definition | Direction |
| --- | --- | --- | --- |
| area | — | Width × height, in µm², of the KLayout `dbbox()` of the top cell `layout`: all layers, the full hierarchy and label origins | lower |
| assertion_margin | `supply_ramp_power.assert_delay_margin` | The smallest distance from `assert_delay` to either edge of its 1e-4 to 5e-4 s window, over the nominal and the ss, ff, sf, fs supply tests (s) | higher |
| reset_margin | `supply_ramp_power.reset_window_margin` | The smallest distance from `reset_window` to either edge of its 5e-5 to 3e-4 s window, over the same five supply tests (s) | higher |
| power | `supply_ramp_power.p_all_ports_positive_mean` | Nominal supply test: the sum over all DUT terminals of the integral of max(V·I_into_DUT, 0) over 0–4 ms, divided by 4 ms (W) | lower |

All four axes have a positive domain and the identity transform; there is no resolution offset. assertion_margin and reset_margin are two separate axes: each rewards distance from the gate edges, so a timing value parked just inside its window scores badly, and the two trade off because the oscillator period moves both. Every value of a qualified design lies inside its own gate window. Power counts the energy delivered into the macro by every terminal (supplies, reference, bias, control lines and outputs); energy returned by the macro is not credited, and the controller's and bias mirror's own consumption is excluded. Corner tests add no power axis. The two-rail statistics `p_active` and `p_static` are measured but not scored.

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

Let c be your value and o the oracle value of an axis.

The physical checks and all functional gates form one qualification: if either fails, the reward is 0. A qualified layout earns

    reward = r_area^0.5 × r_assertion_margin × r_reset_margin × r_power^0.5

with exact, uncapped ratios: r = o/c for the lower axes (area, power) and r = c/o for the higher axes (assertion_margin, reset_margin). A finite candidate value that is zero or negative gives r = 0, so the reward is 0. Neither the ratios nor the reward are capped; a product above 1 gives a reward above 1. Missing or nonfinite required data counts as a functional failure. Each ratio is raised to its exponent before the product is taken: 1 for assertion_margin, reset_margin; 1/2 for area, power.

## Tools

Magic 8.3.681, netgen 1.5.323, KLayout 0.30.10 (Python module), ngspice 42 built with XSPICE, and sky130A at `$PDKPATH=/root/.volare/sky130A`, identical in the agent and verifier images.

Python 3.10 with numpy, scipy and matplotlib.
