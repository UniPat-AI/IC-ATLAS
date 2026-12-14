#!/bin/bash
# Self-check of a routed database: GDS stream-out, KLayout DRC and LVS.
# usage: flow/selfcheck.sh [odb] [workdir]
# (gate-level sim of the routed netlist: tb/run_gl.sh <dir>/6_final.v)
set -e
ODB=${1:-/app/out/6_final.odb}
W=${2:-/tmp/selfcheck}
mkdir -p $W
export PATH=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:$PATH
P=/app/pdk

cat > $W/dump.tcl <<EOF
read_db $ODB
write_def $W/final.def
write_cdl -include_fillers -masters $P/cdl/sky130hd.cdl $W/final.cdl
EOF
openroad -exit $W/dump.tcl > $W/dump.log 2>&1

python3 /opt/ic_atlas/gds/generate_klayout_tech.py --template $P/sky130hd.lyt \
  --output $W/tech.lyt --lef-files $P/lef/sky130_fd_sc_hd.tlef $P/lef/sky130_fd_sc_hd_merged.lef
klayout -zz -rd design_name=aes -rd in_def=$W/final.def -rd in_files=$P/gds/sky130_fd_sc_hd.gds \
  -rd seal_file= -rd out_file=$W/final.gds -rd tech_file=$W/tech.lyt -rd layer_map= \
  -r /opt/ic_atlas/gds/def2stream.py > $W/gds.log 2>&1
grep -E "ERROR|All LEF|orphan" $W/gds.log || true

klayout -b -rd in_gds=$W/final.gds -rd report_file=$W/drc.lyrdb -r $P/drc/sky130hd.lydrc > $W/drc.log 2>&1 || true
echo "DRC items: $(grep -c '<item>' $W/drc.lyrdb || true)"
grep -o "<category>[^<]*" $W/drc.lyrdb | sort | uniq -c || true
[ -n "$SC_NOLVS" ] && exit 0

# LVS: layout GDS vs the routed netlist written as CDL. write_cdl only emits the
# top cell, so prepend the CDL subcircuits of the masters it uses. The PDK deck
# takes the substrate from an absent layer (236/0), leaving every VNB pin on a
# floating global net, and keeps device-less cells (tap/fill/diode) as schematic
# only circuits; check with substrate = extent - nwell and those instances dropped.
grep -o "sky130_fd_sc_hd__[a-z0-9_]*" $W/final.cdl | sort -u > $W/used.txt
awk 'NR==FNR{u[$1]=1; next} /^\.SUBCKT/{buf=$0; keep=($2 in u); inb=1; next}
     inb{buf=buf"\n"$0; if($0 ~ /^\.ENDS/){ if(keep) print buf; inb=0}; next}' \
  $W/used.txt $P/cdl/sky130hd.cdl | sed "/ short$/d" > $W/masters.cdl
cat $W/masters.cdl $W/final.cdl | python3 -c '
import re, sys
s = re.sub(r"\n\+", " ", sys.stdin.read())
cells = r"sky130_fd_sc_hd__(fill|tapvpwrvgnd|diode)_\d+\s*$"
print("\n".join(l for l in s.split("\n") if not (l.startswith("X") and re.search(cells, l))))
' > $W/lvs.cdl
sed -e 's/^SUB = polygons(236, 0)/SUB = extent - NWELL/' \
    -e 's/^  report(\$report_file)/  report_lvs($report_file)/' $P/lvs/sky130hd.lylvs > $W/lvs.lylvs
klayout -b -rd in_gds=$W/final.gds -rd cdl_file=$W/lvs.cdl \
  -rd report_file=$W/lvs.lvsdb -rd target_netlist=$W/extracted.cir -r $W/lvs.lylvs > $W/lvs.log 2>&1 || true
cat > $W/lvs_sum.py <<'PY'
import pya
l = pya.LayoutVsSchematic(); l.read(fn)
x = l.xref(); bad = 0
for cp in x.each_circuit_pair():
    a, b = cp.first(), cp.second()
    if a is None: continue          # schematic-only (unused) master
    if cp.status() != pya.NetlistCrossReference.Match:
        bad += 1; print("LVS mismatch:", a.name, b.name if b else None, cp.status())
print("LVS circuits mismatching:", bad)
PY
klayout -b -rd fn=$W/lvs.lvsdb -r $W/lvs_sum.py 2>&1 | tail -12
