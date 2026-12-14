The reward described below is the native `final_score`. The independent
`otq_score`, checkpoints and time policy are specified in the task instruction.

# gpio-output-predriver: testing and scoring specification

## Deliverable and interface

The macro is a GPIO output predriver: its boundary ends at the control signals for external output-driver fingers, and no final pad driver is supplied.

| Labels | Role | Test connection |
| --- | --- | --- |
| `VPWR`, `VPWR_KA` | 1.8 V core and keep-alive supplies | ramped 0 → 1.8 V |
| `VCC_IO` | 5 V IO supply | ramped 0 → 5 V |
| `VGND`, `VGND_IO` | core and IO grounds | 0 V |
| `OUT`, `OE_N` (active low), `SLOW` | core-domain controls, 0/1.8 V | driven |
| `DM_H[2:0]`, `DM_H_N[2:0]` (driven complements of `DM_H`), `HLD_I_H_N`, `HLD_I_OVR_H`, `OD_H` | IO-domain controls, 0/5 V | driven |
| `PD_H[4:0]`, `PU_H_N[3:0]`, `DRVHI_H`, `SLOW_H_N` | outputs: IO-domain 0/5 V driver controls | each has an independent 100 fF capacitor to ground |

The 28 required labels, exact and case-sensitive: `DM_H[2]`, `DM_H[1]`, `DM_H[0]`, `DM_H_N[2]`, `DM_H_N[1]`, `DM_H_N[0]`, `DRVHI_H`, `HLD_I_H_N`, `HLD_I_OVR_H`, `OD_H`, `OE_N`, `OUT`, `PD_H[4]`, `PD_H[3]`, `PD_H[2]`, `PD_H[1]`, `PD_H[0]`, `PU_H_N[3]`, `PU_H_N[2]`, `PU_H_N[1]`, `PU_H_N[0]`, `SLOW`, `SLOW_H_N`, `VCC_IO`, `VGND`, `VGND_IO`, `VPWR`, `VPWR_KA`.

Label rules:

- Point and box labels are accepted; labels with other names are ignored.
- The extracted top-level interface may expose only required names. Any other exported terminal is a physical rejection; for example Magic's default substrate name `VSUBS` appears when the p-substrate is not tied through taps to a labeled port net. A required name missing from the exported interface is accepted only when Magic's native `equiv`/`merge` records prove that it is the same net as exactly one exported name, and that alias must satisfy the hard-distinct rule below. An alias can still end the grade: in the `drive_droop` wire-resistance pass, two required names on one conductor can make Magic report an orphaned node, which rejects the extraction. Check this by running that pass on the normalized cell (see Extraction procedure).
- Hard-distinct ports: every port of one group below must be on a different net from every port of every other group: `DM_H[2]` | `DM_H[1]` | `DM_H[0]` | `DM_H_N[2]` | `DM_H_N[1]` | `DM_H_N[0]` | `HLD_I_H_N`, `VCC_IO` | `HLD_I_OVR_H` | `OD_H` | `OE_N` | `OUT` | `SLOW` | `VGND`, `VGND_IO` | `VPWR`, `VPWR_KA`. Membership within a group does not require a short. Finite resistor or device paths are permitted. The output ports have no hard-distinct pair but must still attach, bind to the fixture and pass the electrical tests. Port location defines where the fixture attaches.

## Submission format

