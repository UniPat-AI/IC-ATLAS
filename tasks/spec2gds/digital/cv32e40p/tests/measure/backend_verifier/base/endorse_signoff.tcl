





































set odb   [expr {[info exists ::env(IC_ATLAS_ODB)] ? $::env(IC_ATLAS_ODB) : "/app/out/6_final.odb"}]
set out   [expr {[info exists ::env(IC_ATLAS_ENDORSE_OUT)] ? $::env(IC_ATLAS_ENDORSE_OUT) : "/tmp/ic_atlas_endorse"}]
set gdir  [expr {[info exists ::env(IC_ATLAS_GRADER_DIR)] ? $::env(IC_ATLAS_GRADER_DIR) : "/etc/ic_atlas"}]
set P     [expr {[info exists ::env(PLATFORM_DIR)] ? $::env(PLATFORM_DIR) : "/app/pdk"}]
set sdc   "$gdir/measure.sdc"
file mkdir $out

if {![file exists $odb]} {
  puts "IC_ATLAS_INFO=endorse_no_odb=$odb"
  puts "IC_ATLAS_SIGNOFF=placement_complete=0"
  puts "IC_ATLAS_SIGNOFF=placement_legal=0"
  puts "IC_ATLAS_SIGNOFF=route_complete=0"
  puts "IC_ATLAS_SIGNOFF=parasitics_valid=0"
  puts "IC_ATLAS_SIGNOFF=hold_tool_ok=0"
  puts "IC_ATLAS_SIGNOFF=drv_tool_ok=0"
  puts "IC_ATLAS_SIGNOFF=antenna_tool_ok=0"
  puts "IC_ATLAS_SIGNOFF=hold_clean=0"
  puts "IC_ATLAS_SIGNOFF=drv_clean=0"
  puts "IC_ATLAS_SIGNOFF=antenna_clean=0"
  exit 0
}

set tlef [expr {[info exists ::env(TECH_LEF)] ? $::env(TECH_LEF) : "$P/lef/sky130_fd_sc_hd.tlef"}]
set sclef [expr {[info exists ::env(SC_LEF)] ? $::env(SC_LEF) : "$P/lef/sky130_fd_sc_hd_merged.lef"}]
set lib  [expr {[info exists ::env(LIB_FILES)] ? [lindex $::env(LIB_FILES) 0] : "$P/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"}]

read_lef $tlef
read_lef $sclef
read_liberty $lib
read_db $odb
if {[file exists $sdc]} { read_sdc $sdc }
catch { set_propagated_clock [all_clocks] }

set db [ord::get_db]; set block [[$db getChip] getBlock]








source [file join [file dirname [info script]] netlist_derivation_procs.tcl]
if {[catch {
  set pom [find_physical_only_masters]
  write_functional_verilog $out/6_final.v $pom
  puts "IC_ATLAS_METRIC=derived_v_bytes=[file size $out/6_final.v]"
} e]} { puts "IC_ATLAS_INFO=derive_v_err=$e" }
if {[catch {
  write_def $out/6_final.def
  puts "IC_ATLAS_METRIC=final_def_bytes=[file size $out/6_final.def]"
} e]} { puts "IC_ATLAS_INFO=write_def_err=$e" }

# Check the submitted floorplan in integer database units, including fillers.
proc atlas_rect_dbu {box} {
  return [list [$box xMin] [$box yMin] [$box xMax] [$box yMax]]
}
proc atlas_box_inside {bounds rect} {
  lassign $bounds x0 y0 x1 y1
  return [expr {[$rect xMin] >= $x0 && [$rect yMin] >= $y0 &&
                [$rect xMax] <= $x1 && [$rect yMax] <= $y1 &&
                [$rect xMax] > [$rect xMin] && [$rect yMax] > [$rect yMin]}]
}
proc atlas_bad_box {reason bounds rect object} {
  # Encode names. A submitted identifier must not inject another log record.
  set name_hex [binary encode hex [encoding convertto utf-8 $object]]
  puts "IC_ATLAS_GEOMETRY reason=$reason die_dbu=$bounds object_dbu=[atlas_rect_dbu $rect] name_hex=$name_hex"
  return $reason
}
proc atlas_die_violation {block} {
  set die [$block getDieArea]
  set bounds [atlas_rect_dbu $die]
  if {![atlas_box_inside $bounds $die]} {
    return [atlas_bad_box degenerate_die $bounds $die die]
  }
  set core [$block getCoreArea]
  if {![atlas_box_inside $bounds $core]} {
    return [atlas_bad_box core_outside_die $bounds $core core]
  }
  foreach row [$block getRows] {
    set box [$row getBBox]
    if {![atlas_box_inside $bounds $box]} {
      return [atlas_bad_box row_outside_die $bounds $box [$row getName]]
    }
  }
  foreach inst [$block getInsts] {
    if {![$inst isPlaced]} {continue}
    set box [$inst getBBox]
    if {![atlas_box_inside $bounds $box]} {
      return [atlas_bad_box cell_outside_die $bounds $box [$inst getName]]
    }
  }
  return ""
}

