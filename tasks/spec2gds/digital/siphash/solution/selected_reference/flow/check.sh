#!/bin/bash
# Full self-check of the delivered database: STA/power/DRV, GL sim, DRC, LVS.
# usage: check.sh [odb]   (default /app/out/6_final.odb)
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
ODB=${1:-/app/out/6_final.odb}
CK=${CKDIR:-/app/out/check}
mkdir -p $CK
export ODB CKDIR=$CK

echo "== STA / extraction"
openroad -exit /app/flow/check.tcl > $CK/sta.log 2>&1
grep -E "^CHECK|Total  |ANT|antenna|Design area" $CK/sta.log
grep -A3 "^Group" $CK/power.rpt | head -8; grep "^Total" $CK/power.rpt

echo "== GL sim"
iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY='#0' -o $CK/gl.vvp /app/tb/tb.v $CK/final.v $IC_ATLAS_GLSIM_LIB 2>&1 | grep -iv warn | head
for s in 1 7; do vvp -n $CK/gl.vvp +seed=$s | grep -E "PASS|FAIL|ERROR" | head -5; done

if [ -z "$SKIP_PHYS" ]; then
echo "== DRC"
klayout -zz -rd in_def=$CK/final.def -rd out_gds=$CK/final.gds -r /app/flow/def2gds.py 2>&1 | tail -2
klayout -b -rd in_gds=$CK/final.gds -rd report_file=$CK/drc.lyrdb -r /app/pdk/drc/sky130hd.lydrc > $CK/drc.log 2>&1
echo "DRC items: $(grep -c '<item>' $CK/drc.lyrdb)"
echo "== LVS"
# self-contained reference CDL (used library subckts + design, taps dropped)
python3 /app/flow/mkcdl.py /app/pdk/cdl/sky130hd.cdl $CK/final.cdl $CK/lvs.cdl
# lvs_sub.lylvs = PDK deck + physical p-substrate (die minus nwell) so ptaps tie VNB to VSS
klayout -b -rd in_gds=$CK/final.gds -rd cdl_file=$CK/lvs.cdl -rd report_file=$CK/lvs.lvsdb \
  -rd target_netlist=$CK/extracted.cir -r /app/flow/lvs_sub.lylvs > $CK/lvs.log 2>&1
tail -1 $CK/lvs.log
klayout -zz -rd f=$CK/lvs.lvsdb -r /app/flow/lvsrpt.py 2>&1 | head -20
fi