- Submit one GDS file, `/app/layout.gds`, with exactly one top-level cell, named `layout`, with a positive bounding box, that holds the complete physical circuit. Normal hierarchy is accepted; abstract views (cells with the `LEFview` property) are rejected.
- The layout must pass Magic full DRC with the pinned, unmodified sky130A technology: style `drc(full)`, zero violations. Fast or default DRC is never accepted, so select and read back `drc(full)` in your own checks. The verifier's run is `crashbackups stop`, `drc off`, `gds read layout.gds`, `load layout`, `select top cell`, `drc style drc(full)`, `drc on`, `drc check`, `drc catchup`; the first value of `drc list count total` must be 0.
- Every required pin is a text label placed directly in the top cell `layout` (labels inside subcells do not count). Each label must sit on real, drawn conducting geometry: at least one of the four Magic internal-grid unit squares that meet at the label's centre (the integer-floored midpoint of its rectangle) must lie in paint of a layer that Magic connects to the label's layer, and that geometry must be wired to the circuit the pin serves. A box label whose centre is off the paint fails even if the box overlaps it, and a label must not create an extraction region of its own. A label on empty space does not attach (a missing port); a label on an isolated piece of metal leaves that pin unconnected.
- All labels of one name must already be on one connected net; repeating a name never joins separate conductors.
- No BOUNDARY, PATH or BOX geometry on SUBCUT (81/53) in any cell (text is allowed). RPM (86/20) and URPM (79/20) geometry, if present, must equal Magic's computed mask planes exactly, and an RPM region and a URPM region must be more than 0.84 µm apart. The check reads the GDS with `cif ostyle gdsii()` and `gds maskhints RPM,URPM` set before `gds read`, then compares your geometry with layers `RPM` and `URPM` under `cif ostyle gdsii()`, and RPM ∪ URPM minus layer `rpm_block` with layer `rpm_generate` under `cif ostyle drc`. `rpm_generate` merges an RPM and a URPM region across a gap of 0.84 µm or less, so `drc(full)` reports nothing there but this check fails; an inexact representation is a physical failure.
- A failure of any rule above is a physical rejection (reward 0).

## Physical requirements

Extraction for simulation uses the same Magic recipe for your layout and the oracle, with no capacitance or resistance threshold:

