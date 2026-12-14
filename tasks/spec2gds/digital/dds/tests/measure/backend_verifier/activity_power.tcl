
set ::edb_activity_module_dir [file dirname [info script]]

proc edb_activity_power {vcd scope output_dir} {
    if {![file isfile $vcd] || [file size $vcd] == 0 || $scope eq ""} {
        error "missing activity waveform or DUT scope"
    }
    if {![info exists ::env(IC_ATLAS_ACTIVITY_PERIOD_NS)] || ![info exists ::env(IC_ATLAS_ACTIVITY_CLOCK_PORT)]} {
        error "missing trusted workload clock configuration"
    }
    set clocks [all_clocks]
    if {[llength $clocks] != 1 || [llength [get_ports $::env(IC_ATLAS_ACTIVITY_CLOCK_PORT)]] != 1} {
        error "workload requires one primary clock and its declared input port"
    }
    set period [get_property [lindex $clocks 0] period]
    if {abs($period - $::env(IC_ATLAS_ACTIVITY_PERIOD_NS)) > 1e-9} {
        error "waveform and SDC clock periods disagree"
    }
    file mkdir $output_dir
    set sta_vcd $vcd
    read_vcd -scope [join [split $scope .] /] $sta_vcd
    report_activity_annotation -report_unannotated > $output_dir/activity_annotation.txt
    set completion [open $output_dir/activity_annotation.txt a]
    puts $completion "IC_ATLAS_ACTIVITY_ANNOTATION_DONE=1"
    close $completion
    set exclusions [open $output_dir/activity_physical_pins.tsv w]
    set block [[[ord::get_db] getChip] getBlock]
    foreach inst [$block getInsts] {
        set master [$inst getMaster]
        set kind [$master getType]
        if {$kind ni {CORE_ANTENNACELL CORE_WELLTAP CORE_SPACER CORE_FEEDTHROUGH}} { continue }
        foreach iterm [$inst getITerms] {
            set pin "[$inst getName]/[[$iterm getMTerm] getName]"
            if {[regexp {[\t\r\n]} $pin]} { error "invalid physical pin name" }
            puts $exclusions "$pin\t$kind"
        }
    }
    close $exclusions
    report_power -format json -digits 12 > $output_dir/power.json
    report_power -digits 12 > $output_dir/power.txt
    report_power -instances [get_cells -hierarchical *] -format json -digits 12 > $output_dir/instance_power.json
    set power_mw [exec python3 $::edb_activity_module_dir/activity_power.py \
        --power-report $output_dir/power.json --annotation-report $output_dir/activity_annotation.txt \
        --physical-pins $output_dir/activity_physical_pins.tsv]
    puts "IC_ATLAS_ACTIVITY_POWER_DONE=1"
    return $power_mw
}
