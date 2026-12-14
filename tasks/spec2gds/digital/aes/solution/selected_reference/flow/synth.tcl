# /app/flow/synth.tcl -- Yosys synthesis for aes on sky130hd.
# Run: yosys -c /app/flow/synth.tcl
source /app/pdk/setup.tcl

proc envd {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}

set top    aes
set lib    [lindex $::env(LIB_FILES) 0]
set srcdir [envd SYN_SRC /app/src]
set outdir [envd SYN_OUT /app/out]
file mkdir $outdir

set dont_use_args {}
foreach c $::env(DONT_USE_CELLS) { lappend dont_use_args -dont_use $c }
# cells whose GDS device topology differs from their CDL subcircuit (KLayout LVS mismatch)
foreach c {a2111oi_2 a211oi_4 a21boi_2 a21oi_2 a31o_4 ha_4 o2111a_4 o211a_4 o211ai_4} {
  lappend dont_use_args -dont_use sky130_fd_sc_hd__$c
}

# standard cells instantiated in the RTL (clock gates) are black boxes
yosys read_liberty -lib $lib
foreach f [lsort [glob $srcdir/*.v]] {
  yosys read_verilog -defer $f
}
yosys hierarchy -check -top $top
# The S-boxes in src/aes_sbox.v are already mapped to library cells.
yosys synth -top $top -flatten
yosys opt -purge

# flops
yosys dfflibmap -liberty $lib {*}$dont_use_args
yosys opt

# combinational mapping (area-oriented; timing is repaired after placement)
yosys abc -script [envd TOP_ABC_SCRIPT /app/flow/abc_top.scr] -liberty $lib {*}$dont_use_args
yosys setattr -mod -unset keep_hierarchy *
yosys flatten
yosys opt_clean -purge

yosys setundef -zero
yosys splitnets
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys opt_clean -purge
yosys check
yosys tee -o $outdir/synth_stat.txt stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec $outdir/1_synth.v
