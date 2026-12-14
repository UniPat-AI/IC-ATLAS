#!/bin/bash
# pw_grt.sh <rundir> [bench] : benchmark-activity power estimate from 5_grt.odb
# (GL sim of the GRT netlist + global-route parasitics)
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
run=$1; tag=$(basename $run); b=${2:-CRC}
d=/tmp/pg_$tag; mkdir -p $d; cd $d
cat > wr.tcl <<EOT
source /app/pdk/setup.tcl
read_db $run/5_grt.odb
write_verilog $d/n.v
EOT
openroad -exit wr.tcl > wr.log 2>&1
iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY='#0' -DGL -o simv /app/tb/tb.v $d/n.v "$IC_ATLAS_GLSIM_LIB" 2>/dev/null
vvp -n simv +hex=/app/tb/bench/w_$b/prog.hex +dump=dut.hex +ALLDUMP > sim.log
grep -v "^//" dut.hex | cmp -s - /app/tb/bench/w_$b/iss.hex && echo "$b sim ok" || echo "$b sim MISMATCH"
cat > pw.tcl <<EOT
source /app/pdk/setup.tcl
edb_read_libs
read_db $run/5_grt.odb
read_sdc /etc/ic_atlas/measure.sdc
source \$::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
estimate_parasitics -global_routing
read_vcd -scope tb/dut a.vcd
report_power
EOT
openroad -exit pw.tcl 2>&1 | grep -A8 "^Group" | grep -E "^(Seq|Comb|Clock|Total)"
rm -f a.vcd
