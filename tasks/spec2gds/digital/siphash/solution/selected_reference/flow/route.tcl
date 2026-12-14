# Detailed routing and finishing; invoked from flow.tcl in a fresh process.
source /app/pdk/setup.tcl
source /app/flow/common.tcl
proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}
set OUTDIR  [envd FLOW_OUT /app/out]
set THREADS [envd FLOW_THREADS 8]
set_thread_count $THREADS
edb_read_libs
read_db $OUTDIR/5_1_grt.odb
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
source $::env(PLATFORM_DIR)/fastroute.tcl

set drt_args [list -output_drc $OUTDIR/5_route_drc.rpt -droute_end_iter 64 -verbose 1 -drc_report_iter_step 5]
detailed_route {*}$drt_args
# post-route antenna repair: jumpers/diodes on the real wiring, then ECO reroute
set iter 0
while {[check_antennas] > 0 && $iter < 3} {
  repair_antennas -ratio_margin 10
  detailed_route {*}$drt_args
  incr iter
}
check_antennas -report_file $OUTDIR/antenna.rpt

source /app/flow/pinmetal.tcl
add_pin_metal

filler_placement $::env(FILL_CELLS)
global_connect
check_placement -verbose

write_db $OUTDIR/6_final.odb
