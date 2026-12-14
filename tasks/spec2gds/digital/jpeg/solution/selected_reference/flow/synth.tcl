# Authored flat synthesis with explicit carry-save full adders.

yosys -import
source /app/pdk/setup.tcl
set lib [lindex $::env(LIB_FILES) 0]
read_liberty -lib $lib
read_verilog /app/src/jpeg_dot.v /app/src/jpeg_constants.v /app/src/jpeg_encoder.v
hierarchy -check -top jpeg_encoder
yosys proc
opt
techmap -map /app/flow/fa_map.v
synth -top jpeg_encoder -flatten -noabc
dffunmap
dfflibmap -liberty $lib
set excludes {}
foreach cell $::env(DONT_USE_CELLS) { lappend excludes -dont_use $cell }
foreach cell {sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4} {
    lappend excludes -dont_use $cell
}
abc -liberty $lib {*}$excludes -D 4000 -constr /app/flow/abc.constr
clean -purge
hilomap -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
splitnets
clean
check
stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec /app/out/1_synth.v
write_json /app/out/1_synth.json
