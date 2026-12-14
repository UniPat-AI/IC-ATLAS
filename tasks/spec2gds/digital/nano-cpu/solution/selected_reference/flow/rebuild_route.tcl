# Rebuild a selected routed stage before applying reviewed geometry repairs.
source /app/pdk/setup.tcl
read_db $::env(NANO_ROUTE_SOURCE)
write_db /app/out/6_final.odb
