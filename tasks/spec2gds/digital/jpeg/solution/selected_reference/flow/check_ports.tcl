source /app/pdk/setup.tcl
edb_read_lefs
edb_read_libs
read_db /app/out/5_global.odb
write_verilog /app/out/5_global.v
