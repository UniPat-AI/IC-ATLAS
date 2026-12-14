The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# low-dropout-regulator: testing and scoring specification

## Deliverable and interface

Only the GDS is graded; submitted SPICE, scripts or reported measurements are not
inputs.

| Label | Role | Test connection |
| --- | --- | --- |
| `VDD` | supply input | ideal source, 2.3 V in every test except the line-regulation points, where it is 2.2 V and 2.5 V |
| `GND` | ground reference | simulator ground, 0 V |
| `en` | logic-high enable input | ideal source: 2.3 V in the main tests, 1.8 V in one independent operating point; there is no enable-low (shutdown) test |
| `ldo_out` | regulated output | permanent 36 kOhm bleed to ground and an ideal current-sink load; no external output capacitor |

- The labels have exactly these case-sensitive names. Point and box labels are
  accepted; labels with other names are ignored.
- The four ports must be four distinct nets, and the extracted top interface
  must contain exactly these four names. Any other exported terminal is a
  rejection: for example Magic's default substrate name `VSUBS` appears when
  the p-substrate is not tied through taps to a labeled port net.
- There is no external supply impedance and no external output capacitor; any
  output capacitance must be part of the layout.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements

Extraction, for your layout and the oracle alike: one Magic extraction with full
native self and coupling capacitance plus wire resistance from a separate pass
(lumped C plus wire R) serves every test. Before simulation the extracted netlist is put into a
canonical, lossless order by `canonical_flat_pex.py`; the agent image contains
the identical script at `/opt/ams/canonical_flat_pex.py` (usage:
`python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`).

- Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the first capacitance extraction, `pre_rc.ext`, within 0.0001 pF); if the wire-resistance pass changes a device, a device parameter or a port record, or moves a device terminal or a port to another conductor once wire resistors are contracted; or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.

Device voltage rating (a functional gate): every device must
stay within 1.1 × its rated voltage. The stress of a MOSFET is the largest of
|Vgs|, |Vgd| and |Vds|; that of a gate-oxide varactor is the voltage across
it; bulk junctions are not checked. In a transient a level counts only when
it is held for at least 1 ns, so shorter spikes are ignored. The worst value per device class
over the TT startup, load and no-load transients and the en = 1.8 V and two
line-regulation operating points is gated (prefix `regulator_measurements.`); a class the design does not
use reads 0 V. With VDD = 2.3 V, a thin-oxide device must not see the full
supply across any terminal pair.

| Key | Devices (`sky130_fd_pr__` models) | Limit |
| --- | --- | --- |
| `device_overstress_thin_v` | thin-oxide 1.8 V devices: `*_01v8*`, `special_*`, `cap_var_lvt`, `cap_var_hvt` | 0–1.98 V |
| `device_overstress_3v3_v` | `nfet_03v3_nvt` | 0–3.63 V |
| `device_overstress_thick_v` | 5 V devices: `*g5v0d10v5*`, `*05v0_nvt*` | 0–5.5 V |

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `ldo_out VDD GND en`. Every other label and its `port` record is deleted.

3. Extract:

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 1's `.ext` is kept as `pre_rc.ext`.

Then every `node` and `substrate` record of that `.ext` whose name ends in `#` and whose layer is one of `li p poly ndif pdif ndiff pdiff mvndif mvpdif nw pw dnw m1 m2 m3 m4 m5 met1 met2 met3 met4 met5 metal1 metal2 metal3 metal4 metal5 locali xpc npc pc mcon via via2 via3 via4` is re-labelled with its own name, on that same layer, in the one-internal-unit square at the record's coordinate. The recipe waits 1.1 s and then saves `layout_f`, so the saved cell is strictly newer than the previous pass's `.ext` under one-second file timestamps, and extracts again, so the next pass keeps these net names.

Pass 2: Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 2's `.ext` is kept as `full_capacitance.ext`.

Pass 3: Magic's resistance extraction is enabled (`extract do resistance`); no capacitance is extracted (`extract no capacitance`); no coupling capacitance is extracted (`extract no coupling`). `extresist` settings for this pass: tolerance 10; simplify off; mindelay 0.

Pass 3's `.ext` is kept as `resistance_only.ext`.

`full_capacitance.ext` is copied back over `layout_f.ext`, so what follows uses that pass's capacitance.

