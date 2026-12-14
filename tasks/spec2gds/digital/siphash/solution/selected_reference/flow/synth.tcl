# /app/flow/synth.tcl — Yosys synthesis for siphash on sky130hd.
# Run: yosys -c /app/flow/synth.tcl
source /app/pdk/setup.tcl
source /app/flow/common.tcl

proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}

set OUT     [envd SYN_OUT /app/out/1_synth.v]
set ABC_D   [envd SYN_ABC_D 1500]
set ADDER   [envd SYN_ADDER bk]
set ABC_SCR [envd SYN_ABC_SCRIPT ""]
set LIB     [lindex $::env(LIB_FILES) 0]

set dont_use_args ""
foreach c $::env(DONT_USE_CELLS) { append dont_use_args " -dont_use $c" }

yosys read_liberty -lib $LIB
foreach f [lsort [glob [envd SYN_SRC /app/src]/*.v]] { yosys read_verilog -defer $f }
yosys hierarchy -check -top siphash
# carry network architecture for $lcu (default techmap is Brent-Kung)
switch $ADDER {
  ks { yosys synth -top siphash -flatten -noabc -extra-map +/choices/kogge-stone.v }
  sk { yosys synth -top siphash -flatten -noabc -extra-map +/choices/sklansky.v }
  hc { yosys synth -top siphash -flatten -noabc -extra-map +/choices/han-carlson.v }
  default { yosys synth -top siphash -flatten -noabc }
}
yosys opt -purge
yosys dfflibmap -liberty $LIB {*}$dont_use_args
yosys opt
if {$ABC_SCR eq ""} { set ABC_SCR /app/flow/abc/map_d.scr.in }
set fh [open $ABC_SCR r]; set tmpl [read $fh]; close $fh
set scr [string map [list @D@ $ABC_D] $tmpl]
set tmpdir [file dirname $OUT]
set fh [open $tmpdir/abc.scr w]; puts $fh $scr; close $fh
set fh [open $tmpdir/abc.constr w]
puts $fh "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $fh "set_load 0.005"
close $fh
# the read path modules (keep_hierarchy, if present) carry both boundary
# delays: map them for minimum delay, everything else with the normal
# target, then flatten. Not merging afterwards keeps their per-slice decoders.
set RD_D [envd SYN_RD_D 300]
# (a failed select -assert aborts yosys, so look for the attribute in the sources)
set has_kh 0
foreach f [glob [envd SYN_SRC /app/src]/*.v] {
  set fh [open $f r]; if {[string first keep_hierarchy [read $fh]] >= 0} { set has_kh 1 }; close $fh
}
if {$has_kh} {
  set fh [open $tmpdir/abc_rd.scr w]; puts $fh [string map [list @D@ $RD_D] $tmpl]; close $fh
  yosys abc -script $tmpdir/abc_rd.scr -constr $tmpdir/abc.constr -liberty $LIB {*}$dont_use_args A:keep_hierarchy
  yosys abc -script $tmpdir/abc.scr -constr $tmpdir/abc.constr -liberty $LIB {*}$dont_use_args siphash
  yosys setattr -mod -unset keep_hierarchy A:keep_hierarchy
  yosys flatten
} else {
  yosys abc -script $tmpdir/abc.scr -constr $tmpdir/abc.constr -liberty $LIB {*}$dont_use_args
}
# hand-instantiated cells (read path) must respect the dont-use list too
foreach c $::env(DONT_USE_CELLS) { yosys select -assert-none t:$c }
yosys setundef -zero
yosys splitnets
yosys opt_clean -purge
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys check
yosys tee -o [file rootname $OUT].stat stat -liberty $LIB
yosys write_verilog -noattr -noexpr -nohex -nodec $OUT
