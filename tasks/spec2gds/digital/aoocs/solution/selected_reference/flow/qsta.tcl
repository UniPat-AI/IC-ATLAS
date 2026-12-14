# quick pre-layout STA of the synthesized netlist under measure.sdc
source /app/pdk/setup.tcl
edb_read_lefs
edb_read_libs
read_verilog [expr {[info exists ::env(QNET)] ? $::env(QNET) : "/app/out/1_synth.v"}]
link_design ocs_audio
read_sdc /etc/ic_atlas/measure.sdc
report_checks -path_delay max -group_path_count 12 -format end
report_worst_slack -max
report_checks -path_delay max -fields {fanout cap slew} -digits 2
