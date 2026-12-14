# Synthesize the ternary accumulator into trusted sky130hd cells.
source /app/pdk/setup.tcl
lappend ::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a222oi_1
yosys read_liberty -lib [lindex $::env(LIB_FILES) 0]
yosys read_verilog {*}[glob /app/src/*.v]
yosys hierarchy -check -top tt_um_rejunity_1_58bit
yosys synth -top tt_um_rejunity_1_58bit -flatten -noabc
yosys dfflibmap -liberty [lindex $::env(LIB_FILES) 0]
set excluded {}
foreach cell $::env(DONT_USE_CELLS) {lappend excluded -dont_use $cell}
yosys abc -liberty [lindex $::env(LIB_FILES) 0] {*}$excluded -D 12000
yosys setundef -zero
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys clean -purge
yosys stat -liberty [lindex $::env(LIB_FILES) 0]
yosys check
yosys write_verilog -noattr -noexpr -nohex -nodec /app/out/1_synth.v
