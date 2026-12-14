source /app/pdk/setup.tcl
edb_read_libs
read_db /app/out/6_final.odb
puts [info body check_antennas]
set n [check_antennas]
puts "RETURN: $n"
puts "COUNT: [ant::antenna_violation_count]"
