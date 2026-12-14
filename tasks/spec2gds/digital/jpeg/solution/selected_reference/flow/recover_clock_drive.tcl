read_spef $input_dir/6_final.spef
set block [ord::get_db_block]
set setup_floor [expr {[sta::worst_slack -max]-0.0002}]
set hold_floor [expr {max(0.20,[sta::worst_slack -min]-0.01)}]
set slew_floor [expr {min(0.01,max(0.0,0.8*[sta::max_slew_check_slack]))}]
set capacitance_floor [expr {min(0.0003,max(0.0,0.8*[sta::max_capacitance_check_slack]))}]
puts "Clock-recovery margins: setup $setup_floor, hold $hold_floor, slew $slew_floor, cap $capacitance_floor"
set names {}
foreach inst [$block getInsts] {
    if {[regexp {sky130_fd_sc_hd__clkbuf_(4|8|16)$} [[$inst getMaster] getName]]} {
        lappend names [$inst getName]
    }
}
set kept 0
foreach name [lsort $names] {
    set inst [$block findInst $name]
    set old [[$inst getMaster] getName]
    regexp {_([0-9]+)$} $old -> drive
    foreach strength {2 4 8} {
        if {$strength >= $drive} { continue }
        set target sky130_fd_sc_hd__clkbuf_$strength
        replace_cell $name $target
        set setup [sta::worst_slack -max]
        set hold [sta::worst_slack -min]
        if {$setup >= $setup_floor && $hold >= $hold_floor &&
            [sta::max_slew_check_slack] >= $slew_floor &&
            [sta::max_capacitance_check_slack] >= $capacitance_floor} {
            puts "Recovered clock drive $name: $old -> $target; setup $setup, hold $hold"
            incr kept
            break
        }
        replace_cell $name $old
    }
}
puts "Recovered $kept clock buffers"
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
report_check_types -max_slew -max_capacitance -max_fanout -violators > $result/recovery_drv.rpt
