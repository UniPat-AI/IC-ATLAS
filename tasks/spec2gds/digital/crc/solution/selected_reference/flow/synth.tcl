# /app/flow/synth.tcl -- Yosys synthesis of lfsr_crc to sky130hd.
# Run: yosys -c /app/flow/synth.tcl
# Knobs (env):
#   SYNTH_OUT   netlist path                                  (/app/out/1_synth.v)
#   SYNTH_MODE  struct = keep the RTL's explicit XOR network: generic synth
#                        without ABC restructuring, then structural cut-based
#                        cell mapping of that exact AIG (&nf)        (default)
#               abc    = classic delay-targeted abc remap (ABC_DELAY ps)
#   ABC_DELAY   ps target for SYNTH_MODE=abc                   (800)
#   ABC_SCRIPT  optional custom abc script file (overrides both modes)
#   SRC_DIR     RTL directory                                  (/app/src)
yosys -import
source /app/pdk/setup.tcl
set lib [lindex $::env(LIB_FILES) 0]
set out [expr {[info exists ::env(SYNTH_OUT)] ? $::env(SYNTH_OUT) : "/app/out/1_synth.v"}]
set dly [expr {[info exists ::env(ABC_DELAY)] ? $::env(ABC_DELAY) : 800}]
set mode [expr {[info exists ::env(SYNTH_MODE)] ? $::env(SYNTH_MODE) : "struct"}]

# platform dont-use list + slow 3-input XORs + low-power/probe special cells
set dont_use $::env(DONT_USE_CELLS)
set fh [open $lib r]
foreach {- c} [regexp -all -inline {cell\s*\(\s*"?(sky130_fd_sc_hd__(?:lpflow|probe|xor3|xnor3)[a-z0-9_]*)} [read $fh]] {
  lappend dont_use $c
}
close $fh
set dont_use_args {}
foreach c [lsort -unique $dont_use] { lappend dont_use_args -dont_use $c }

set src_dir [expr {[info exists ::env(SRC_DIR)] ? $::env(SRC_DIR) : "/app/src"}]
foreach f [lsort [glob $src_dir/*.v]] { read_verilog -defer $f }
read_liberty -lib $lib
hierarchy -check -top lfsr_crc
if {$mode eq "struct"} {
  synth -top lfsr_crc -flatten -noabc
} else {
  synth -top lfsr_crc -flatten
}
opt -purge
dfflibmap -liberty $lib {*}$dont_use_args
opt
if {[info exists ::env(ABC_SCRIPT)]} {
  abc -liberty $lib {*}$dont_use_args -script $::env(ABC_SCRIPT)
} elseif {$mode eq "struct"} {
  set scr [file dirname $out]/abc_struct.scr
  set fh [open $scr w]; puts $fh "strash; &get -n; &nf -R 1000; &put"; close $fh
  abc -liberty $lib {*}$dont_use_args -script $scr
} else {
  abc -liberty $lib {*}$dont_use_args -D $dly
}
opt_clean -purge
hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
setundef -zero
splitnets
opt_clean -purge
check -assert
tee -o [file dirname $out]/synth_stat.txt stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec $out
