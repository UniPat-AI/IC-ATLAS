# Yosys synthesis for wb_adapter on sky130hd.
source /app/pdk/setup.tcl
set lib [lindex $::env(LIB_FILES) 0]
proc knob {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}
set out [knob OUT_DIR /app/out]
set src [knob SRC_DIR /app/src]
file mkdir $out

set dont_use {}
foreach c $::env(DONT_USE_CELLS) { lappend dont_use -dont_use $c }

foreach f [glob $src/*.v] { yosys read_verilog -defer -sv $f }
yosys read_liberty -lib $lib
yosys hierarchy -check -top wb_adapter
# RTL select-register helpers become scan flops before generic optimization
yosys techmap -map /app/flow/sdff_map.v wb_adapter/t:wb_adapter_*
yosys synth -top wb_adapter -flatten
yosys opt -full
# keep enable flops as DFFE (mapped onto the scan-mux flop), everything else plain DFF
yosys dfflegalize -cell {$_DFF_P_} 01 -cell {$_DFFE_PN_} 01 -cell {$_DFFE_PP_} 01
yosys techmap -map /app/flow/sdff_map.v
yosys dfflibmap -liberty $lib {*}$dont_use
yosys opt
yosys abc -liberty $lib {*}$dont_use
yosys opt_clean -purge
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys setundef -zero
yosys splitnets
yosys opt_clean -purge
yosys check -assert
yosys tee -o $out/synth_stat.txt stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec $out/1_synth.v
