source /app/pdk/setup.tcl
set result $::env(RESULT_DIR)
edb_read_lefs
edb_read_libs
read_db $result/6_final.odb
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
read_spef $result/6_final.spef
report_checks -path_delay min_max -format full_clock_expanded -group_path_count 10 > $result/extracted_timing.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $result/extracted_drv.rpt
report_design_area
report_worst_slack -max
report_worst_slack -min
report_power
