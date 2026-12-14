#!/bin/bash
# GDS stream-out + KLayout DRC + LVS of /app/out/6_final.odb (self-check only).
set -e
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1 || true
U=/opt/ic_atlas/orfs_boot/flow/util
P=/app/pdk
W=/app/out/signoff
mkdir -p $W
cp $P/lef/sky130_fd_sc_hd.tlef $W/klayout_tech.lef
python3 $U/generate_klayout_tech.py --template $P/sky130hd.lyt --output $W/klayout.lyt \
  --lef-files $W/klayout_tech.lef $P/lef/sky130_fd_sc_hd_merged.lef --map-files >/dev/null
klayout -zz -rd design_name=axis_arb_mux -rd in_def=/app/out/6_final.def \
  -rd in_files="$P/gds/sky130_fd_sc_hd.gds" -rd seal_file="" -rd out_file=/app/out/6_final.gds \
  -rd tech_file=$W/klayout.lyt -rd layer_map= -r $U/def2stream.py > $W/gds.log 2>&1
klayout -zz -rd in_gds=/app/out/6_final.gds -rd report_file=$W/drc.lyrdb -r $P/drc/sky130hd.lydrc > $W/drc.log 2>&1
echo "DRC violations: $(grep -c '<value>' $W/drc.lyrdb || true)"
openroad -exit /app/flow/signoff/cdl.tcl > $W/cdl.log 2>&1
python3 /app/flow/signoff/mkcdl.py /app/out/6_final.cdl $P/cdl/sky130hd.cdl $W/concat.cdl
# the deck writes lvs_report.lvsdb next to the GDS
klayout -b -rd in_gds=/app/out/6_final.gds -rd cdl_file=$W/concat.cdl -rd target_netlist=$W/extracted.cir \
  -r $P/lvs/sky130hd.lylvs > $W/lvs.log 2>&1 || true
mv -f /app/out/lvs_report.lvsdb $W/lvs_report.lvsdb 2>/dev/null || true
tail -1 $W/lvs.log
klayout -b -rd lvsdb=$W/lvs_report.lvsdb -r /app/flow/signoff/lvsrep.rb | tail -20
