set end_iteration 50
if {[info exists ::env(DROUTE_END)]} { set end_iteration $::env(DROUTE_END) }
foreach net [[ord::get_db_block] getNets] {
    if {![$net isSpecial] && [$net getSigType] in {POWER GROUND} &&
        [llength [$net getITerms]] == 0 && [llength [$net getBTerms]] == 0} {
        delete_net [$net getName]
    }
}
detailed_route -output_drc $result/route_drc.rpt -drc_report_iter_step 1 -droute_end_iter $end_iteration
