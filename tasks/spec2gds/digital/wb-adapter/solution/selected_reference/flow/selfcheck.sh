#!/bin/bash
# Full self-check of /app/out/6_final.odb: STA/power, GL sim, DRC, LVS.
source /app/flow/env.sh
D=/app/out/chk; mkdir -p $D
openroad -exit /app/flow/export.tcl > $D/export.log 2>&1 || { echo "export failed"; exit 1; }
openroad -exit /app/flow/measure.tcl > $D/measure.log 2>&1
grep "^MEAS" $D/measure.log; grep "^Total" $D/measure.log | head -1
grep -i "violat\|ANT-000" $D/measure.log
echo "--- GL sim of ODB netlist"; /app/tb/run_gl.sh $D/final_nopwr.v | grep -E "PASS|FAIL|errors"
klayout -b -r /app/flow/def2gds.py -rd in_def=$D/final.def -rd out_gds=$D/final.gds > $D/gds.log 2>&1
echo "--- DRC"; klayout -b -rd in_gds=$D/final.gds -rd report_file=$D/drc.lyrdb -r /app/pdk/drc/sky130hd.lydrc > $D/drc.log 2>&1
python3 -c "
s=open('$D/drc.lyrdb').read();print('DRC items:',s.count('<item>'))"
echo "--- LVS"
python3 /app/flow/mkcdl.py $D/final.cdl $D/final_full.cdl
klayout -b -rd in_gds=$D/final.gds -rd cdl_file=$D/final_full.cdl -rd report_file=$D/lvs.lvsdb -rd target_netlist=$D/extracted.cir -r /app/flow/lvs_dbg.lylvs > $D/lvs.log 2>&1
grep -i "match\|error" $D/lvs.log | tail -3
klayout -b -rd lvsdb=$D/lvs.lvsdb -r /app/flow/lvs_report.py 2>&1 | grep -v "Match$" | head -20
