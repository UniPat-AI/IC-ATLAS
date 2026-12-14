source /app/pdk/setup.tcl
set result $::env(RESULT_DIR)
edb_read_lefs
edb_read_libs
read_db $result/6_final.odb
write_def $result/6_final.def
write_verilog $result/6_final.v
write_verilog -include_pwr_gnd $result/6_final_pg.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $result/6_final.cdl
