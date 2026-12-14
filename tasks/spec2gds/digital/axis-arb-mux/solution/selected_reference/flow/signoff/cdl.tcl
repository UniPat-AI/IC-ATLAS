source /app/pdk/setup.tcl
edb_read_libs
read_db /app/out/6_final.odb
write_cdl -masters $::env(PLATFORM_DIR)/cdl/sky130hd.cdl /app/out/6_final.cdl