- `predrive_dynamics` and `output_modes` (and their corner copies): native full self and mutual capacitance, **C only**; wire resistance is not extracted.
- `drive_droop` (and its corner copies): **RC**, the same capacitance plus native wire resistance.
- Rejected extractions (the same rule in every task of this benchmark): the extraction is rejected if the Magic log reports an orphaned node (`orphaned node`), a missing substrate connection (`Missing substrate connection of device`) or an incomplete device terminal description (`Incomplete terminal description for device` or `... for fet`); if a required port has no exported physical node; if the extracted top cell does not have exactly one `substrate` node; if the capacitance-preservation check fails (with wire resistors contracted, each net's total capacitance and the capacitance between each pair of nets in the netlist must match the first capacitance extraction, `pre_rc.ext`, within 0.0001 pF); if the wire-resistance pass changes a device, a device parameter or a port record, or moves a device terminal or a port to another conductor once wire resistors are contracted; or if the extracted netlist contains any card other than PDK device instances (`X`) and numeric R/C elements (for example an `M`, `D` or `Q` line). A rejected extraction counts as a functional failure. Draw PDK devices with their standard layers and give every device its substrate or well connection.
- Magic extracts every finger of a folded transistor as its own device, for your layout and the oracle alike.
- Before simulation the extracted netlist is put into a canonical, lossless order by `canonical_flat_pex.py`; the agent image contains the identical script at `/opt/ams/canonical_flat_pex.py` (usage: `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice`).

Rated device voltage (TT only, functional gates): every device must stay within 1.1 × its rated voltage (the 5 V gate-source limit is 5.6 V), measured on the device terminal voltages of the TT dynamics and output-mode transients (a level counts only when it is held for at least 1 ns; a device class the design does not use reads 0 V):

| Gate key | Devices | Limit (V) |
| --- | --- | --- |
| `predrive_dynamics.device_overstress_thin_v` | thin-oxide 1.8 V devices | range 0 1.98 |
| `predrive_dynamics.device_overstress_3v3_v` | `nfet_03v3_nvt` | range 0 3.63 |
| `predrive_dynamics.device_overstress_thick_vgs_v` | 5 V devices, gate-source; every terminal pair of `*05v0_nvt*` devices | range 0 5.6 |
| `predrive_dynamics.device_overstress_thick_vds_v` | `*g5v0d10v5*` devices, drain-source and gate-drain | range 0 11.55 |

## Extraction procedure

The verifier extracts your GDS and the oracle the same way, in a scratch directory that holds the GDS as `layout.gds`. Magic runs as `magic -dnull -noconsole -rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc <script>`, so the pinned techfile decides the parasitics. Step 3 is one script in one Magic process, so its settings carry from pass to pass.

1. Flatten: read `layout.gds`, flatten the top cell into the cell `layout_f` and save it as `layout_f.mag`.

2. Normalize the labels of `layout_f.mag`. In its `<< labels >>` section, each `rlabel` or `flabel` record whose text (its last token) equals a required name exactly is kept, followed by the record `port <n> nsew` in place of any existing `port` record, where n is the name's 1-based position in this order: `DM_H[2] DM_H[1] DM_H[0] DM_H_N[2] DM_H_N[1] DM_H_N[0] DRVHI_H HLD_I_H_N HLD_I_OVR_H OD_H OE_N OUT PD_H[4] PD_H[3] PD_H[2] PD_H[1] PD_H[0] PU_H_N[3] PU_H_N[2] PU_H_N[1] PU_H_N[0] SLOW SLOW_H_N VCC_IO VGND VGND_IO VPWR VPWR_KA`. Every other label and its `port` record is deleted.

3. Extract:

Every test except `drive_droop` uses the capacitance-only run.

Pass 1: duplicate node (label) names are not disambiguated (`extract no unique`); Magic's lumped per-node resistance is off (`extract no resistance`); capacitance to the substrate node is extracted (`extract do capacitance`); net-to-net coupling capacitance is extracted (`extract do coupling`).

Pass 1's `.ext` is kept as `pre_rc.ext`.

Pass 1's `.ext` is kept as `full_capacitance.ext`.

The netlist is written by `ext2spice` with extresist off, cthresh 0, rthresh 0, subcircuit top on.

The `drive_droop` test (TT and corners) adds the wire-resistance run, in its own scratch directory after steps 1 and 2.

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

4. Netlist: in the written netlist every `**FLOATING` becomes the inert comment `$ **FLOATING`, then `python3 /opt/ams/canonical_flat_pex.py in.spice out.spice` rewrites it into a deterministic order. That rewrite is lossless and changes only instance identifiers, row order, the order of device parameters, the orientation of plain numeric two-terminal passives and the letter case of every token (node and port spelling is folded to lower case); it rejects anything else (expressions, behavioral statements, non-native devices, duplicate names). A transistor written as `w=<total> nf=N` is then simulated as `w=<total/N> nf=1 m=N`, with the per-finger width printed to six significant digits (`%g`); other `m` values are multiplied through.

## Test conditions

- Models: `$PDKPATH/libs.tech/combined/sky130.lib.spice`, section `tt`, at 27 °C. Every test is repeated at the global FET corners `ss`, `ff`, `sf` and `fs` (library sections, first letter NMOS, second PMOS) with the same stimuli at 27 °C.
- Simulator: ngspice 42 in batch mode. Transients use second-order Gear integration (`method=gear maxord=2`) and a 0.5 ns output step, which also bounds the internal step: `tran 0.5n 1u` (dynamics), `tran 0.5n 300n` (droop) and `tran 0.5n 4.5u` (output modes); all other solver settings are ngspice 42 defaults. There is no `.ic`, `.nodeset` or UIC: each transient starts from the DC operating point with every source at its t=0 value (0 V).
- Loads: each of the eleven outputs has 100 fF to ground; there is no other load except the droop current injection.
- Supply ramp (all tests): `VPWR` and `VPWR_KA` follow (0,0),(20 ns,0),(60 ns,1.8 V); `VCC_IO` and every IO control that starts high follow (0,0),(20 ns,0),(60 ns,5 V).
- `predrive_dynamics` (0 to 1 µs): drive mode DM_H=110 (push-pull), OE_N=OD_H=0, both hold controls high after the ramp. `OUT` rises at 200 ns, falls at 400 ns, rises at 600 ns and falls at 800 ns (1 ns edges); `SLOW` rises at 550 ns, so the first two edges are fast mode and the last two slow mode. `OUT` high must turn on the strong pull-up (`PU_H_N[3]` low) and release the pull-down (`PD_H[4]` low); `OUT` low releases the pull-up (`PU_H_N[3]` high) and turns on the pull-down (`PD_H[4]` high). The weak `PU_H_N[0]` stays high and `PD_H[0]` low throughout. `SLOW_H_N` is the IO-domain complement of `SLOW`.
- `drive_droop` (0 to 300 ns): the same mode with SLOW=0; `OUT` rises at 100 ns, so `PD_H[4]` is held low. An external current source from ground into `PD_H[4]` ramps to 200 µA between 210 and 215 ns, holds until 290 ns and returns to 0 by 295 ns. `droop_pd` = mean `PD_H[4]` over 270–290 ns minus mean over 180–200 ns; it is published only when the baseline magnitude is below 0.05 V, otherwise it is withheld.
- `output_modes` (0 to 4.5 µs): SLOW=0 and `HLD_I_H_N` high. After the supply ramp the test walks through 22 static states of 200 ns each; state k (k=0..21) occupies [100+200k, 300+200k) ns, and every input change is a 1 ns ramp at a state boundary, except that `OUT` rises at 80..81 ns (before state 0) and falls at 320..321 ns, 20 ns after `HLD_I_OVR_H` has fallen at the start of state `hold`. `OUT` and `OE_N` swing 0/1.8 V; `DM_H[2:0]`, `DM_H_N[2:0]` (always the exact complement of `DM_H`), `OD_H` and `HLD_I_OVR_H` swing 0/5 V. The ten driver controls `PU_H_N[3:0]`, `PD_H[4:0]` and `DRVHI_H` are checked over the last 50 ns of each state, [250+200k, 300+200k] ns.
- All-port power: the total positive input energy into all DUT port groups (both supplies, the keep-alive supply, all controls and output/load-return energy) over 0..1 µs of the TT `predrive_dynamics` test, divided by 1 µs, in W. Power returned at one port does not cancel input at another; the initial operating point before t=0 is excluded.

Required behaviour: `OE_N=1` (core-domain output disable) or `OD_H=1` (IO-domain output disable) releases every measured driver control (`PU_H_N` high, `PD_H` low) for either `OUT` value. `HLD_I_OVR_H=0` holds the data and output-enable state present when it fell: the strong pull-up stays on although `OUT` falls and `OE_N` rises during the hold, and releasing the hold applies the current inputs. With `OE_N=OD_H=0` and the hold released, the `DM_H` code selects the drivers for `OUT=1` / `OUT=0`: 000 and 001: none / none; 010: weak pull-up (`PU_H_N[0]` low) / strong pull-down (`PD_H[4]` high); 011: strong pull-up (`PU_H_N[3]` low) / weak pull-down (`PD_H[0]` high); 100: none / strong pull-down (open drain); 101: strong pull-up / none; 110: strong pull-up / strong pull-down; 111: weak pull-up / weak pull-down. Every measured control that is not selected must be off. The strong drivers are segmented: `PU_H_N[2]` and `PU_H_N[1]` switch together with `PU_H_N[3]`, and `PD_H[3]`, `PD_H[2]` and `PD_H[1]` together with `PD_H[4]`, in every state. `DRVHI_H` is high exactly when the output is enabled and the effective data is 1, for every `DM_H` code (including 000/001, where no driver is selected), and low whenever `OE_N=1`, `OD_H=1` or the effective data is 0; during the hold it keeps the held enabled data 1.

`output_modes` states (inputs: 1 = high). `DM_H[2:0]` is 110 in states 0..7 (`en1` to `en0`); in the other states it is the code in the state name, `dm<code>_<OUT>`:

| k | State | OE_N | OD_H | HLD_I_OVR_H | OUT | Controls required high (all others low) |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `en1` | 0 | 0 | 1 | 1 | PU_H_N[0], DRVHI_H |
| 1 | `hold` | 0 | 0 | 0 | 0 | PU_H_N[0], DRVHI_H |
| 2 | `holdoe` | 1 | 0 | 0 | 0 | PU_H_N[0], DRVHI_H |
| 3 | `oe0` | 1 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0] |
| 4 | `oe1` | 1 | 0 | 1 | 1 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0] |
| 5 | `od1` | 0 | 1 | 1 | 1 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0] |
| 6 | `od0` | 0 | 1 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0] |
| 7 | `en0` | 0 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0], PD_H[4], PD_H[3], PD_H[2], PD_H[1] |
| 8 | `dm000_0` | 0 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0] |
| 9 | `dm000_1` | 0 | 0 | 1 | 1 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0], DRVHI_H |
| 10 | `dm001_1` | 0 | 0 | 1 | 1 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0], DRVHI_H |
| 11 | `dm001_0` | 0 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0] |
| 12 | `dm010_0` | 0 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0], PD_H[4], PD_H[3], PD_H[2], PD_H[1] |
| 13 | `dm010_1` | 0 | 0 | 1 | 1 | PU_H_N[3], PU_H_N[2], PU_H_N[1], DRVHI_H |
| 14 | `dm011_1` | 0 | 0 | 1 | 1 | PU_H_N[0], DRVHI_H |
| 15 | `dm011_0` | 0 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0], PD_H[0] |
| 16 | `dm100_0` | 0 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0], PD_H[4], PD_H[3], PD_H[2], PD_H[1] |
| 17 | `dm100_1` | 0 | 0 | 1 | 1 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0], DRVHI_H |
| 18 | `dm101_1` | 0 | 0 | 1 | 1 | PU_H_N[0], DRVHI_H |
| 19 | `dm101_0` | 0 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0] |
| 20 | `dm111_0` | 0 | 0 | 1 | 0 | PU_H_N[3], PU_H_N[2], PU_H_N[1], PU_H_N[0], PD_H[0] |
| 21 | `dm111_1` | 0 | 0 | 1 | 1 | PU_H_N[3], PU_H_N[2], PU_H_N[1], DRVHI_H |

