#!/bin/bash
# power_vcd.sh <rundir> [bench] : benchmark-activity power of a signed-off run
# (needs /tmp/so_<tag>.v and .spef from signoff_run.sh)
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
run=$1; tag=$(basename $run); b=${2:-CRC}
d=/tmp/pw_$tag; mkdir -p $d; cd $d
iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY='#0' -DGL -o simv /app/tb/tb.v /tmp/so_${tag}.v "$IC_ATLAS_GLSIM_LIB" 2>/dev/null
vvp -n simv +hex=/app/tb/bench/w_$b/prog.hex +dump=dut.hex +ALLDUMP > sim.log
grep DONE sim.log
cat > pw.tcl <<EOT
source /app/pdk/setup.tcl
edb_read_libs
read_db $run/6_final.odb
read_sdc /etc/ic_atlas/measure.sdc
set_propagated_clock [all_clocks]
read_spef /tmp/so_${tag}.spef
read_vcd -scope tb/dut a.vcd
report_power
EOT
openroad -exit pw.tcl 2>&1 | grep -A12 "^Group"
