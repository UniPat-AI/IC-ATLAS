#!/bin/bash
# /app/flow/vcdpower.sh odb [workdir] -- power of an ODB with switching
# activity from a gate-level run of /app/tb (seed 3, 20k cycles at 10 ns).
ODB=$1; W=${2:-$(dirname $1)/vcdp}
mkdir -p $W
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
cat > $W/exp.tcl <<EOF
source /app/pdk/setup.tcl
edb_read_libs
read_db $ODB
write_verilog $W/gl.v
EOF
openroad -exit $W/exp.tcl > $W/exp.log 2>&1
(cd /app/tb && iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY='#0' -o $W/gl.vvp tb.v ref_model.v $W/gl.v $IC_ATLAS_GLSIM_LIB \
  && vvp -n $W/gl.vvp +seed=3 +cycles=20000 +vcd=$W/sim.vcd | grep -E "PASS|FAIL")
cat > $W/pw.tcl <<EOF
source /app/pdk/setup.tcl
edb_read_libs
read_db $ODB
read_sdc /etc/ic_atlas/measure.sdc
source \$::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
extract_parasitics -ext_model_file \$::env(RCX_RULES)
read_vcd -scope tb/dut $W/sim.vcd
report_power
report_power -instances [get_cells *] -digits 9 > $W/inst_power.txt
EOF
openroad -exit $W/pw.tcl 2>&1 | grep -E "^(Sequential|Combinational|Clock|Total) "
rm -f $W/sim.vcd $W/gl.vvp

