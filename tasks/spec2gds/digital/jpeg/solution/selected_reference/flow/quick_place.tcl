source /app/pdk/setup.tcl
set_thread_count 2
edb_read_lefs
edb_read_libs
read_verilog $::env(RESULT_DIR)/1_synth.v
link_design jpeg_encoder
if {[info exists ::env(CLEAR_BUFFERS)] && $::env(CLEAR_BUFFERS)==1} {
    set buffers {}
    foreach inst [[ord::get_db_block] getInsts] {
        set master [[$inst getMaster] getName]
        if {[string match sky130_fd_sc_hd__buf_* $master] || [string match sky130_fd_sc_hd__clkbuf_* $master]} {
            lappend buffers [$inst getName]
        }
    }
    remove_buffers $buffers
}
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
initialize_floorplan -utilization 40 -core_space 12 -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers met3 -ver_layers met2
global_placement -density 0.50 -pad_left 1 -pad_right 1
estimate_parasitics -placement
repair_design -slew_margin 15 -cap_margin 15
detailed_placement
estimate_parasitics -placement
write_db $::env(RESULT_DIR)/quick_place.odb
read_sdc /etc/ic_atlas/measure.sdc
report_worst_slack -max
report_checks -path_delay max -group_path_count 5 -format full_clock_expanded > $::env(RESULT_DIR)/placed_timing.rpt
report_design_area