The netlist is written by `ext2spice` with extresist on, cthresh 0, rthresh 0, subcircuit top on.

The Magic process that writes wire resistors runs under a preloaded fixed-address allocator (`LD_PRELOAD`), because `extresist` orders its nodes by heap address; a plain Magic run can differ slightly from it and from run to run.

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names).

## Test conditions

- Every test runs at 27 °C. Models: `$PDKPATH/libs.tech/combined/sky130.lib.spice`,
  section `tt` for every test except the corner load tests. Simulator:
  ngspice 42 with Gear integration (order 2), `reltol=1e-3` and `abstol=1e-12`. The fresh DC/AC deck and the en = 1.8 V and line-regulation operating points also set `.option rshunt=1e15` (a 1e15 Ohm
  resistor from every node to ground) and `keepopinfo`. Other options are ngspice defaults.
- Fixture: the ideal `VDD` and `en` sources, the 36 kOhm bleed from `ldo_out`
  to ground (connected in every test; "no-load" means zero external current)
  and the ideal load current source. Each port has an ideal 0 V ammeter;
  currents are positive into the DUT.
- Startup: `VDD` and `en` ramp together from 0 to 2.3 V during 0–10 us, from
  all nodes at 0 V (UIC), simulated to 100 us (`tran 100n 100u 0 50n uic`: 100 ns
  output step, 50 ns maximum step). The output must have settled
  over 95–100 us. The design's own startup endpoint initializes the later
  tests; no oracle state is used.
- Fresh DC and AC: an ordinary DC operating point at VDD = en = 2.3 V with no
  external load, initialized from the design's own startup endpoint, with the
  transient-OP fallback disabled; its output must agree with the startup
  endpoint. The AC analysis applies 1 V AC on `VDD` (none on `en`) from 1 Hz to
  1 GHz at 10 points per decade, so |v(ldo_out)| is the supply feedthrough
  |vout/vdd| in V/V. This is a small-signal test about the DC operating point.
- Load and no-load: two 50 us transients (`tran 50n 50u 0 50n uic`: 50 ns output
  and maximum step) at VDD = en = 2.3 V, both started from the startup endpoint. The load sinks 0 A until 10 us, ramps linearly to
  0.1 A (100 mA) at 30 us and holds it to 50 us; the no-load run keeps 0 A.
  The output mean, minimum, maximum and peak-to-peak are taken over 45–50 us.
- Enable at 1.8 V: an independent ordinary operating point at VDD = 2.3 V,
  en = 1.8 V and no external load, initialized from the startup endpoint. Its
  output, enable current and the scored power are measured here.
- Line regulation: two further independent ordinary operating points with no
  external load, initialized from the startup endpoint, at VDD = en = 2.2 V and
  at VDD = en = 2.5 V. The output must hold its no-load window at both, so the
  regulated level may not follow the supply.
- Process corners: the load/no-load test is repeated with library sections
  `ff`, `sf`, `fs` and `ss` (the global FET corners, first letter NMOS, second
  PMOS: slow/fast; resistor and capacitor models nominal), applied to every
  device and started from the design's own TT startup endpoint. The corner runs
  measure only the output windows and their load regulation; startup, AC,
  en = 1.8 V, enable current and power are not repeated at the corners.
- Enable loading: the absolute `en` current must be at most 10 uA at every
  saved sample of the startup 95–100 us tail and of both 45–50 us tails, and at
  the en = 1.8 V operating point.
- No overshoot or undershoot requirement applies outside these windows; the
  tail gates reject drift, ringing and oscillation.

## Functional gates

All bounds are inclusive and every value must be finite; a completed finite
violation is a functional failure. Prefix `regulator_measurements.`:

