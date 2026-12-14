source /app/pdk/setup.tcl
set_thread_count 4
edb_read_lefs
edb_read_libs
read_db $::env(DB_PATH)
drt::check_drc -output_file $::env(DRC_REPORT)
puts "DRC_REPORT_BYTES [file size $::env(DRC_REPORT)]"