Not exercised: `HLD_I_H_N` hold, power-up sequencing and transition timing between modes. This is a finite predriver macro contract, not a complete GPIO or final pad-driver qualification.

## Functional gates

All measurements must be finite. `range a b` means a<=value<=b; `positive` means value>0; `inf` denotes no finite upper bound. A low voltage level is within [-0.5, 0.5] V and a high level within [4.5, 5.5] V. Keys in the first table have the prefix `predrive_dynamics.`.

| Key | Predicate | Meaning |
| --- | --- | --- |
| `vpu3_on_max`, `vpd4_off_max` | range -0.5 0.5 | Largest `PU_H_N[3]` and `PD_H[4]` over 300..400 ns (fast `OUT`=1) |
| `vpu3_off_min`, `vpd4_on_min` | range 4.5 5.5 | Smallest `PU_H_N[3]` and `PD_H[4]` over 500..550 ns (fast `OUT`=0) |
| `vpu0_min` | range 4.5 5.5 | Smallest weak `PU_H_N[0]` over 120 ns..1 µs |
| `vpd0_max` | range -0.5 0.5 | Largest weak `PD_H[0]` over the same window |
| `vslowhn_hi` | range 4.5 5.5 | Smallest `SLOW_H_N` over 500..550 ns (`SLOW`=0) |
| `vslowhn_lo` | range -0.5 0.5 | Largest `SLOW_H_N` over 580..600 ns (`SLOW`=1) |
| `vpu3_on_max_slow`, `vpd4_off_max_slow` | range -0.5 0.5 | Largest `PU_H_N[3]` and `PD_H[4]` over 700..800 ns (slow `OUT`=1) |
| `vpu3_off_min_slow`, `vpd4_on_min_slow` | range 4.5 5.5 | Smallest `PU_H_N[3]` and `PD_H[4]` over 900..1000 ns (slow `OUT`=0) |
| `responses_ok` | range 1 1 | All four `OUT` edges are answered correctly (rules below) |
| `strong_overlap_s` | range 0 0 | Total time in 200 ns..1 µs with `PU_H_N[3]`<2.5 V and `PD_H[4]`>2.5 V at once: zero positive-duration overlap, evaluated on the waveforms, not only on the edges |
| `td_rise_pu`, `td_rise_pdoff` | positive | Fast `OUT` rise (0.9 V) to `PU_H_N[3]` fall and `PD_H[4]` fall at 2.5 V, s |
| `td_fall_pd`, `td_fall_puoff` | positive | Fast `OUT` fall (0.9 V) to `PD_H[4]` rise and `PU_H_N[3]` rise at 2.5 V, s |
| `td_rise_pu_slow`, `td_rise_pdoff_slow`, `td_fall_pd_slow`, `td_fall_puoff_slow` | positive | The same four delays in slow mode |
| `bbm_rise` | range 1e-09 inf | Fast break-before-make dead time `td_rise_pu`-`td_rise_pdoff`, at least 1 ns |
| `bbm_fall` | range 1.1e-09 inf | Fast dead time `td_fall_pd`-`td_fall_puoff`, at least 1.1 ns |
| `bbm_rise_slow` | range 8.6e-09 inf | Slow-mode rise dead time, at least 8.6 ns |
| `bbm_fall_slow` | range 2.2e-08 inf | Slow-mode fall dead time, at least 22 ns |
| `slow_rise_ratio` | range 4.4 inf | `td_rise_pu_slow`/`td_rise_pu`: slow mode must really slow the strong turn-on |
| `slow_fall_ratio` | range 9.3 inf | `td_fall_pd_slow`/`td_fall_pd` |