| Key | Requirement |
| --- | --- |
| `startup_settled` | 1: startup output peak-to-peak <= 0.001 V over 95–100 us |
| `output_bias_consistent` | 1: fresh DC output within 0.001 V of the startup endpoint |
| `vout_noload` | no-load mean within 1.775–1.81 V |
| `vout_noload_min`, `vout_noload_max` | each within 1.775–1.81 V over 45–50 us |
| `vout_noload_pp` | within 0–0.001 V over 45–50 us |
| `vout_100ma` | 100 mA mean within 1.74–1.9 V |
| `vout_100ma_min`, `vout_100ma_max` | each within 1.74–1.9 V over 45–50 us |
| `vout_100ma_pp` | within 0–0.001 V over 45–50 us |
| `load_regulation` | within 0–0.05 ohm: at most 5 mV of droop at 100 mA, worst over the five load tests, i.e. the same quantity the load_regulation axis scores |
| `vout_en18` | within 1.775–1.81 V at the en = 1.8 V operating point |
| `vout_line_lo`, `vout_line_hi` | each within 1.775–1.81 V at the VDD = en = 2.2 V and 2.5 V operating points |
| `enable_loading_ok` | 1: absolute `en` current <= 10 uA as stated under Test conditions |
| `device_overstress_thin_v`, `device_overstress_3v3_v`, `device_overstress_thick_v` | within 0–1.98 V, 0–3.63 V and 0–5.5 V (see Physical requirements) |

The 1.74–1.9 V window on the 100 mA keys bounds the output level, not the regulation: on its own it would admit 70 mV of droop. `load_regulation` is gated separately at 0.05 ohm so that a layout cannot buy area by starving the supply network.

The eight output-window keys `vout_noload`, `vout_noload_min`,
`vout_noload_max`, `vout_noload_pp`, `vout_100ma`, `vout_100ma_min`,
`vout_100ma_max` and `vout_100ma_pp` also exist as
`regulator_measurements_<c>.<key>` (for example
`regulator_measurements_ff.vout_noload`) for each corner c = `ff`, `sf`, `fs`
and `ss`, with the same limits; the windows are not re-centred per corner.
`startup_settled`, `output_bias_consistent`, `vout_en18`, `vout_line_lo`,
`vout_line_hi`, `enable_loading_ok` and the device-voltage keys have no
corner copy. The 1 mV (0.001 V)
peak-to-peak limit is a settling limit, the same as the startup check: a regulating output
that has settled varies far less over these 5 us tails.

## Scored axes

| Axis | Key | Definition | Better | Domain |
| --- | --- | --- | --- | --- |
| area | (layout) | width × height of the top cell's bounding box, KLayout `Cell.dbbox()` over all layers, um² | lower | positive |
| supply_feedthrough | `regulator_measurements.psrr_band_max_lin` | worst (largest) supply feedthrough \|vout/vdd\| over the 31 AC samples from 1 kHz to 1 MHz inclusive (TT, VDD = en = 2.3 V, no external load), V/V | lower | positive |
| load_regulation | `regulator_measurements.load_regulation` | worst over the five load tests (nominal TT and the `ff`, `sf`, `fs`, `ss` corners) of \|vout_noload − vout_100ma\| / 0.1 A from the 45–50 us means, ohm; a rise under load counts like a drop | lower | nonnegative (zero is valid) |
| power | `regulator_measurements.p_bias_en18_net` | signed net DUT input power summed over the four ports with no external load (VDD = 2.3 V), taken as the larger of the en = 1.8 V operating point and the en = VDD no-load steady state, with the power delivered to the bleed subtracted by the output-port term, W | lower | positive |

All four axes use the identity transform. The worst sample of the band is
scored, so a transfer null at one frequency does not improve supply
feedthrough. Power is the static net consumption of the regulator, not the
100 mA load's delivered power or an efficiency.

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

c is the design's value of an axis and o is the oracle's value, measured in
the same grading job with the same extraction and simulations. Missing or
nonfinite required data counts as a functional failure.

The physical checks and all functional gates form one qualification; if either
fails, the reward is 0. A qualified layout earns

    reward = r_area × r_supply_feedthrough × r_load_regulation × r_power

with exact, uncapped ratios: r = o / c for area, supply_feedthrough and power,
and r_load_regulation = (o + 0.001) / (c + 0.001) with o and c in ohm (the
fixed offset 0.001 ohm is 0.1 mV at 100 mA). A finite value outside the axis
domain (c <= 0 on a positive axis, c < 0 on load_regulation) gives r = 0 and so
a reward of 0. Neither the ratios nor the reward are capped: a product above
1 gives a reward above 1.

## Tools

Magic 8.3.681, netgen 1.5.323, KLayout 0.30.10 and ngspice 42, with sky130A at
`$PDKPATH=/root/.volare/sky130A` (Magic rc file
`$PDKPATH/libs.tech/magic/sky130A.magicrc`). Use the pinned tools and PDK
unmodified.

Python 3.10 with numpy, scipy and matplotlib.
