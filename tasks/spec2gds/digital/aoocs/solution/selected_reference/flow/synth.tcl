# /app/flow/synth.tcl -- Yosys synthesis of ocs_audio to sky130hd.
# Run: yosys -c /app/flow/synth.tcl
source /app/pdk/setup.tcl
yosys -import

set top     ocs_audio
set lib     [lindex $::env(LIB_FILES) 0]
set out_dir [expr {[info exists ::env(SYN_OUT)] ? $::env(SYN_OUT) : "/app/out"}]
set abc_d   [expr {[info exists ::env(ABC_D)] ? $::env(ABC_D) : 0}]
file mkdir $out_dir

# Exclude cells unsupported by the supplied device-level LVS model.
set lvs_bad {}
foreach c {a2111oi_2 a211oi_4 a21boi_2 a21oi_2 a31o_4 ha_4 o2111a_4 o211a_4 o211ai_4} { lappend lvs_bad sky130_fd_sc_hd__$c }
set dont_use {}
foreach c [concat $::env(DONT_USE_CELLS) $lvs_bad] { lappend dont_use -dont_use $c }

read_liberty -lib $lib
foreach f [lsort [glob /app/src/*.v]] { read_verilog -defer $f }
hierarchy -check -top $top
synth -top $top -flatten -run :fine
opt -purge
techmap
opt -fast -purge
dfflibmap -liberty $lib {*}$dont_use
opt -purge
# ABC_D selects delay-targeted mapping; otherwise use the area mapping script.
set abc_script [expr {[info exists ::env(ABC_SCRIPT)] ? $::env(ABC_SCRIPT) : "/app/flow/abc_amap.abc"}]
if {$abc_d > 0} {
  abc -liberty $lib {*}$dont_use -D $abc_d
} elseif {$abc_script ne ""} {
  abc -liberty $lib {*}$dont_use -script $abc_script
} else {
  abc -liberty $lib {*}$dont_use
}
opt_clean -purge
setattr -mod -unset keep_hierarchy
flatten
opt_clean -purge
setundef -zero
insbuf -buf sky130_fd_sc_hd__buf_1 A X
opt_clean -purge
check -assert
tee -o $out_dir/synth_stat.txt stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec $out_dir/1_synth.v
