# Technology-map the RV32I core to trusted sky130hd cells.

source /app/pdk/setup.tcl
set rtl_dir /app/src
set out_dir /app/out
if {[info exists ::env(EDB_RTL_DIR)]} { set rtl_dir $::env(EDB_RTL_DIR) }
if {[info exists ::env(EDB_OUT_DIR)]} { set out_dir $::env(EDB_OUT_DIR) }
file mkdir $out_dir
yosys -import
read_liberty -lib {*}$::env(LIB_FILES)
read_verilog {*}[glob $rtl_dir/*.v]
hierarchy -check -top serv_synth_wrapper
synth -top serv_synth_wrapper -flatten -noabc
dffunmap
dfflibmap -liberty [lindex $::env(LIB_FILES) 0]
set abc_script /app/flow/abc.script
if {[info exists ::env(EDB_ABC_SCRIPT)]} { set abc_script $::env(EDB_ABC_SCRIPT) }
abc -liberty [lindex $::env(LIB_FILES) 0] -script $abc_script -dont_use sky130_fd_sc_hd__lpflow* -dont_use sky130_fd_sc_hd__probe* -dont_use sky130_fd_sc_hd__a21oi_2 -dont_use sky130_fd_sc_hd__a21oi_4 -dont_use sky130_fd_sc_hd__a21boi_2 -dont_use sky130_fd_sc_hd__a21boi_4 -dont_use sky130_fd_sc_hd__a211oi_2 -dont_use sky130_fd_sc_hd__a211oi_4 -dont_use sky130_fd_sc_hd__a2111oi_2 -dont_use sky130_fd_sc_hd__a2111oi_4
hilomap -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
setundef -zero
splitnets
clean -purge
check
stat -liberty [lindex $::env(LIB_FILES) 0]
write_verilog -noattr -noexpr -nohex -nodec $out_dir/1_synth.v
