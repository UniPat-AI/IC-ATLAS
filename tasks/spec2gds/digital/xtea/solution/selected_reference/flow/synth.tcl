# /app/flow/synth.tcl -- Yosys synthesis of xtea to sky130hd.
# Run: yosys -c /app/flow/synth.tcl
# Knobs (env): SYN_OUT (netlist path), SYN_ABC (speed|area|default|script file),
#              SYN_ADDER (ks|bk|sk|hc|fa), SYN_ABC_D (abc -D target in ps),
#              SYN_CG (1 = extract clock gates), SYN_SRC (RTL directory)
yosys -import
source /app/pdk/setup.tcl

proc envd {name def} { if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) } ; return $def }

set out    [envd SYN_OUT /app/out/xtea_synth.v]
set abcsel [envd SYN_ABC /app/flow/abc_area2.script]
set adder  [envd SYN_ADDER bk]
set abc_d  [envd SYN_ABC_D 0]
set use_cg [envd SYN_CG 1]

set lib [lindex $::env(LIB_FILES) 0]
set dont_use {}
# Cells whose GDS does not match their CDL under the KLayout LVS deck
# (found with a one-instance-per-cell LVS run); keep them out.
source /app/flow/lvs_avoid.tcl
foreach c [concat $::env(DONT_USE_CELLS) $::lvs_avoid] { lappend dont_use -dont_use $c }

set src [envd SYN_SRC /app/src]
foreach f [lsort [glob $src/*.v]] { read_verilog -defer $f }
read_liberty -lib -overwrite $lib
hierarchy -check -top xtea

set extra {}
switch $adder {
  ks { set extra [list -extra-map /app/flow/lcu_kogge_stone.v] }
  sk { set extra [list -extra-map +/choices/sklansky.v] }
  hc { set extra [list -extra-map +/choices/han-carlson.v] }
  default { set extra {} }
}
synth -flatten -top xtea -run :fine {*}$extra

synth -top xtea -run fine: -noabc {*}$extra
if {$use_cg} {
  clockgate -pos sky130_fd_sc_hd__dlclkp_1 GATE:CLK:GCLK -min_net_size 4
}
renames -wire
opt -purge

if {$adder eq "fa"} {
  extract_fa
  techmap -map $::env(ADDER_MAP_FILE)
  techmap
  opt -fast -purge
}

dfflibmap -liberty $lib {*}$dont_use
opt
setundef -zero

set abc_args [list -liberty $lib {*}$dont_use]
if {$abc_d > 0} { lappend abc_args -D $abc_d }
switch $abcsel {
  speed { lappend abc_args -script /app/flow/abc_speed.script }
  area  { lappend abc_args -script /app/flow/abc_area.script }
  default { if {[file exists $abcsel]} { lappend abc_args -script $abcsel } }
}
# The read port (combinational I/O path) is mapped separately for delay.
set rdmods [select -list-mod A:keep_hierarchy]
if {[llength $rdmods]} {
  set abc_rd [list -liberty $lib {*}$dont_use -script [envd SYN_ABC_RD /app/flow/abc_delay.script]]
  foreach m $rdmods { abc {*}$abc_rd $m }
  abc {*}$abc_args xtea
  flatten
  opt_clean -purge
} else {
  abc {*}$abc_args
}

splitnets
opt_clean -purge
hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
check -assert -mapped
tee -o [file rootname $out].stat stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec $out
