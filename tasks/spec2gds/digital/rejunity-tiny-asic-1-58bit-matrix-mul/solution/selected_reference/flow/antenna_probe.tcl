source /app/pdk/setup.tcl
edb_read_libs
read_db /app/out/6_final.odb
set count [check_antennas -report_file /app/out/antenna_probe.rpt]
puts "Antenna result: <$count>"
