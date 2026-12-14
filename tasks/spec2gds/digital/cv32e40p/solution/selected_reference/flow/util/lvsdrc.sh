#!/bin/bash
# lvsdrc.sh <odb> <tag> : stream out + klayout DRC + LVS only; files in /tmp/ld_<tag>
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
odb=$1; w=/tmp/ld_$2; mkdir -p $w; cd $w
U=/app/flow/util
cat > wr.tcl <<EOT
source /app/pdk/setup.tcl
read_db $odb
write_def $w/so.def
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $w/so_top.cdl
EOT
openroad -exit wr.tcl > write.log 2>&1
klayout -zz -rd in_def=$w/so.def -rd out_gds=$w/so.gds -r $U/def2gds.py > gds.log 2>&1
klayout -b -rd in_gds=$w/so.gds -rd report_file=$w/drc.lyrdb -r /app/pdk/drc/sky130hd.lydrc > drc.log 2>&1 &
python3 $U/mk_lvs_cdl.py $w/so_top.cdl $w/so_full.cdl > /dev/null
klayout -b -rd in_gds=$w/so.gds -rd cdl_file=$w/so_full.cdl -rd report_file=$w/so.lvsdb \
  -rd target_netlist=$w/so_ext.cir -r $U/lvs_check.lylvs > lvs.log 2>&1
wait
echo "DRC items: $(grep -c '<item>' drc.lyrdb)"
tail -1 lvs.log
