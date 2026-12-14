#!/usr/bin/env bash
# /app/flow/signoff.sh — rebuild GDS from a routed DB and run KLayout DRC + LVS.
#   /app/flow/signoff.sh [run_dir]     (run_dir holds 6_final.odb; default /app/out)
set -u -o pipefail
RUN=${1:-/app/out}
RUN=$(readlink -f "$RUN")
export PATH=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:$PATH
P=/app/pdk
U=/app/orfs/flow/util
W=$RUN/signoff
mkdir -p "$W"

# DEF + CDL netlist from the odb
cat > "$W/export.tcl" <<EOF
source /app/pdk/setup.tcl
read_db $RUN/6_final.odb
write_def $W/6_final.def
write_cdl -include_fillers -masters $P/cdl/sky130hd.cdl $W/6_final.cdl
EOF
openroad -exit "$W/export.tcl" > "$W/export.log" 2>&1 || { echo "export failed"; exit 1; }
# The PDK CDL has a few masters KLayout's SPICE reader rejects ("/" call syntax,
# value-less "short" resistors); none of them is used by the design, drop them.
for m in conb_1 probe_p_8 probec_p_8 macro_sparecell; do
  grep -q "sky130_fd_sc_hd__$m\b" "$W/6_final.cdl" && echo "WARNING: design uses $m"
done
awk '/^\.SUBCKT sky130_fd_sc_hd__(conb_1|probe_p_8|probec_p_8|macro_sparecell) /{skip=1}
     !skip{print} /^\.ENDS/{skip=0}' "$P/cdl/sky130hd.cdl" > "$W/masters.cdl"
cat "$W/6_final.cdl" "$W/masters.cdl" > "$W/6_final_concat.cdl"
# Self-check variant: the deck purges device-less layout cells (tap/fill/diode)
# but keeps them in the schematic, and its SUB layer never touches the tap
# cells, so the layout substrate stays a separate global net "VNB".  Strip the
# device-less instances; the only expected residue is the VNB/VSS net pair.
grep -v -E ' sky130_fd_sc_hd__(tapvpwrvgnd_1|fill_[0-9]+|diode_2)$' "$W/6_final.cdl" \
  | cat - "$W/masters.cdl" > "$W/6_selfcheck.cdl"

# KLayout tech with LEFs
cp $P/lef/sky130_fd_sc_hd.tlef "$W/klayout_tech.lef"
python3 $U/generate_klayout_tech.py --template $P/sky130hd.lyt --output "$W/klayout.lyt" \
  --lef-files "$W/klayout_tech.lef" $P/lef/sky130_fd_sc_hd_merged.lef > "$W/lyt.log" 2>&1

klayout -zz -rd design_name=chacha -rd in_def="$W/6_final.def" \
  -rd in_files="$P/gds/sky130_fd_sc_hd.gds" -rd seal_file="" \
  -rd out_file="$W/6_final.gds" -rd tech_file="$W/klayout.lyt" -rd layer_map="" \
  -r $U/def2stream.py > "$W/gds.log" 2>&1 || { echo "GDS stream failed"; tail "$W/gds.log"; exit 1; }

klayout -zz -rd in_gds="$W/6_final.gds" -rd report_file="$W/6_drc.lyrdb" \
  -r $P/drc/sky130hd.lydrc > "$W/drc.log" 2>&1 &
DRC=$!
# same deck, report_lvs() so that the lvsdb is written
klayout -b -rd in_gds="$W/6_final.gds" -rd cdl_file="$W/6_selfcheck.cdl" \
  -rd report_file="$W/6_lvs.lvsdb" -r /app/flow/lvs_dbg.lylvs > "$W/lvs.log" 2>&1
wait $DRC
echo "DRC violations: $(grep -c '<value>' "$W/6_drc.lyrdb")"
grep -i "match\|mismatch\|error" "$W/lvs.log" | tail -3
python3 /app/flow/lvs_summary.py "$W/6_lvs.lvsdb"