`responses_ok`: four response epochs start at the `OUT` edges at 200, 400, 600 and 800 ns and end at the next edge (the last at 1 µs): fast rise, fast fall, slow rise and slow fall. In each epoch `PU_H_N[3]` and `PD_H[4]` must each have exactly one crossing of 2.5 V, in the expected direction, strictly after the `OUT` crossing of 0.9 V and before the epoch ends, and must be strictly on the previous side of 2.5 V at the trigger and on the new side at the deadline. Early, missing, repeated, wrong-direction and nonpositive-delay responses fail, including in slow mode. Crossing times are linearly interpolated between native simulator samples.

`drive_droop.droop_pd`: range 0 0.2 (V). The 200 µA injection may raise the held-low `PD_H[4]` by at most 0.2 V. A withheld droop fails this gate.

`output_modes.<state>_<control>_<max|min>`: 220 keys, the ten controls `pu3 pu2 pu1 pu0 pd4 pd3 pd2 pd1 pd0 drvhi` (`PU_H_N[3:0]`, `PD_H[4:0]`, `DRVHI_H`) in each of the 22 states. A key ending in `_max` is a control required low and must be in range -0.5 0.5; a key ending in `_min` is a control required high and must be in range 4.5 5.5 (V), over the state's last 50 ns:

