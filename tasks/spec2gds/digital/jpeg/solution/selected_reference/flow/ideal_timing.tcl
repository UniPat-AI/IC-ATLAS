source /app/pdk/setup.tcl
edb_read_lefs
edb_read_libs
read_verilog $::env(RESULT_DIR)/1_synth.v
link_design jpeg_encoder
read_sdc /etc/ic_atlas/measure.sdc
report_worst_slack -max
report_checks -path_delay max -group_path_count 3 -format full_clock_expanded > $::env(RESULT_DIR)/ideal_timing.rpt
report_design_area