# Rebuild placement from trusted LEFs and check the transformed GDS footprints.
proc atlas_placement {} {
    if {![catch {check_placement} reason]} {return 0}
    if {$reason eq "DPL-0033"} {return 1}
    error "unexpected check_placement error: $reason"
}
proc atlas_inventory {b fd} {
    puts $fd "top [binary encode hex [encoding convertto utf-8 [$b getName]]] [$b getDbUnitsPerMicron]"
    set seen {}
    foreach inst [$b getInsts] {
        set master [$inst getMaster]
        dict incr seen $master
    }
    dict for {m count} $seen {
        set name [binary encode hex [encoding convertto utf-8 [$m getName]]]
        puts $fd "master $name [$m getType] [$m getOrigin] [$m getWidth] [$m getHeight] $count"
    }
}
proc atlas_write {path contents} {
    set fp [open $path {WRONLY CREAT EXCL}]
    try {puts $fp $contents} finally {close $fp}
}
proc atlas_geometry {b tlef sclef lyt gds} {
    set home [pwd]
    set tmp [exec /usr/bin/mktemp -d /tmp/atlas-geometry.XXXXXXXXXX]
    try {
        cd $tmp
        write_def chip.def
        set raw [open raw.txt w]
        try {atlas_inventory $b $raw} finally {close $raw}
        set f [open floor.txt w]
        try {
            foreach key {die core} poly [list [$b getDieAreaPolygon] [$b getCoreAreaPolygon]] {
                set v [$poly getPoints]
                set coords [list $key]
                for {set i 0} {$i < [$v size]} {incr i} {
                    set p [$v get $i]
                    lappend coords [$p x] [$p y]
                }
                puts $f $coords
            }
            foreach row [$b getRows] {puts $f "row [atlas_rect_dbu [$row getBBox]]"}
        } finally {close $f}
        # No candidate data is interpolated into the fresh process scripts.
        set procs "[list set tlef $tlef]\n[list set sclef $sclef]\n[list proc atlas_placement {} [info body atlas_placement]]\n[list proc atlas_inventory {b fd} [info body atlas_inventory]]\n"
        append procs {# Run in a clean OpenROAD process. No design Tcl or libraries from the ODB.
read_lef $tlef
read_lef $sclef
# Only the DPL replay uses this derived DEF. The writer may emit standalone
# signal patch rectangles without a path origin, which read_def cannot read.
# Retain all nets, endpoints and regular paths. Never edit the exported DEF.
proc atlas_dpl_input {} {
    set fp [open chip.def r]
    try {set src [read $fp]} finally {close $fp}
    if {![regexp -line {^[ \t]+NEW[ \t]+[[:alnum:]_]+[ \t]+(?:TAPER[ \t]+)?RECT[ \t]+\(} $src]} {
        return chip.def
    }
    set start {^NETS [0-9]+ ;[ \t]*$}
    set finish {^END NETS[ \t]*$}
    if {[regexp -all -line $start $src] != 1 || [regexp -all -line $finish $src] != 1 ||
        ![regexp -indices -line $start $src a] || ![regexp -indices -line $finish $src b] ||
        [lindex $a 1] >= [lindex $b 0]} {error "ambiguous DEF NETS section"}
    set lo [expr {[lindex $a 1]+1}]
    set hi [expr {[lindex $b 0]-1}]
    set nets [string range $src $lo $hi]
    set rect {^[ \t]+NEW[ \t]+[[:alnum:]_]+[ \t]+(?:TAPER[ \t]+)?RECT[ \t]+\( *-?[0-9]+ +-?[0-9]+ +-?[0-9]+ +-?[0-9]+ *\)[ \t]*(;?)[ \t]*$}
    set removed [regsub -all -line $rect $nets {\1} projection]
    if {!$removed} {return chip.def}
    set fp [open placement.def {WRONLY CREAT EXCL}]
    try {puts -nonewline $fp [string replace $src $lo $hi $projection]} finally {close $fp}
    puts "IC_ATLAS_DPL_PROJECTED original_RECT count=$removed"
    return placement.def
}
read_def [atlas_dpl_input]
set b [ord::get_db_block]
set f [open trusted.txt w]
atlas_inventory $b $f
set dpl [atlas_placement]
puts $f "dpl $dpl"
close $f
exit
}
        atlas_write replay.tcl $procs
        atlas_write bounds.py {"""Check the floorplan against the SKY130 HD library in KLayout."""
from collections import Counter
from pathlib import Path


def inventory(filename):
    info, masters = {}, {}
    for line in Path(filename).read_text(encoding="ascii").splitlines():
        key, *args = line.split()
        if key == "master":
            name, kind, x, y, w, h, count = args
            if name in masters:
                raise ValueError("conflicting masters")
            masters[name] = (kind, int(x), int(y), int(w), int(h), int(count))
        elif key in ("dpl", "top") and key not in info:
            info[key] = args
        else:
            raise ValueError("ambiguous inventory")
    top, units = info["top"]
    if not masters or units != "1000":
        raise ValueError("unexpected library or units")
    return bytes.fromhex(top).decode(), masters, info.get("dpl")


def floor(pya):
    regions = {}
    rows = pya.Region()
    for line in Path("floor.txt").read_text().splitlines():
        tag, *coords = line.split()
        a = list(map(int, coords))
        if tag == "row":
            if len(a) != 4 or a[2] <= a[0] or a[3] <= a[1]:
                raise ValueError("invalid row")
            rows.insert(pya.Box(*a))
        elif tag in ("die", "core") and tag not in regions and len(a) % 2 == 0:
            pts = [pya.Point(x, y) for x, y in zip(a[::2], a[1::2])]
            regions[tag] = pya.Region(pya.Polygon(pts))
        else:
            raise ValueError("invalid floorplan")
    die, core = regions["die"], regions["core"]
    if die.is_empty() or core.is_empty() or rows.is_empty():
        raise ValueError("missing floorplan")
    return die, core, rows


def main(tech_path, tech_lef, cell_lef, cell_gds):
    import pya
    name, original, _ = inventory("raw.txt")
    top_name, masters, dpl = inventory("trusted.txt")
    if name != top_name or dpl not in (["0"], ["1"]):
        raise ValueError("unverified DEF reconstruction")
    if {k: v[-1] for k, v in original.items()} != {k: v[-1] for k, v in masters.items()}:
        raise ValueError("instance inventory changed in DEF")
    die, core, rows = floor(pya)
    tech = pya.Technology()
    tech.load(tech_path)
    opts = tech.load_layout_options
    opts.lefdef_config.lef_files = [tech_lef, cell_lef]
    layout = pya.Layout()
    layout.read("chip.def", opts)
    top = layout.cell(name)
    if top is None or abs(layout.dbu * 1000 - 1) > 1e-9:
        raise ValueError("top or units mismatch")
    # KLayout resolves rotations, reflections, origins and hierarchy from DEF.
    # Use a separate, immutable library, never a candidate stream or macro.
    lib = pya.Layout()
    lib.read(cell_gds)
    if abs(lib.dbu - layout.dbu) > 1e-12:
        raise ValueError("library units mismatch")
    boundary = layout.find_layer(235, 4)
    marked = lib.find_layer(81, 4)
    if boundary is None or marked is None:
        raise ValueError("missing SKY130 boundary layer")
    declared = pya.Region(top.shapes(boundary))
    if declared.count() != 1 or not (declared ^ die).is_empty():
        raise ValueError("GDS/ODB die mismatch")
    # A dedicated analysis layer prevents non-cell shapes from entering the set.
    layer = layout.insert_layer(pya.LayerInfo())
    counts = Counter()
    for inst in top.each_inst():
        cell = inst.cell
        key = cell.name.encode().hex()
        if key not in masters:
            if cell.name.startswith("VIA_") or cell.name.endswith("_DEF_FILL"):
                continue
            raise ValueError("unresolved DEF instance")
        if key not in counts:
            _, x, y, w, h, _ = masters[key]
            model = lib.cell(cell.name)
            if model is None or x or y or w <= 0 or h <= 0:
                raise ValueError("unsupported SKY130 master")
            # Merge within each master only. A cell may have duplicate boundary shapes.
            marker = pya.Region(model.begin_shapes_rec(marked)).merged()
            if marker.count() != 1 or not (marker ^ pya.Region(pya.Box(0, 0, w, h))).is_empty():
                raise ValueError("trusted LEF and GDS disagree")
            cell.shapes(layer).insert(marker)
        counts[key] += inst.size()
    if dict(counts) != {k: v[-1] for k, v in masters.items()}:
        raise ValueError("incomplete standard cell coverage")
    cells = pya.Region(top.begin_shapes_rec(layer))
    if cells.count() != sum(counts.values()):
        raise ValueError("incomplete hierarchy")
    # A single DBU is significant. Never use floating area to decide containment.
    outside, overlap = cells - die, cells.merged(False, 2)
    checks = [original != masters, not (core - die).is_empty(), not (rows - die).is_empty(),
              not outside.is_empty(), not overlap.is_empty(), dpl == ["1"]]
    with Path("result").open("x") as f:
        print(*(int(x) for x in checks), file=f)


if __name__ == "__main__":
    main(tech_path, tech_lef, cell_lef, cell_gds)
}
        exec [info nameofexecutable] -no_init -threads 1 -exit replay.tcl >road.log 2>@1
        exec /usr/bin/env HOME=$tmp /usr/bin/klayout -b -rd tech_path=$lyt -rd tech_lef=$tlef -rd cell_lef=$sclef -rd cell_gds=$gds -r bounds.py >geometry.log 2>@1
        set r [open result r]
        try {set bits [string trim [read $r]]} finally {close $r}
        if {![regexp {^[01]( [01]){5}$} $bits]} {error "invalid geometry report"}
        set flags {}
        foreach key {master_mismatch core_polygon_outside row_polygon_outside footprint_outside footprint_overlap rebuilt_placement} bit $bits {
            if {$bit} {lappend flags $key}
        }
        return $flags
    } on error {msg options} {
        foreach name {road.log geometry.log} {
            if {[file exists $name]} {
                set fp [open $name r]
                seek $fp [expr {max(0,[file size $name]-512)}]
                puts "IC_ATLAS_TOOL_DIAG $name [binary encode hex [read $fp]]"
                close $fp
            }
        }
        return -options $options $msg
    } finally {
        cd $home
        file delete -force -- $tmp
    }
}

set atlas_violation [atlas_die_violation $block]
set atlas_invalid_master 0
set atlas_lyt [expr {[info exists ::env(IC_ATLAS_KLAYOUT_LYT)] ? $::env(IC_ATLAS_KLAYOUT_LYT) : "$P/sky130hd.lyt"}]
set atlas_gds [expr {[info exists ::env(IC_ATLAS_STD_GDS)] ? $::env(IC_ATLAS_STD_GDS) : "$P/gds/sky130_fd_sc_hd.gds"}]
if {[catch {
  set atlas_flags [atlas_geometry $block $tlef $sclef $atlas_lyt $atlas_gds]
} atlas_error]} {
  puts "IC_ATLAS_INFO=native_geometry=unavailable"
  if {$atlas_violation eq ""} {error "IC_ATLAS_GEOMETRY_UNAVAILABLE: $atlas_error"}
} else {
  set atlas_status [expr {[llength $atlas_flags] ? [join $atlas_flags ,] : "pass"}]
  puts "IC_ATLAS_INFO=native_geometry=$atlas_status"
  set atlas_invalid_master [expr {"master_mismatch" in $atlas_flags}]
  if {$atlas_violation eq "" && [llength $atlas_flags]} {set atlas_violation native_geometry}
}

set ::env(RCX_RULES) $P/rcx_patterns.rules
proc env_var_exists_and_non_empty { env_var } {
  return [expr { [info exists ::env($env_var)] && ![string equal $::env($env_var) ""] }]
}



proc edb_is_finite { v } {
  if {![string is double -strict $v]} { return 0 }
  return [expr {($v == $v) && ($v > -Inf) && ($v < Inf)}]
}
set grader_spef "$out/grader.spef"
set parasitics_valid 0
if {$atlas_invalid_master} {
  puts "IC_ATLAS_INFO=rcx_skipped=untrusted_master"
} elseif {!([env_var_exists_and_non_empty RCX_RULES] && [file exists $::env(RCX_RULES)] \
      && [file size $::env(RCX_RULES)] > 0)} {
  puts "IC_ATLAS_INFO=rcx_rules_unusable=$::env(RCX_RULES)"
} elseif {[catch {
  # Extract from routed metal after discarding the submitted RC graph.
  $block destroyParasitics [$block getNets]
  define_process_corner -ext_model_index 0 X
  extract_parasitics -ext_model_file $::env(RCX_RULES)
  write_spef $grader_spef
  file delete [$block getName].totCap
} e]} {
  puts "IC_ATLAS_INFO=rcx_extract_err=$e"
} elseif {![file exists $grader_spef] || [file size $grader_spef] == 0} {
  puts "IC_ATLAS_INFO=rcx_spef_not_written=$grader_spef"
} elseif {[catch { read_spef $grader_spef } e]} {
  puts "IC_ATLAS_INFO=rcx_read_spef_err=$e"
} else {
  set parasitics_valid 1
}


if {[file exists $grader_spef]} {
  puts "IC_ATLAS_METRIC=grader_spef_bytes=[file size $grader_spef]"
  if {[catch { set spef_hash [lindex [exec sha256sum $grader_spef] 0] }]} {
    set spef_hash "unavailable"
  }
  puts "IC_ATLAS_METRIC=grader_spef_sha256=$spef_hash"
} else {
  puts "IC_ATLAS_METRIC=grader_spef_bytes=0"
  puts "IC_ATLAS_METRIC=grader_spef_sha256=none"
}
puts "IC_ATLAS_SIGNOFF=parasitics_valid=$parasitics_valid"


set unplaced 0; set total 0
foreach inst [$block getInsts] {
  incr total
  set st [$inst getPlacementStatus]
  if {$st eq "NONE" || $st eq "UNPLACED"} { incr unplaced }
}
puts "IC_ATLAS_METRIC=inst_total=$total"
puts "IC_ATLAS_METRIC=unplaced_insts=$unplaced"
puts "IC_ATLAS_SIGNOFF=placement_complete=[expr {$unplaced == 0 ? 1 : 0}]"









set place_legal 0
if {[catch { check_placement } e]} {
  if {[string match -nocase "*invalid command name*" $e]} {
    puts "IC_ATLAS_INFO=check_placement_unavailable=$e"
  } else {
    puts "IC_ATLAS_INFO=check_placement_viol=$e"
  }
} else {
  set place_legal 1
}
if {$atlas_violation ne ""} {
  puts "IC_ATLAS_INFO=die_containment=$atlas_violation"
  set place_legal 0
}
puts "IC_ATLAS_SIGNOFF=placement_legal=$place_legal"


set unrouted 0; set signets 0
foreach net [$block getNets] {
  set sig [$net getSigType]
  if {$sig eq "POWER" || $sig eq "GROUND"} { continue }
  incr signets
  set wire [$net getWire]
  if {$wire eq "NULL" || $wire eq ""} {
    set nterms [expr {[llength [$net getITerms]] + [llength [$net getBTerms]]}]
    if {$nterms > 1} { incr unrouted }
  }
}
puts "IC_ATLAS_METRIC=signal_nets=$signets"
puts "IC_ATLAS_METRIC=unrouted_multipin=$unrouted"
puts "IC_ATLAS_SIGNOFF=route_complete=[expr {$unrouted == 0 ? 1 : 0}]"








set hold_tool_ok 0
set hold_ws "NaN"; set hold_viol -1
if {[catch {sta::worst_slack -min} v]} {
  puts "IC_ATLAS_INFO=hold_worst_slack_err=$v"
} elseif {![edb_is_finite $v]} {
  puts "IC_ATLAS_INFO=hold_worst_slack_not_finite=$v"
} else {
  set hold_ws $v
}
puts "IC_ATLAS_METRIC=hold_ws=$hold_ws"

set hold_rpt ""
set hold_rpt_ok 0
if {[catch { sta::redirect_string_begin } e]} {
  puts "IC_ATLAS_INFO=hold_report_err=$e"
} else {
  set hold_rc [catch {
    report_checks -path_delay min -slack_max 0 -group_count 1000 -format end
  } hold_err]
  catch { set hold_rpt [sta::redirect_string_end] }
  if {$hold_rc} {
    puts "IC_ATLAS_INFO=hold_report_err=$hold_err"
  } else {
    set hold_rpt_ok 1
  }
}
if {$hold_rpt_ok} {
  set hold_viol [regexp -all -nocase {VIOLATED} $hold_rpt]
  # fall back to slack sign if the endpoint report listed no violator
  if {$hold_viol == 0 && [edb_is_finite $hold_ws] && $hold_ws < 0} {
    set hold_viol 1
  }
}
if {$hold_rpt_ok && [edb_is_finite $hold_ws]} { set hold_tool_ok 1 }
puts "IC_ATLAS_METRIC=hold_viol_endpoints=$hold_viol"
puts "IC_ATLAS_SIGNOFF=hold_tool_ok=$hold_tool_ok"
puts "IC_ATLAS_SIGNOFF=hold_clean=[expr {($parasitics_valid && $hold_tool_ok \
      && [edb_is_finite $hold_ws] && $hold_ws >= 0 \
      && $hold_viol == 0) ? 1 : 0}]"





set drv_tool_ok 0
set nslew -1; set ncap -1; set nfan -1
set drv ""
set drv_rpt_ok 0
if {[catch { sta::redirect_string_begin } e]} {
  puts "IC_ATLAS_INFO=drv_err=$e"
} else {
  set drv_rc [catch {
    report_check_types -max_slew -max_capacitance -max_fanout -violators
  } drv_err]
  catch { set drv [sta::redirect_string_end] }
  if {$drv_rc} {
    puts "IC_ATLAS_INFO=drv_err=$drv_err"
  } else {
    set drv_rpt_ok 1
  }
}
if {$drv_rpt_ok} {
  set nslew 0; set ncap 0; set nfan 0
  set drv_tool_ok 1
  # Each violator block is headed by its check name; count VIOLATED endpoints
  # per category by scanning the section between category headers.
  set nviol [regexp -all {VIOLATED} $drv]
  # attribute by nearest preceding header keyword
  foreach line [split $drv "\n"] {
    if {[regexp -nocase {max slew}       $line]} { set cur slew }
    if {[regexp -nocase {max cap}        $line]} { set cur cap }
    if {[regexp -nocase {max fanout}     $line]} { set cur fan }
    if {[regexp {VIOLATED} $line]} {
      switch -- [expr {[info exists cur] ? $cur : ""}] {
        slew { incr nslew } cap { incr ncap } fan { incr nfan }
      }
    }
  }
  # If attribution failed but violations exist, surface the raw total in slew bin.
  if {$nslew == 0 && $ncap == 0 && $nfan == 0 && $nviol > 0} { set nslew $nviol }
}
puts "IC_ATLAS_METRIC=drv_slew_viol=$nslew"
puts "IC_ATLAS_METRIC=drv_cap_viol=$ncap"
puts "IC_ATLAS_METRIC=drv_fanout_viol=$nfan"
puts "IC_ATLAS_SIGNOFF=drv_tool_ok=$drv_tool_ok"
puts "IC_ATLAS_SIGNOFF=drv_clean=[expr {($parasitics_valid && $drv_tool_ok \
      && $nslew >= 0 && $ncap >= 0 && $nfan >= 0 \
      && ($nslew + $ncap + $nfan) == 0) ? 1 : 0}]"




set antenna_tool_ok 0
set ant -1
if {[catch { set ant_n [check_antennas] } e]} {
  puts "IC_ATLAS_INFO=antenna_err=$e"
} elseif {![string is integer -strict $ant_n]} {
  puts "IC_ATLAS_INFO=antenna_count_not_integer=$ant_n"
} else {
  set ant $ant_n
  set antenna_tool_ok 1
}
puts "IC_ATLAS_METRIC=antenna_viol_nets=$ant"
puts "IC_ATLAS_SIGNOFF=antenna_tool_ok=$antenna_tool_ok"
puts "IC_ATLAS_SIGNOFF=antenna_clean=[expr {($antenna_tool_ok && $ant == 0) ? 1 : 0}]"

puts "IC_ATLAS_INFO=endorse_signoff_done=1"
exit 0
