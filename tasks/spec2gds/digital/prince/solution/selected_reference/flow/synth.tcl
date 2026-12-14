# /app/flow/synth.tcl -- Yosys synthesis of `prince` to sky130hd.
# Run: yosys -c /app/flow/synth.tcl
# Optional environment overrides: SYN_DEFINES, SYN_ABC_D, SYN_OUT, SYN_CG,
#   SYN_ABC_SCRIPT (default: area-recovery mapping script area.abc; "" = yosys default)

source /app/pdk/setup.tcl

set lib      [lindex $::env(LIB_FILES) 0]
set out      [expr {[info exists ::env(SYN_OUT)] ? $::env(SYN_OUT) : "/app/out/1_synth.v"}]
set abc_d    [expr {[info exists ::env(SYN_ABC_D)] ? $::env(SYN_ABC_D) : ""}]
set use_cg   [expr {[info exists ::env(SYN_CG)] ? $::env(SYN_CG) : 1}]
set defines  [expr {[info exists ::env(SYN_DEFINES)] ? $::env(SYN_DEFINES) : ""}]
set abc_scr  [expr {[info exists ::env(SYN_ABC_SCRIPT)] ? $::env(SYN_ABC_SCRIPT) : "/app/flow/area.abc"}]

# Cells whose GDS layout does not compare clean against the CDL under the
# KLayout LVS deck (split/shared finger topology) are kept out as well.
source /app/flow/lvs_dont_use.tcl
set dont_use {}
foreach c [concat $::env(DONT_USE_CELLS) $lvs_dont_use] { lappend dont_use -dont_use $c }

yosys read_liberty -lib $lib
foreach f [glob /app/src/*.v] {
  yosys read_verilog -defer {*}$defines $f
}
yosys hierarchy -check -top prince
yosys synth -top prince -flatten

# Word-level enables -> integrated clock gates (key/block/state registers).
if {$use_cg} {
  yosys clockgate -pos sky130_fd_sc_hd__dlclkp_1 GATE:CLK:GCLK -min_net_size 8
}

yosys opt -purge
yosys dfflibmap -liberty $lib {*}$dont_use
yosys opt

if {$abc_scr ne ""} {
  yosys abc -liberty $lib {*}$dont_use -script $abc_scr
} elseif {$abc_d ne ""} {
  yosys abc -liberty $lib {*}$dont_use -D $abc_d
} else {
  yosys abc -liberty $lib {*}$dont_use
}
yosys opt_clean -purge

yosys setundef -zero
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys opt_clean -purge

yosys check -assert
yosys tee -o [file rootname $out].stat stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec $out
