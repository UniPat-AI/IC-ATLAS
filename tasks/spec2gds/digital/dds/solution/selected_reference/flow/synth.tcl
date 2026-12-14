# /app/flow/synth.tcl -- Yosys synthesis for sine_dds on sky130hd
# Run: yosys -c /app/flow/synth.tcl
# Optional env: SYNTH_OUT (netlist path), ABC_D (abc delay target, ps)
source /app/pdk/setup.tcl
# cells whose layout/CDL do not match in the KLayout LVS deck
append ::env(DONT_USE_CELLS) " sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__ha_4 sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4"

set top sine_dds
set out [expr {[info exists ::env(SYNTH_OUT)] ? $::env(SYNTH_OUT) : "/app/out/1_synth.v"}]
set abc_d [expr {[info exists ::env(ABC_D)] ? $::env(ABC_D) : 1000}]
set lib [lindex $::env(LIB_FILES) 0]

set dont_use_args ""
foreach c $::env(DONT_USE_CELLS) { append dont_use_args " -dont_use $c" }

yosys read_liberty -lib -ignore_miss_dir -setattr blackbox $lib
foreach f [glob /app/src/*.v] { yosys read_verilog -defer $f }
yosys hierarchy -check -top $top
set lcu   [expr {[info exists ::env(SYNTH_LCU)] ? $::env(SYNTH_LCU) : "sklansky"}]
set booth [expr {[info exists ::env(SYNTH_BOOTH)] ? $::env(SYNTH_BOOTH) : 0}]
# -nordff keeps registered table indices from being merged into ROM read ports
set nordff [expr {[info exists ::env(SYNTH_NORDFF)] ? $::env(SYNTH_NORDFF) : 1}]
set synth_args [list -top $top -flatten]
if {$nordff} { lappend synth_args -nordff }
if {$booth}  { lappend synth_args -booth }
yosys synth {*}$synth_args -run :fine
yosys opt -purge
# fast carry-lookahead for every $alu/$lcu
if {$lcu ne "ripple"} {
  yosys techmap -map +/techmap.v -map +/choices/$lcu.v
} else {
  yosys techmap
}
yosys opt -fast -purge
yosys opt -fast -full
yosys memory_map
yosys opt -full
yosys techmap
yosys opt -fast
yosys opt_clean -purge

yosys dfflibmap -liberty $lib {*}$dont_use_args
yosys opt

set fp [open /tmp/abc_constr_$top w]
puts $fp "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $fp "set_load $::env(ABC_LOAD_IN_FF)"
close $fp
yosys abc -D $abc_d -liberty $lib -constr /tmp/abc_constr_$top {*}$dont_use_args
yosys opt_clean -purge

yosys setundef -zero
yosys splitnets
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys opt_clean -purge
yosys rename -wire -suffix _reg t:*df*
yosys check
yosys tee -o /app/out/synth_stat.txt stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec $out
