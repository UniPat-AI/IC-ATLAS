#!/bin/bash
# signoff.sh [odb] : timing/DRV/antenna (check.tcl), GDS + klayout DRC, CDL + LVS, GL sim.
# Results summary on stdout; logs in /app/out/so_*.
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
odb=${1:-/app/out/6_final.odb}
o=/app/out
U=/app/flow/util
cd $o
cat > /tmp/so_wr.tcl <<EOF
source /app/pdk/setup.tcl
read_db $odb
write_def /tmp/so.def
write_verilog /tmp/so.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl /tmp/so_top.cdl
EOF
openroad -exit /tmp/so_wr.tcl > $o/so_write.log 2>&1
( ODB=$odb openroad -exit $U/check.tcl > $o/so_check.log 2>&1 ) &
( klayout -zz -rd in_def=/tmp/so.def -rd out_gds=/tmp/so.gds -r $U/def2gds.py > $o/so_gds.log 2>&1
  klayout -b -rd in_gds=/tmp/so.gds -rd report_file=$o/so_drc.lyrdb -r /app/pdk/drc/sky130hd.lydrc > $o/so_drc.log 2>&1 &
  python3 $U/mk_lvs_cdl.py /tmp/so_top.cdl /tmp/so_full.cdl > /dev/null
  klayout -b -rd in_gds=/tmp/so.gds -rd cdl_file=/tmp/so_full.cdl -rd report_file=/tmp/so.lvsdb \
    -rd target_netlist=/tmp/so_ext.cir -r $U/lvs_check.lylvs > $o/so_lvs.log 2>&1
  wait ) &
( /app/tb/glsim.sh /tmp/so.v 1 2 3 1041 1042 > $o/so_gl.log 2>&1 ) &
wait
grep -E "^worst slack|^tns|^effCP|_violations|placed_cell_area|^Total " $o/so_check.log
grep -E "violations|Number of" $o/so_check.log | head -5
echo "DRC items: $(grep -c '<item>' $o/so_drc.lyrdb)"
tail -1 $o/so_lvs.log
grep -c PASS $o/so_gl.log | sed 's/^/GL pass: /'; grep -v PASS $o/so_gl.log | head -5
