source /app/pdk/setup.tcl
read_db $::env(NANO_SRC_DB)
global_connect
write_def $::env(NANO_OUT)/6_final.def
write_cdl -include_fillers -masters /app/pdk/cdl/sky130hd.cdl $::env(NANO_OUT)/6_final.cdl
