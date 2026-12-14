# /app/flow/synth.tcl — Yosys synthesis recipe for cv32e40p_top on sky130hd.
# Run: yosys -c /app/flow/synth.tcl
source /app/pdk/setup.tcl
source /app/flow/common.tcl

set top    cv32e40p_top
set lib    [lindex $::env(LIB_FILES) 0]
set out    /app/out
file mkdir $out
# ABC delay target (ps)
if {[info exists ::env(ABC_CLOCK_PS)]} { set abc_d $::env(ABC_CLOCK_PS) } else { set abc_d 3000 }

set dont_use_args {}
foreach c $::env(DONT_USE_CELLS) { lappend dont_use_args -dont_use $c }

yosys read_liberty -lib -overwrite $lib
set src_dir [expr {[info exists ::env(SRC_DIR)] ? $::env(SRC_DIR) : "/app/src"}]
foreach f [lsort [glob $src_dir/*.v]] {
  yosys read_verilog -sv $f
}
yosys hierarchy -check -top $top
# clock gates: replace the behavioural rv_cg model by the library ICG
if {[info exists ::env(ICG_CELL)]} { set icg $::env(ICG_CELL) } else { set icg sky130_fd_sc_hd__dlclkp_4 }
yosys chtype -map rv_cg $icg
yosys chtype -map rv_sink sky130_fd_sc_hd__nor4_1
# hand-structured read port (rv_rdport): behavioural gate models -> library cells
foreach {m c} {rv_a22oi a22oi_1 rv_nand2 nand2_1 rv_nand4 nand4_1 rv_nor2 nor2_1} {
  yosys chtype -map $m sky130_fd_sc_hd__$c
}
yosys hierarchy -top $top
# adders: parallel-prefix carry network instead of the default
if {[info exists ::env(ADDER)]} { set adder $::env(ADDER) } else { set adder han-carlson }
yosys synth -top $top -flatten -noabc -run :fine
yosys opt -fast -full
yosys memory_map
yosys opt -full
if {$adder eq "default"} {
  yosys techmap
} else {
  yosys techmap -map +/techmap.v -map +/choices/$adder.v
}
yosys opt -fast
yosys synth -top $top -flatten -noabc -run check:
yosys opt -full
yosys opt_clean -purge

# sequential mapping
yosys dfflegalize -cell {$_DFF_P_} 01 -cell {$_DFF_PN0_} 01 -cell {$_DFF_PN1_} 01 -cell {$_DFFE_PP_} 01 -cell {$_DLATCH_P_} x
yosys techmap -map $::env(LATCH_MAP_FILE)
yosys dfflibmap -liberty $lib {*}$dont_use_args
yosys opt -fast

# combinational mapping
if {[info exists ::env(ABC_SCRIPT)]} { set abc_script $::env(ABC_SCRIPT) } else { set abc_script /app/flow/abc_f.script }
yosys abc -D $abc_d -script $abc_script -liberty $lib {*}$dont_use_args
# modules kept apart for mapping (keep_hierarchy, e.g. rv_dec) are merged now
yosys flatten
yosys setundef -zero
yosys splitnets
yosys opt_clean -purge
yosys hilomap -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys opt_clean -purge
yosys check
yosys stat -liberty $lib
if {[info exists ::env(SYNTH_OUT)]} { set synth_out $::env(SYNTH_OUT) } else { set synth_out $out/1_synth.v }
yosys write_verilog -noattr -noexpr -nohex -nodec $synth_out
