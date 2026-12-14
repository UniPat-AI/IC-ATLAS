#!/bin/bash
# sta_syn.sh <srcdir> <tag> : synth (yosys) + unplaced STA against measure.sdc
src=$1; tag=$2; d=/tmp/syn_$tag; mkdir -p $d
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
SRC_DIR=$src SYNTH_OUT=$d/1_synth.v yosys -c /app/flow/synth.tcl > $d/synth.log 2>&1 || { echo synth failed; exit 1; }
grep "Chip area" $d/synth.log
cat > $d/sta.tcl <<'EOT'
source /app/pdk/setup.tcl
edb_read_libs
read_lef $::env(TECH_LEF); read_lef $::env(SC_LEF)
read_verilog $::env(NETLIST)
link_design cv32e40p_top
read_sdc /etc/ic_atlas/measure.sdc
set_propagated_clock [all_clocks]
set_load 0.01 [all_outputs]
puts "effCP_unplaced [expr {12.0 - [sta::worst_slack -max]}]"
report_checks -path_delay max -group_path_count 25 -format end
report_checks -path_delay max -fields {fanout cap} -digits 3
EOT
NETLIST=$d/1_synth.v openroad -exit $d/sta.tcl > $d/sta.log 2>&1
grep effCP_unplaced $d/sta.log
