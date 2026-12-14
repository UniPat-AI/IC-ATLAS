# /app/flow/synth.tcl -- Yosys synthesis for EF_QSPI_XIP_CTRL (sky130hd)
# Run: yosys -c /app/flow/synth.tcl
source /app/pdk/setup.tcl

set top     EF_QSPI_XIP_CTRL
set lib     [lindex $::env(LIB_FILES) 0]
set out     /app/out/1_synth.v
if {[info exists ::env(SYNTH_OUT)]} { set out $::env(SYNTH_OUT) }
# ABC: fraig/scorr, resyn2-style rewriting, dch + standard-cell mapping, then
# a second dch + mapping pass on the mapped netlist (abc.scr)
set abc_script [file join [file dirname [info script]] abc.scr]
if {[info exists ::env(ABC_SCRIPT)]} { set abc_script $::env(ABC_SCRIPT) }

set dont_use {}
# a21oi_2: its layout folds the series nfet stack, which fails klayout LVS
set ::env(DONT_USE_CELLS) [concat $::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2]
# 4-input or/nor: slow, and the mapper overuses them on the decode paths
set extra_dont_use {sky130_fd_sc_hd__or4_* sky130_fd_sc_hd__or4b_* sky130_fd_sc_hd__or4bb_*
                    sky130_fd_sc_hd__nor4_* sky130_fd_sc_hd__nor4b_* sky130_fd_sc_hd__nor4bb_*}
if {[info exists ::env(EXTRA_DONT_USE)]} { set extra_dont_use $::env(EXTRA_DONT_USE) }
set ::env(DONT_USE_CELLS) [concat $::env(DONT_USE_CELLS) $extra_dont_use]
foreach c $::env(DONT_USE_CELLS) { lappend dont_use -dont_use $c }

yosys read_liberty -lib -overwrite $lib
set rtl [glob /app/src/*.v]
if {[info exists ::env(RTL_FILES)]} { set rtl $::env(RTL_FILES) }
foreach f $rtl { yosys read_verilog -defer $f }
yosys hierarchy -check -top $top
yosys synth -top $top -flatten
yosys opt -purge
yosys dfflibmap -liberty $lib {*}$dont_use
yosys opt
set abc_opts {}
if {$abc_script ne ""} { lappend abc_opts -script $abc_script }
if {[info exists ::env(ABC_D)]} { lappend abc_opts -D $::env(ABC_D) }
yosys abc -liberty $lib {*}$dont_use {*}$abc_opts
yosys opt_clean -purge
yosys setundef -zero
yosys splitnets
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys opt_clean -purge
yosys check
set stat_out /app/out/synth_stat.txt
if {[info exists ::env(SYNTH_STAT)]} { set stat_out $::env(SYNTH_STAT) }
yosys tee -o $stat_out stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec $out
