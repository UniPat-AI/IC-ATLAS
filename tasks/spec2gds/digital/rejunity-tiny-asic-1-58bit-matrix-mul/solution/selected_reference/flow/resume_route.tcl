source /app/pdk/setup.tcl
set_thread_count 4
edb_read_libs
read_db /app/out/6_final.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
set_dont_use $::env(DONT_USE_CELLS)
remove_fillers
source /app/flow/finish.tcl
