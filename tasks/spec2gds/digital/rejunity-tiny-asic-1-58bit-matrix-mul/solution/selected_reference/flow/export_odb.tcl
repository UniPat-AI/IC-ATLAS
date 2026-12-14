source /app/pdk/setup.tcl
edb_read_libs
read_db /app/out/6_final.odb
write_verilog /app/out/6_final.v
write_def /app/out/6_final.def
write_cdl -masters /app/pdk/cdl/sky130hd.cdl /app/out/6_final.cdl
