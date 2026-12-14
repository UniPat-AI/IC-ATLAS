puts [info commands drt::*]
foreach cmd [info commands drt::*] {
    if {[string match *step* $cmd] || [string match *drc* $cmd]} {
        if {[llength [info procs $cmd]]} { puts "$cmd [info args $cmd]\n[info body $cmd]" }
    }
}
foreach cmd {check_antennas check_power_grid design_is_routed repair_antennas global_route} {
    puts "$cmd [info args $cmd]\n[info body $cmd]"
}
