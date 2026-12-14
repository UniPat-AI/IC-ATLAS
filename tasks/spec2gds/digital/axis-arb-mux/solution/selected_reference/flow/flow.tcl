# /app/flow/flow.tcl -- OpenROAD place & route for axis_arb_mux on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl
# Reads the netlist written by /app/flow/synth.tcl and writes /app/out/6_final.*
#
# Knobs (environment, all optional):
#   FLOW_NETLIST   input netlist          (/app/out/1_synth.v)
#   FLOW_OUT       output directory       (/app/out)
#   FLOW_DIE       die edge, um           (square die)
#   FLOW_CORE_MARGIN core-to-die margin, um
#   FLOW_DENSITY   global placement target density
#   FLOW_CTS       1 = build a clock tree, 0 = clock routed as a plain net
#   FLOW_REPAIR_TIMING 1 = run repair_timing -setup after placement / grt
#   FLOW_SDC       SDC used to drive optimisation (/app/constraint.sdc)
#   FLOW_RT_ARGS   extra repair_timing -setup arguments
#   FLOW_RECOVER   repair_timing -recover_power percentage (0 = off)
#   FLOW_PIN_ARGS  extra place_pins arguments
#   FLOW_GPL_ARGS  extra global_placement arguments (second pass)

source /app/pdk/setup.tcl

proc knob {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}

set top        axis_arb_mux
set netlist    [knob FLOW_NETLIST /app/out/1_synth.v]
set outdir     [knob FLOW_OUT /app/out]
set die        [knob FLOW_DIE 41]
set margin     [knob FLOW_CORE_MARGIN 2]
set density    [knob FLOW_DENSITY 0.75]
set do_cts     [knob FLOW_CTS 0]
set do_rt      [knob FLOW_REPAIR_TIMING 1]
set sdc        [knob FLOW_SDC /app/constraint.sdc]
set threads    [knob FLOW_THREADS 1]
set rt_args    [knob FLOW_RT_ARGS "-skip_buffering -skip_gate_cloning -skip_buffer_removal"]
set recover    [knob FLOW_RECOVER 0]
set pin_args   [knob FLOW_PIN_ARGS "-min_distance 1 -min_distance_in_tracks"]
set gpl_args   [knob FLOW_GPL_ARGS ""]
set_thread_count $threads
file mkdir $outdir

# ---------------------------------------------------------------- load
edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design $top
read_sdc $sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)

# ---------------------------------------------------------------- constants
# Yosys maps constant outputs to conb_1 tie cells. Their HI/LO pins are
# shorted to the rails inside the cell (no devices), which device-level LVS
# cannot match against separate top-level ports. Replace each tie by a real
# gate fed by rst and ~rst:  nand2(r, ~r) = 1,  nor2(r, ~r) = 0.
# rst is static in operation, so these gates never toggle.
proc replace_tie_cells {} {
  set ties [get_cells -quiet -filter "ref_name == sky130_fd_sc_hd__conb_1"]
  if {[llength $ties] == 0} return
  make_instance tie_rstb sky130_fd_sc_hd__inv_1
  set rbn [make_net tie_rstb_n]
  connect_pin rst tie_rstb/A
  connect_pin $rbn tie_rstb/Y
  set k 0
  foreach inst $ties {
    set iname [get_full_name $inst]
    foreach {pn cell} {HI sky130_fd_sc_hd__nand2_1 LO sky130_fd_sc_hd__nor2_1} {
      set net [get_nets -of_objects [get_pins $iname/$pn]]
      if {[catch {get_full_name $net} nname]} continue
      disconnect_pin $nname $iname/$pn
      set g tie_g$k
      incr k
      make_instance $g $cell
      connect_pin rst $g/A
      connect_pin $rbn $g/B
      connect_pin $nname $g/Y
    }
    delete_instance $iname
  }
  puts "replaced [llength $ties] tie cells by $k gates"
}
replace_tie_cells

# ---------------------------------------------------------------- floorplan
initialize_floorplan -site $::env(PLACE_SITE) \
  -die_area [list 0 0 $die $die] \
  -core_area [list $margin $margin [expr {$die - $margin}] [expr {$die - $margin}]]
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) {*}$pin_args -random
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------------------------------------------------------- placement
global_placement -density $density -skip_io
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) {*}$pin_args
global_placement -density $density {*}$gpl_args
estimate_parasitics -placement
repair_design
detailed_placement
optimize_mirroring
check_placement

# ---------------------------------------------------------------- clock
if {$do_cts} {
  clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_4 \
    -buf_list {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8}
  set_propagated_clock [all_clocks]
  estimate_parasitics -placement
  repair_clock_nets
  detailed_placement
} else {
  set_propagated_clock [all_clocks]
}
estimate_parasitics -placement
if {$do_rt} {
  repair_timing -setup {*}$rt_args
}
if {$recover > 0} {
  repair_timing -recover_power $recover
}
repair_timing -hold
detailed_placement
check_placement

# ---------------------------------------------------------------- route
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 30
estimate_parasitics -global_routing
if {$do_rt} {
  repair_timing -setup {*}$rt_args
  global_route -start_incremental
  detailed_placement
  global_route -end_incremental
}
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
detailed_placement
check_placement

detailed_route -output_drc $outdir/5_route_drc.rpt -verbose 0
set ant [check_antennas -report_file $outdir/antenna.rpt]
if {$ant} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
  detailed_route -output_drc $outdir/5_route_drc.rpt -verbose 0
  check_antennas -report_file $outdir/antenna.rpt
}

# ---------------------------------------------------------------- pin patches
# The router stops short of the centre of each I/O pin, where the GDS label
# sits, and unused inputs get no metal at all. Add drawing metal equal to each
# pin shape to the net's wire so every top-level label lands on its net.
proc patch_io_pins {} {
  set block [ord::get_db_block]
  set enc [odb::new_dbWireEncoder]
  set n 0
  foreach bt [$block getBTerms] {
    set net [$bt getNet]
    if {[$net getSigType] ne "SIGNAL" && [$net getSigType] ne "CLOCK"} continue
    set wire [$net getWire]
    if {$wire eq "NULL"} { set wire [odb::dbWire_create $net] }
    foreach bp [$bt getBPins] {
      foreach box [$bp getBoxes] {
        set lay [$box getTechLayer]
        set x0 [$box xMin]; set x1 [$box xMax]; set y0 [$box yMin]; set y1 [$box yMax]
        set tmp [odb::dbNet_create $block "__pinpatch_$n"]
        set tw [odb::dbWire_create $tmp]
        $enc begin $tw
        $enc newPath $lay ROUTED
        if {$x1 - $x0 == [$lay getWidth]} {
          set xc [expr {($x0 + $x1) / 2}]
          $enc addPoint $xc $y0 0
          $enc addPoint $xc $y1 0
        } else {
          set yc [expr {($y0 + $y1) / 2}]
          $enc addPoint $x0 $yc 0
          $enc addPoint $x1 $yc 0
        }
        $enc end
        $wire append $tw
        odb::dbNet_destroy $tmp
        incr n
      }
    }
  }
  puts "patched $n pin shapes"
}
patch_io_pins

# ---------------------------------------------------------------- finish
filler_placement $::env(FILL_CELLS)
check_placement
global_connect

write_db $outdir/6_final.odb
write_def $outdir/6_final.def
write_verilog $outdir/6_final.v
write_verilog -include_pwr_gnd $outdir/6_final_pwr.v
puts "FLOW DONE"