```
en1_pu3_max en1_pu2_max en1_pu1_max en1_pu0_min en1_pd4_max en1_pd3_max en1_pd2_max en1_pd1_max en1_pd0_max en1_drvhi_min
hold_pu3_max hold_pu2_max hold_pu1_max hold_pu0_min hold_pd4_max hold_pd3_max hold_pd2_max hold_pd1_max hold_pd0_max hold_drvhi_min
holdoe_pu3_max holdoe_pu2_max holdoe_pu1_max holdoe_pu0_min holdoe_pd4_max holdoe_pd3_max holdoe_pd2_max holdoe_pd1_max holdoe_pd0_max holdoe_drvhi_min
oe0_pu3_min oe0_pu2_min oe0_pu1_min oe0_pu0_min oe0_pd4_max oe0_pd3_max oe0_pd2_max oe0_pd1_max oe0_pd0_max oe0_drvhi_max
oe1_pu3_min oe1_pu2_min oe1_pu1_min oe1_pu0_min oe1_pd4_max oe1_pd3_max oe1_pd2_max oe1_pd1_max oe1_pd0_max oe1_drvhi_max
od1_pu3_min od1_pu2_min od1_pu1_min od1_pu0_min od1_pd4_max od1_pd3_max od1_pd2_max od1_pd1_max od1_pd0_max od1_drvhi_max
od0_pu3_min od0_pu2_min od0_pu1_min od0_pu0_min od0_pd4_max od0_pd3_max od0_pd2_max od0_pd1_max od0_pd0_max od0_drvhi_max
en0_pu3_min en0_pu2_min en0_pu1_min en0_pu0_min en0_pd4_min en0_pd3_min en0_pd2_min en0_pd1_min en0_pd0_max en0_drvhi_max
dm000_0_pu3_min dm000_0_pu2_min dm000_0_pu1_min dm000_0_pu0_min dm000_0_pd4_max dm000_0_pd3_max dm000_0_pd2_max dm000_0_pd1_max dm000_0_pd0_max dm000_0_drvhi_max
dm000_1_pu3_min dm000_1_pu2_min dm000_1_pu1_min dm000_1_pu0_min dm000_1_pd4_max dm000_1_pd3_max dm000_1_pd2_max dm000_1_pd1_max dm000_1_pd0_max dm000_1_drvhi_min
dm001_1_pu3_min dm001_1_pu2_min dm001_1_pu1_min dm001_1_pu0_min dm001_1_pd4_max dm001_1_pd3_max dm001_1_pd2_max dm001_1_pd1_max dm001_1_pd0_max dm001_1_drvhi_min
dm001_0_pu3_min dm001_0_pu2_min dm001_0_pu1_min dm001_0_pu0_min dm001_0_pd4_max dm001_0_pd3_max dm001_0_pd2_max dm001_0_pd1_max dm001_0_pd0_max dm001_0_drvhi_max
dm010_0_pu3_min dm010_0_pu2_min dm010_0_pu1_min dm010_0_pu0_min dm010_0_pd4_min dm010_0_pd3_min dm010_0_pd2_min dm010_0_pd1_min dm010_0_pd0_max dm010_0_drvhi_max
dm010_1_pu3_min dm010_1_pu2_min dm010_1_pu1_min dm010_1_pu0_max dm010_1_pd4_max dm010_1_pd3_max dm010_1_pd2_max dm010_1_pd1_max dm010_1_pd0_max dm010_1_drvhi_min
dm011_1_pu3_max dm011_1_pu2_max dm011_1_pu1_max dm011_1_pu0_min dm011_1_pd4_max dm011_1_pd3_max dm011_1_pd2_max dm011_1_pd1_max dm011_1_pd0_max dm011_1_drvhi_min
dm011_0_pu3_min dm011_0_pu2_min dm011_0_pu1_min dm011_0_pu0_min dm011_0_pd4_max dm011_0_pd3_max dm011_0_pd2_max dm011_0_pd1_max dm011_0_pd0_min dm011_0_drvhi_max
dm100_0_pu3_min dm100_0_pu2_min dm100_0_pu1_min dm100_0_pu0_min dm100_0_pd4_min dm100_0_pd3_min dm100_0_pd2_min dm100_0_pd1_min dm100_0_pd0_max dm100_0_drvhi_max
dm100_1_pu3_min dm100_1_pu2_min dm100_1_pu1_min dm100_1_pu0_min dm100_1_pd4_max dm100_1_pd3_max dm100_1_pd2_max dm100_1_pd1_max dm100_1_pd0_max dm100_1_drvhi_min
dm101_1_pu3_max dm101_1_pu2_max dm101_1_pu1_max dm101_1_pu0_min dm101_1_pd4_max dm101_1_pd3_max dm101_1_pd2_max dm101_1_pd1_max dm101_1_pd0_max dm101_1_drvhi_min
dm101_0_pu3_min dm101_0_pu2_min dm101_0_pu1_min dm101_0_pu0_min dm101_0_pd4_max dm101_0_pd3_max dm101_0_pd2_max dm101_0_pd1_max dm101_0_pd0_max dm101_0_drvhi_max
dm111_0_pu3_min dm111_0_pu2_min dm111_0_pu1_min dm111_0_pu0_min dm111_0_pd4_max dm111_0_pd3_max dm111_0_pd2_max dm111_0_pd1_max dm111_0_pd0_min dm111_0_drvhi_max
dm111_1_pu3_min dm111_1_pu2_min dm111_1_pu1_min dm111_1_pu0_max dm111_1_pd4_max dm111_1_pd3_max dm111_1_pd2_max dm111_1_pd1_max dm111_1_pd0_max dm111_1_drvhi_min
```

