#!/bin/bash
# signoff.sh [odb] : timing/DRV/antenna (check.tcl), GDS + klayout DRC, CDL + LVS, GL sim.
# Results summary on stdout; logs in /app/out/so_*.
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
run=$1; tag=$(basename $run); odb=$run/6_final.odb
o=$run/so; mkdir -p $o
U=/app/flow/util
cd $o
cat > /tmp/so_${tag}_wr.tcl <<EOF
source /app/pdk/setup.tcl
read_db $odb
write_def /tmp/so_${tag}.def
write_verilog /tmp/so_${tag}.v
EOF
openroad -exit /tmp/so_${tag}_wr.tcl > $o/so_write.log 2>&1
# odb as-is (no global_connect), substrate split to match the deck's VNB net
ODB=$odb CDL=/tmp/so_${tag}_top.cdl VNB_SPLIT=1 GC=0 openroad -exit $U/write_cdl.tcl >> $o/so_write.log 2>&1
grep -c -i "_unconnected" /tmp/so_${tag}_top.cdl | sed 's/^/CDL unconnected pins: /'
( SPEF=/tmp/so_${tag}.spef ODB=$odb openroad -exit $U/check.tcl > $o/so_check.log 2>&1 ) &
( klayout -zz -rd in_def=/tmp/so_${tag}.def -rd out_gds=/tmp/so_${tag}.gds -r $U/def2gds.py > $o/so_gds.log 2>&1
  klayout -b -rd in_gds=/tmp/so_${tag}.gds -rd report_file=$o/so_drc.lyrdb -r /app/pdk/drc/sky130hd.lydrc > $o/so_drc.log 2>&1 &
  python3 $U/mk_lvs_cdl.py /tmp/so_${tag}_top.cdl /tmp/so_${tag}_full.cdl > /dev/null
  klayout -b -rd in_gds=/tmp/so_${tag}.gds -rd cdl_file=/tmp/so_${tag}_full.cdl -rd report_file=/tmp/so_${tag}.lvsdb \
    -rd target_netlist=/tmp/so_${tag}_ext.cir -r $U/lvs_check.lylvs > $o/so_lvs.log 2>&1
  wait ) &
( /app/tb/glsim.sh /tmp/so_${tag}.v 1 2 3 1041 1042 > $o/so_gl.log 2>&1 ) &
wait
grep -E "^worst slack|^tns|^effCP|_violations|placed_cell_area|^Total " $o/so_check.log
grep -E "violations|Number of" $o/so_check.log | head -5
echo "DRC items: $(grep -c '<item>' $o/so_drc.lyrdb)"
tail -1 $o/so_lvs.log
grep -c PASS $o/so_gl.log | sed 's/^/GL pass: /'; grep -v PASS $o/so_gl.log | head -5
