# /app/flow/synth.tcl — Yosys synthesis recipe for chacha on sky130hd.
# Environment knobs (with defaults): SYN_OUT, ABC_SCRIPT, ABC_PERIOD_PS
yosys -import
source /app/pdk/setup.tcl
set src_dir /app/src
if {[info exists ::env(RTL_DIR)]} { set src_dir $::env(RTL_DIR) }
set out [expr {[info exists ::env(SYN_OUT)] ? $::env(SYN_OUT) : "/app/out/1_synth.v"}]
set abc_script [expr {[info exists ::env(ABC_SCRIPT)] ? $::env(ABC_SCRIPT) : "/app/flow/abc_area.script"}]
set period_ps [expr {[info exists ::env(ABC_PERIOD_PS)] ? $::env(ABC_PERIOD_PS) : 6000}]
set lib [lindex $::env(LIB_FILES) 0]

read_liberty -overwrite -setattr liberty_cell -setattr blackbox -lib $lib
foreach f [lsort [glob $src_dir/*.v]] { read_verilog $f }
# map scan-mux flops before elaboration so parameterised instances are visible
techmap -map /app/flow/map/sdff_map.v
hierarchy -check -top chacha
# again for the gate primitives inside parameter-derived modules (chacha_add32 #(0))
techmap -map /app/flow/map/sdff_map.v
synth -top chacha -flatten -extra-map /OpenROAD-flow-scripts/flow/platforms/common/lcu_kogge_stone.v -run :fine
opt -purge
# adders: use yosys alumacc's result; do not extract FA cells (abc gets to restructure)
synth -top chacha -flatten -extra-map /OpenROAD-flow-scripts/flow/platforms/common/lcu_kogge_stone.v -run fine:check
opt -purge

# flops
dfflegalize -cell \$_DFF_P_ 01 -cell \$_DFF_PP0_ r -cell \$_DFF_PP1_ r
dfflibmap -liberty $lib -dont_use sky130_fd_sc_hd__dfxbp_1
opt

# ABC mapping
set dont_use_args {}
source /app/flow/dont_use_extra.tcl
foreach c [concat $::env(DONT_USE_CELLS) $extra_dont_use] { lappend dont_use_args -dont_use $c }
foreach c {sky130_fd_sc_hd__clkbuf_1 sky130_fd_sc_hd__clkinv_1 sky130_fd_sc_hd__clkinvlp_2} { lappend dont_use_args -dont_use $c }
set constr /tmp/abc_[pid].constr
set f [open $constr w]
puts $f "set_driving_cell $::env(ABC_DRIVER_CELL)\nset_load $::env(ABC_LOAD_IN_FF)"
close $f
if {$abc_script eq "default"} {
  abc -liberty $lib -constr $constr -D $period_ps {*}$dont_use_args
} else {
  abc -script $abc_script -liberty $lib -constr $constr -D $period_ps {*}$dont_use_args -showtmp
}
opt_clean -purge
hilomap -singleton -hicell sky130_fd_sc_hd__conb_1 HI -locell sky130_fd_sc_hd__conb_1 LO
setundef -zero
splitnets
opt_clean -purge
tee -o [file rootname $out].stat stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec $out
