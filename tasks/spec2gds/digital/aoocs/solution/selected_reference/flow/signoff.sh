#!/bin/bash
# /app/flow/signoff.sh -- GDS merge + KLayout DRC + LVS + GL sim of an ODB.
# Usage: flow/signoff.sh [odb] [workdir]
set -e
ODB=${1:-/app/out/6_final.odb}
W=${2:-/app/out/signoff}
P=/app/pdk
mkdir -p $W
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1

cat > $W/export.tcl <<EOF
source /app/pdk/setup.tcl
edb_read_lefs
edb_read_libs
read_db $ODB
write_def $W/final.def
write_verilog $W/final.v
write_cdl -masters $P/cdl/sky130hd.cdl $W/final.cdl
EOF
openroad -exit $W/export.tcl > $W/export.log 2>&1

python3 /opt/ic_atlas/gds/generate_klayout_tech.py --template $P/sky130hd.lyt --output $W/tech.lyt \
  --lef-files $P/lef/sky130_fd_sc_hd.tlef $P/lef/sky130_fd_sc_hd_merged.lef
klayout -zz -rd tech_file=$W/tech.lyt -rd layer_map= -rd in_def=$W/final.def -rd design_name=ocs_audio \
  -rd in_files=$P/gds/sky130_fd_sc_hd.gds -rd seal_file= -rd out_file=$W/final.gds \
  -r /opt/ic_atlas/gds/def2stream.py > $W/gds.log 2>&1 || { echo "GDS merge failed"; tail $W/gds.log; }

(klayout -b -rd in_gds=$W/final.gds -rd report_file=$W/drc.lyrdb -r $P/drc/sky130hd.lydrc > $W/drc.log 2>&1;
 echo "DRC items: $(grep -c '<item>' $W/drc.lyrdb)") &
# Reference CDL = design CDL + used PDK subckts, taps dropped; VNB split out
# to match the extracted global substrate net (see mkcdl.py).
python3 /app/flow/mkcdl.py $W/final.cdl $P/cdl/sky130hd.cdl $W/full.cdl $W/full_vnb.cdl > /dev/null
(klayout -b -rd in_gds=$W/final.gds -rd cdl_file=$W/full_vnb.cdl -rd report_file=$W/lvs.lvsdb \
  -rd target_netlist=$W/extracted.cir -r /app/flow/my_lvs.lylvs > $W/lvs.log 2>&1;
 echo "LVS: $(grep -i -E 'netlists match|don.t match|mismatch' $W/lvs.log | tail -2)") &
(cd /app/tb && iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY='#0' -o $W/gl.vvp tb.v ref_model.v $W/final.v $IC_ATLAS_GLSIM_LIB \
  && for s in 1 2; do vvp -n $W/gl.vvp +seed=$s +cycles=60000 | grep -E "DONE|PASS|FAIL"; done
 vvp -n $W/gl.vvp +seed=7 +cycles=60000 +ppulse=60 +pline=80 +pwr=40 +padk=30 +pctl=20 | grep -E "DONE|PASS|FAIL") &
wait
