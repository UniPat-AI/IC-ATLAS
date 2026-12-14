#!/bin/bash
# /app/flow/signoff.sh -- local physical self-check of /app/out/6_final.odb:
# DEF/CDL from the ODB, GDS merge with KLayout, KLayout DRC and LVS.
# Usage: /app/flow/signoff.sh [odb] [workdir]
set -e
ODB=${1:-/app/out/6_final.odb}
W=${2:-/app/out/signoff}
mkdir -p $W
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1 || true
O=/app/orfs/flow
P=/app/pdk

cat > $W/export.tcl <<EOF
source /app/pdk/setup.tcl
edb_read_libs
read_db $ODB
write_def $W/6_final.def
write_verilog $W/6_final.v
write_cdl -masters $P/cdl/sky130hd.cdl $W/6_final.cdl
EOF
openroad -exit $W/export.tcl > $W/export.log 2>&1
cat $W/6_final.cdl $P/cdl/sky130hd.cdl | sed -e 's| / | |' -e 's| short$| 1|' > $W/6_final_concat.cdl

cp $P/lef/sky130_fd_sc_hd.tlef $W/klayout_tech.lef
python3 $O/util/generate_klayout_tech.py --template $P/sky130hd.lyt --output $W/klayout.lyt \
  --lef-files $W/klayout_tech.lef $P/lef/sky130_fd_sc_hd_merged.lef > $W/lyt.log 2>&1

klayout -zz -rd design_name=xtea -rd in_def=$W/6_final.def -rd in_files="$P/gds/sky130_fd_sc_hd.gds" \
  -rd seal_file="" -rd out_file=$W/6_final.gds -rd tech_file=$W/klayout.lyt -rd layer_map="" \
  -r $O/util/def2stream.py > $W/gds.log 2>&1

klayout -zz -rd in_gds=$W/6_final.gds -rd report_file=$W/6_drc.lyrdb -r $P/drc/sky130hd.lydrc > $W/drc.log 2>&1
echo "DRC violations: $(grep -c '<value>' $W/6_drc.lyrdb || true)"

klayout -b -rd in_gds=$W/6_final.gds -rd cdl_file=$W/6_final_concat.cdl -rd report_file=$W/6_lvs.lvsdb \
  -r /app/flow/lvs_local.lylvs > $W/lvs.log 2>&1 || true
tail -1 $W/lvs.log
echo "LVS errors (expect only VNB/VSS):"; grep "M(E" $W/6_lvs.lvsdb | cut -c1-160 | head -10