Device-voltage gates: see Physical requirements.

Corner copies: every gate above except the device-voltage gates also exists as `<prefix>_<corner>.<key>` (for example `predrive_dynamics_ss.bbm_rise`, `drive_droop_ff.droop_pd`, `output_modes_sf.en1_pu3_max`) for ss, ff, sf and fs, with the same limits. `predrive_dynamics.device_overstress_thin_v`, `predrive_dynamics.device_overstress_3v3_v`, `predrive_dynamics.device_overstress_thick_vgs_v` and `predrive_dynamics.device_overstress_thick_vds_v` have no corner copy.

Data validity: the shared output schema requires every voltage level above, `responses_ok`, `strong_overlap_s`, the droop baseline and loaded averages, the all-port power and the device-voltage values to be present and finite. Missing or nonfinite required values and negative power count as a functional failure, and so does an undefined delay, ratio or dead time (no valid edge) or a withheld droop.

## Scored axes

| Axis | Key | Definition | Direction | Transform and offset |
| --- | --- | --- | --- | --- |
| area | none (geometry) | Width × height of the top cell's recursive bounding box (KLayout `dbbox()`), all layers and labels, including enclosed empty space, µm² | lower | identity |
| turn_on_delay | `predrive_dynamics.turn_on_delay_worst` | Largest `turn_on_delay` over TT and the ss, ff, sf and fs corners, where `turn_on_delay` = max(`td_rise_pu`, `td_fall_pd`) is the slower of the two fast-mode strong-driver turn-on delays, s | lower | identity |
| drive_droop | `drive_droop.droop_pd_worst` | Largest droop magnitude over TT and the ss, ff, sf and fs corners, V | lower | magnitude (abs); offset 1e-7 V |
| power | `predrive_dynamics.positive_input_power_w` | All-port positive input power of the TT dynamics test, W | lower | identity |

