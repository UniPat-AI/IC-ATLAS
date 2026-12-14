yosys -import
source /app/pdk/setup.tcl
set lib [lindex $::env(LIB_FILES) 0]
read_liberty -lib $lib
read_verilog {*}[glob $::env(RTL_DIR)/jpeg*.v]
hierarchy -check -top jpeg_encoder
set options {}
if {[info exists ::env(BOOTH)] && $::env(BOOTH)==1} { lappend options -booth }
synth -top jpeg_encoder -flatten -noabc {*}$options
if {[info exists ::env(PLAIN_FF)] && $::env(PLAIN_FF)} { dffunmap }
dfflibmap -liberty $lib
set excludes {}
foreach cell $::env(DONT_USE_CELLS) { lappend excludes -dont_use $cell }
foreach cell {sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21oi_2} {
    lappend excludes -dont_use $cell
}
set abc_delay 18000
if {[info exists ::env(ABC_DELAY)]} { set abc_delay $::env(ABC_DELAY) }
abc -liberty $lib {*}$excludes -D $abc_delay -constr /app/flow/abc.constr
clean -purge
hilomap -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
splitnets
clean
check
stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec $::env(RESULT_DIR)/1_synth.v
