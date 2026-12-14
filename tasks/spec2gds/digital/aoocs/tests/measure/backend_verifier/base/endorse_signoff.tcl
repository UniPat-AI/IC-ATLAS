





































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
if {!([env_var_exists_and_non_empty RCX_RULES] && [file exists $::env(RCX_RULES)] \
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
