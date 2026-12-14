#!/bin/bash
# Self-check of /app/out/6_final.odb: STA/DRV/antenna (check.tcl), GDS merge,
# KLayout DRC and LVS.  Results under /app/work/chk/.
# LVS uses the PDK CDL with its zero-ohm "short" resistors removed and the
# " / " subckt-call separators dropped (KLayout's CDL reader rejects both),
# and a copy of the deck that writes the lvsdb.
set -e
export PATH=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:$PATH
ODB=${CHK_ODB:-/app/out/6_final.odb}
D=${CHK_DIR:-/app/work/chk}
U=/opt/ic_atlas/orfs_boot/flow/util
mkdir -p $D
cat > $D/export.tcl <<TCL
source /app/pdk/setup.tcl
read_db $ODB
write_def $D/6_final.def
write_cdl -masters \$::env(PLATFORM_DIR)/cdl/sky130hd.cdl $D/6_final.cdl
TCL
openroad -exit $D/export.tcl > $D/export.log 2>&1
cp /app/pdk/lef/sky130_fd_sc_hd.tlef $D/klayout_tech.lef
python3 $U/generate_klayout_tech.py --template /app/pdk/sky130hd.lyt --output $D/klayout.lyt \
  --lef-files $D/klayout_tech.lef /app/pdk/lef/sky130_fd_sc_hd_merged.lef > /dev/null
klayout -zz -rd design_name=sha256 -rd in_def=$D/6_final.def \
  -rd in_files="/app/pdk/gds/sky130_fd_sc_hd.gds" -rd seal_file="" \
  -rd out_file=$D/6_final.gds -rd tech_file=$D/klayout.lyt -rd layer_map="" \
  -r $U/def2stream.py > $D/gds.log 2>&1
# Device-less cells (tap, antenna diode, fill) have no extracted layout circuit;
# their schematic instances are dropped too.
cat $D/6_final.cdl /app/pdk/cdl/sky130hd.cdl | sed -E -e '/^r\S+ .* short$/d' \
  -e '/^X\S+ .* sky130_fd_sc_hd__(tapvpwrvgnd_1|diode_2|fill_[0-9]+)$/d' \
  -e 's# / (sky130_fd_sc_hd__)# \1#' > $D/6_final_concat.cdl
sed 's/^  report(\$report_file)/  report_lvs($report_file)/' /app/pdk/lvs/sky130hd.lylvs > $D/lvs.lylvs
(klayout -zz -rd in_gds=$D/6_final.gds -rd report_file=$D/6_drc.lyrdb \
  -r /app/pdk/drc/sky130hd.lydrc > $D/drc.log 2>&1; \
 echo "DRC count: $(grep -c '<value>' $D/6_drc.lyrdb)") &
klayout -b -rd src=$D/6_final.gds -rd dst=$D/6_final_lvs.gds -r /app/flow/lvs_tapsub.py
(klayout -b -rd in_gds=$D/6_final_lvs.gds -rd cdl_file=$D/6_final_concat.cdl \
  -rd report_file=$D/6_lvs.lvsdb -rd target_netlist=$D/6_extracted.cir \
  -r $D/lvs.lylvs > $D/lvs.log 2>&1; \
 echo "LVS: $(klayout -b -rd lvsdb=$D/6_lvs.lvsdb -r /app/flow/lvs_status.rb)") &
CHK_ODB=$ODB openroad -exit /app/flow/check.tcl > $D/check.log 2>&1
grep "^CHK" $D/check.log
wait
