# /app/flow/synth.tcl — Yosys synthesis for uart on sky130hd.
# Run: yosys -c /app/flow/synth.tcl
# Knobs (env, optional): OUT_DIR (default /app/out), ABC_D (ps delay target),
#                        ABC_SCRIPT (default /app/flow/abc.abc),
#                        SRC_FILE (default /app/src/uart.v),
#                        ICG_CELL (default sky130_fd_sc_hd__dlclkp_1)
source /app/pdk/setup.tcl
source /app/flow/dont_use.tcl

proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}

set out_dir [envd OUT_DIR /app/out]
set abc_d   [envd ABC_D 400]
set src     [envd SRC_FILE /app/src/uart.v]
file mkdir $out_dir
set lib [lindex $::env(LIB_FILES) 0]

set dont_use_args {}
foreach c $::env(DONT_USE_CELLS) { lappend dont_use_args -dont_use $c }

yosys read_liberty -lib $lib
yosys read_verilog -defer $src
yosys hierarchy -check -top uart
# Clock gates: the behavioural uart_icg becomes the library ICG cell.
yosys chtype -map uart_icg [envd ICG_CELL sky130_fd_sc_hd__dlclkp_1] uart
yosys hierarchy -check -top uart
yosys synth -top uart -flatten -run :fine
yosys opt -full
yosys synth -top uart -run fine:check
yosys opt_clean -purge

# sequential mapping
yosys dfflegalize -cell {$_DFF_P_} 01 -cell {$_DFF_PP0_} 01 -cell {$_DFF_PP1_} 01
yosys dfflibmap -liberty $lib {*}$dont_use_args
yosys opt

# combinational mapping
set constr [file join $out_dir abc.constr]
set fh [open $constr w]
puts $fh "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $fh "set_load $::env(ABC_LOAD_IN_FF)"
close $fh
set abc_script [envd ABC_SCRIPT /app/flow/abc.abc]  ;# "none" -> yosys default script
if {$abc_script ne "none"} {
  yosys abc -liberty $lib -constr $constr -D $abc_d -script $abc_script {*}$dont_use_args
} else {
  yosys abc -liberty $lib -constr $constr -D $abc_d {*}$dont_use_args
}
yosys opt_clean -purge

# tie constants, legalize
yosys setundef -zero
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys splitnets
yosys opt_clean -purge
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys check -assert
yosys tee -o [file join $out_dir synth_stat.txt] stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec [file join $out_dir 1_synth.v]
