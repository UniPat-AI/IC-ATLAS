


























set odb  [expr {[info exists ::env(IC_ATLAS_ODB)] ? $::env(IC_ATLAS_ODB) : "/app/out/6_final.odb"}]
set gdir [expr {[info exists ::env(IC_ATLAS_GRADER_DIR)] ? $::env(IC_ATLAS_GRADER_DIR) : "/etc/ic_atlas"}]
set sdc  "$gdir/measure.sdc"
set P    [expr {[info exists ::env(PLATFORM_DIR)] ? $::env(PLATFORM_DIR) : "/app/pdk"}]
set lib  [expr {[info exists ::env(LIB_FILES)] ? [lindex $::env(LIB_FILES) 0] : "$P/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"}]
set drc_count [expr {[info exists ::env(IC_ATLAS_DRC_COUNT)] ? $::env(IC_ATLAS_DRC_COUNT) : -1}]

if {![file exists $odb]} {
    puts "IC_ATLAS_METRIC=wns_ns=NaN"
    puts "IC_ATLAS_METRIC=effcp_ns=NaN"
    puts "IC_ATLAS_METRIC=chip_area_um2=NaN"
    puts "IC_ATLAS_METRIC=die_area_um2=NaN"
    puts "IC_ATLAS_METRIC=core_area_um2=NaN"
    puts "IC_ATLAS_METRIC=power_mw=NaN"
    puts "IC_ATLAS_METRIC=cell_count=NaN"
    puts "IC_ATLAS_METRIC=drc_count=$drc_count"
    puts "IC_ATLAS_METRIC=grader_spef_bytes=0"
    puts "IC_ATLAS_METRIC=parasitics_valid=0"
    exit 1
}


set tlef  [expr {[info exists ::env(TECH_LEF)] ? $::env(TECH_LEF) : "$P/lef/sky130_fd_sc_hd.tlef"}]
set sclef [expr {[info exists ::env(SC_LEF)] ? $::env(SC_LEF) : "$P/lef/sky130_fd_sc_hd_merged.lef"}]
read_lef $tlef
read_lef $sclef
read_liberty $lib
read_db $odb
read_sdc $sdc

catch { set_propagated_clock [all_clocks] }

set db    [ord::get_db]
set chip  [$db getChip]
set block [$chip getBlock]
set dbu   [$block getDbUnitsPerMicron]




















set ::env(RCX_RULES) $P/rcx_patterns.rules
proc env_var_exists_and_non_empty { env_var } {
    return [expr { [info exists ::env($env_var)] && ![string equal $::env($env_var) ""] }]
}




set eout [expr {[info exists ::env(IC_ATLAS_ENDORSE_OUT)] ? $::env(IC_ATLAS_ENDORSE_OUT) : "/tmp/ic_atlas_endorse"}]
file mkdir $eout
set grader_spef "$eout/grader_extract.spef"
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
puts "IC_ATLAS_METRIC=parasitics_valid=$parasitics_valid"




proc edb_is_finite { v } {
    if {![string is double -strict $v]} { return 0 }
    return [expr {($v == $v) && ($v > -Inf) && ($v < Inf)}]
}


set wns "NaN"
if {$parasitics_valid && [catch {sta::worst_slack -max} v] == 0 && [edb_is_finite $v]} {
    set wns $v
}
puts "IC_ATLAS_METRIC=wns_ns=$wns"

set effcp "NaN"
set period "NaN"
catch {
    set clk_obj [lindex [all_clocks] 0]
    set period [get_property $clk_obj period]
}
if {[edb_is_finite $period] && [edb_is_finite $wns]} {
    set effcp [expr {$period - $wns}]
}
puts "IC_ATLAS_METRIC=effcp_ns=$effcp"


