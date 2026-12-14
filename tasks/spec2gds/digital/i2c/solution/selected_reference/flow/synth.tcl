# /app/flow/synth.tcl — Yosys synthesis for i2c_master_axil on sky130hd.
# Run: yosys -c /app/flow/synth.tcl
source /app/pdk/setup.tcl
source /app/flow/lvs_dont_use.tcl

proc envdef {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}

set top      i2c_master_axil
set lib      [lindex $::env(LIB_FILES) 0]
set out_dir  [envdef SYNTH_OUT /app/out]
set abc_d    [envdef ABC_D 1500]
set cg_min   [envdef CG_MIN 1]
set src_list [envdef SRC_FILES [lsort [glob /app/src/*.v]]]
file mkdir $out_dir

yosys read_liberty -lib $lib
foreach f $src_list { yosys read_verilog -defer -sv $f }
yosys hierarchy -check -top $top
yosys synth -top $top -flatten -run :fine
yosys opt -fast -full
yosys memory_map
yosys opt -full
yosys techmap
yosys opt -fast

# FFs sharing an enable get one ICG (queue rows, shift/config registers)
if {$cg_min > 0} {
  # sync resets become D-side logic first, so a reset is never masked by the gate
  # (yosys clockgate would otherwise gate $_SDFFE_ cells on EN alone)
  yosys dfflegalize -cell {$_DFFE_PP_} 01 -cell {$_DFF_P_} 01 -cell {$_DFF_PP0_} 01 -cell {$_DFF_PP1_} 01 \
    -cell {$_DLATCH_P_} x
  yosys opt_dff -nosdff
  yosys opt_expr
  yosys opt_merge
  yosys opt_clean
  yosys clockgate -pos sky130_fd_sc_hd__dlclkp_1 GATE:CLK:GCLK -min_net_size $cg_min
}
yosys opt -purge

# latches (if any) and flip-flops
yosys techmap -map $::env(LATCH_MAP_FILE)
set dfl_dont {}
foreach c $::env(DONT_USE_CELLS) { lappend dfl_dont -dont_use $c }
yosys dfflibmap -liberty $lib {*}$dfl_dont
yosys opt

# combinational mapping
set constr $out_dir/abc.constr
set fh [open $constr w]
puts $fh "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $fh "set_load $::env(ABC_LOAD_IN_FF)"
close $fh
set abc_dont {}
foreach c $::env(DONT_USE_CELLS) { lappend abc_dont -dont_use $c }
yosys abc -liberty $lib -constr $constr -D $abc_d {*}$abc_dont
yosys opt_clean -purge

# constants -> tie cells
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys setundef -zero
yosys splitnets
yosys opt_clean -purge
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys check
yosys stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec $out_dir/1_synth.v