Turn-on delay trades off against drive droop: a stronger `PD_H[4]` hold-down that lowers droop loads the driven node and slows its turn-on, and each turn-on also includes the gated break-before-make dead time. The dead times and the slow/fast ratios are functional gates, not scored axes.

## Reward

`final_score` uses the direct ratio product below. The qualified live reference
scores 1, better qualified designs can exceed 1, and there is no additive base
credit or minimum reward for qualification alone.

The oracle value o of each axis is measured live in the same grading job with the same extraction and simulations. c is your value, after the axis transform.

The physical checks and all functional gates form one qualification: if either fails, the reward is 0. A qualified layout earns

    reward = r_area × r_turn_on_delay × r_drive_droop × r_power

with exact ratios: r = o/c for area, turn_on_delay and power, and r_drive_droop = (o + 1e-7 V)/(c + 1e-7 V), which allows a droop of exactly zero. The offset is a fixed scoring constant, not a solver-accuracy claim. A finite value outside the axis domain (c<=0 on a positive axis, for example a measured power of exactly zero) gives r = 0, so the reward is 0. Neither the ratios nor the reward are capped: the reward exceeds 1 when the product exceeds 1. Missing or nonfinite required data counts as a functional failure.

## Tools

Magic 8.3.681 (with `-rcfile $PDKPATH/libs.tech/magic/sky130A.magicrc`), ngspice 42, Xschem 3.4.6, Netgen 1.5.323, KLayout 0.30.10, Python and sky130A, exposed through `$PDK_ROOT` and `$PDKPATH`.

Python 3.10 with numpy, scipy and matplotlib.