set area_dbu2 0.0
set ncells 0
foreach inst [$block getInsts] {
    set master [$inst getMaster]
    set mtype  [$master getType]
    if {[string match "CORE_SPACER" $mtype] || \
        [string match "CORE_WELLTAP" $mtype] || \
        [string match "ENDCAP*" $mtype] || \
        [string match "COVER*" $mtype] || \
        [string match "CORE_ANTENNACELL" $mtype]} {
        continue
    }
    set w [$master getWidth]
    set h [$master getHeight]
    if {$w > 0 && $h > 0} {
        set area_dbu2 [expr {$area_dbu2 + double($w) * double($h)}]
        incr ncells
    }
}
set area_um2 [expr {$area_dbu2 / (double($dbu) * double($dbu))}]
puts "IC_ATLAS_METRIC=chip_area_um2=[format %.4f $area_um2]"
puts "IC_ATLAS_METRIC=cell_count=$ncells"











proc ic_atlas_box_area_um2 {box dbu} {
    set w [$box dx]
    set h [$box dy]
    if {$w <= 0 || $h <= 0} {
        error "degenerate box ${w}x${h}"
    }
    return [format %.4f [expr {double($w) * double($h) / (double($dbu) * double($dbu))}]]
}

set die_area_um2 "NaN"
if {[catch { set die_area_um2 [ic_atlas_box_area_um2 [$block getDieArea] $dbu] } e]} {
    puts "IC_ATLAS_INFO=die_area_err=$e"
}
puts "IC_ATLAS_METRIC=die_area_um2=$die_area_um2"

set core_area_um2 "NaN"
if {[catch { set core_area_um2 [ic_atlas_box_area_um2 [$block getCoreArea] $dbu] } e]} {
    puts "IC_ATLAS_INFO=core_area_err=$e"
}
puts "IC_ATLAS_METRIC=core_area_um2=$core_area_um2"















set power_mw "NaN"
if {!$parasitics_valid} {
    puts "IC_ATLAS_INFO=power_skipped=parasitics_valid=0"
} elseif {[info exists ::env(IC_ATLAS_ACTIVITY_VCD)]} {
    if {[catch {
        source [file join $::env(IC_ATLAS_GRADER_DIR) activity_power.tcl]
        set power_mw [edb_activity_power $::env(IC_ATLAS_ACTIVITY_VCD) \
            $::env(IC_ATLAS_ACTIVITY_SCOPE) $::env(IC_ATLAS_ACTIVITY_OUTPUT)]
        if {![edb_is_finite $power_mw] || $power_mw <= 0} {
            error "invalid activity-based total power"
        }
    } e]} {
        set power_mw "NaN"
        puts "IC_ATLAS_INFO=power_activity_waveform_err=$e"
    }
} elseif {[catch { set_power_activity -input -activity 0.1 } e]} {
    puts "IC_ATLAS_INFO=power_activity_err=$e"
} elseif {[catch { sta::redirect_string_begin } e]} {
    puts "IC_ATLAS_INFO=power_redirect_err=$e"
} else {
    set pwr_rc [catch { report_power -digits 6 } pwr_err]
    set pwr_str ""
    if {[catch { set pwr_str [sta::redirect_string_end] } e]} {
        puts "IC_ATLAS_INFO=power_redirect_end_err=$e"
    }
    set pwr_total_found 0
    set ptot "NaN"
    catch {
        set pwr_total_found [regexp -line \
            {^Total\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)} $pwr_str -> pint psw plk ptot]
    }
    if {$pwr_rc} {
        puts "IC_ATLAS_INFO=power_report_err=$pwr_err"
    } elseif {!$pwr_total_found} {
        puts "IC_ATLAS_INFO=power_total_line_absent=1"
    } elseif {![edb_is_finite $ptot]} {
        puts "IC_ATLAS_INFO=power_total_not_finite=$ptot"
    } else {
        set power_mw [expr {$ptot * 1.0e3}]
    }
}
puts "IC_ATLAS_METRIC=power_mw=$power_mw"


puts "IC_ATLAS_METRIC=drc_count=$drc_count"

exit 0
