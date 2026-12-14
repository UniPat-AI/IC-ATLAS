# Authored placement, clock-tree, routing, and extraction stages.
if {![info exists ::env(SETUP_PERIOD)]} { set ::env(SETUP_PERIOD) 4.5 }
if {![info exists ::env(CTS_CLUSTER_SIZE)]} { set ::env(CTS_CLUSTER_SIZE) 60 }
if {![info exists ::env(CTS_CLUSTER_DIAMETER)]} { set ::env(CTS_CLUSTER_DIAMETER) 100 }
source /app/flow/physical.tcl
