# /app/flow/proxy.tcl -- quick placement-level PPA estimate of a synthesized
# netlist (no CTS/route).  Run: NET=<netlist.v> openroad -exit proxy.tcl
source /app/pdk/setup.tcl
set_thread_count 1
edb_read_lefs
edb_read_libs
read_verilog $::env(NET)
link_design xtea
read_sdc /app/constraint.sdc
set pcp [expr {[info exists ::env(PROXY_CP)] ? $::env(PROXY_CP) : 5.0}]
create_clock -name core_clock -period $pcp [get_ports clk]
set_input_delay 1.3 -clock core_clock [lsearch -inline -all -not -exact [all_inputs] [get_ports clk]]
set_output_delay 1.3 -clock core_clock [all_outputs]
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
source /app/flow/lvs_avoid.tcl
set_dont_use $::lvs_avoid
initialize_floorplan -utilization 50 -aspect_ratio 1 -core_space 2 -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
remove_buffers

global_placement -density 0.6 -skip_io
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
global_placement -density 0.6 -skip_initial_place
estimate_parasitics -placement
repair_design
set wns0 [sta::worst_slack -max]
set a00 [rsz::design_area]
repair_timing -setup -skip_pin_swap
set a0 [rsz::design_area]
set wns [sta::worst_slack -max]
puts [format "PROXY raw: area %.1f cp %.3f  repaired: area %.1f cp %.3f" [expr {$a00*1e12}] [expr {$pcp - $wns0}] [expr {$a0*1e12}] [expr {$pcp - $wns}]]
report_power
