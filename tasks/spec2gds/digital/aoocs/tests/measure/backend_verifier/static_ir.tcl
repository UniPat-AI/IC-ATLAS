source [file join [file dirname [info script]] static_ir_common.tcl]
ir_load_design
ir_inventory
ir_check_supply_contacts
read_spef $::env(IC_ATLAS_IR_SPEF)
read_vcd -scope $::env(IC_ATLAS_IR_SCOPE) $::env(IC_ATLAS_IR_VCD)
report_activity_annotation -report_unannotated > $::work/activity_annotation.txt
set annotation [open $::work/activity_annotation.txt a]
puts $annotation "IC_ATLAS_ACTIVITY_ANNOTATION_DONE=1"
close $annotation
report_power -format json -digits 12 > $::work/power.json
set scale $::env(IC_ATLAS_IR_LOAD_SCALE)
if {![edb_extra::finite $scale] || $scale < 1 || $scale > 100} { error invalid_load_scale }
set scene [sta::cmd_scene]
set f [open $::work/instance_power.tsv {WRONLY CREAT EXCL}]
puts $f "instance\tinternal_w\tswitching_w\tleakage_w\ttotal_w\tinjected_w\tadditional_w"
set expected [dict create]
foreach inst [$::block getInsts] {
    set_pdnsim_inst_power -inst [$inst getName] -power 0
    dict set expected [$inst getName] 1
}
foreach inst [sta::network_leaf_instances] {
    set name [[sta::sta_to_db_inst $inst] getName]
    if {![dict exists $expected $name]} { error "unknown_power_instance:$name" }
    dict unset expected $name
    lassign [sta::instance_power $inst $scene] internal switching leakage total
    foreach value [list $internal $switching $leakage $total] {
        if {![edb_extra::finite $value]} { error "invalid_power:$name" }
    }
    set desired [expr {max(0.0,$total)*$scale}]
    set additional [expr {$desired-$total}]
    if {$additional > 0} { set_pdnsim_inst_power -inst $name -power $additional }
    puts $f [join [list $name $internal $switching $leakage $total $desired $additional] "\t"]
}
foreach name [dict keys $expected] {
    set kind [[[$::block findInst $name] getMaster] getType]
    if {$kind ni {CORE_ANTENNACELL CORE_WELLTAP CORE_SPACER CORE_FEEDTHROUGH}} {
        error "missing_logic_power:$name:$kind"
    }
}
close $f
puts "IC_ATLAS_IR_INJECTION_POLICY=native_plus_delta_v1"
puts "IC_ATLAS_IR_LOAD_SCALE=$scale"
set_pdnsim_net_voltage -net VDD -voltage 1.8
set_pdnsim_net_voltage -net VSS -voltage 0.0
foreach name {VDD VSS} {
    set sources $::work/$name.loc
    tee -file $::work/$name.log [list analyze_power_grid -net $name -vsrc $sources -voltage_file $::work/$name.csv -error_file $::work/$name.errors]
    write_pg_spice -net $name -vsrc $sources $::work/$name.spice
    ir_contact_sources $name
}
puts "IC_ATLAS_STATIC_IR_COMPLETE=1"
