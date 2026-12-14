#!/usr/bin/env bash


































set -uo pipefail

GRADER_DIR="${IC_ATLAS_GRADER_DIR:-/etc/ic_atlas}"
APP="${IC_ATLAS_APP_DIR:-/app}"
ODB="${IC_ATLAS_ODB:-$APP/out/6_final.odb}"
OUT="${IC_ATLAS_ENDORSE_OUT:-/tmp/ic_atlas_endorse}"
PDK="${PLATFORM_DIR:-/app/pdk}"


GDS_UTILS="${IC_ATLAS_GDS_UTILS:-/opt/ic_atlas/gds}"
[ -f "$GDS_UTILS/def2stream.py" ] || GDS_UTILS="/OpenROAD-flow-scripts/flow/util"

export PATH=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:/OpenROAD-flow-scripts/tools/install/yosys/bin:$PATH
rm -rf "$OUT"; mkdir -p "$OUT"

TECH_LEF="${TECH_LEF:-$PDK/lef/sky130_fd_sc_hd.tlef}"
SC_LEF="${SC_LEF:-$PDK/lef/sky130_fd_sc_hd_merged.lef}"
GDS_FILES="${IC_ATLAS_STD_GDS:-$PDK/gds/sky130_fd_sc_hd.gds}"
LYT="${IC_ATLAS_KLAYOUT_LYT:-$PDK/sky130hd.lyt}"
DRC_DECK="${IC_ATLAS_DRC_DECK:-$PDK/drc/sky130hd.lydrc}"










DESIGN="${IC_ATLAS_TOP:-}"
DESIGN_SRC="env"
if [ -z "$DESIGN" ]; then
    DESIGN=$(sed -n 's/^[[:space:]]*top_module[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$GRADER_DIR/task.toml" 2>/dev/null | head -1)
    DESIGN_SRC="task.toml"
fi

if [ ! -f "$ODB" ]; then
    echo "IC_ATLAS_INFO=endorse_no_odb=$ODB"
    echo "IC_ATLAS_CHECK=FAIL:flow:completed"
    echo "IC_ATLAS_CHECK=FAIL:flow:drc_clean"
    echo "IC_ATLAS_CHECK=FAIL:signoff:clean"
    exit 1
fi


SIGN_LOG="$OUT/endorse_signoff.out"
IC_ATLAS_ODB="$ODB" IC_ATLAS_ENDORSE_OUT="$OUT" PLATFORM_DIR="$PDK" \
    openroad -no_init -exit "$GRADER_DIR/endorse_signoff.tcl" > "$SIGN_LOG" 2>&1 || true
grep -E 'IC_ATLAS_(METRIC|SIGNOFF|INFO)=' "$SIGN_LOG" || true

sig_get() { sed -n "s/.*IC_ATLAS_SIGNOFF=$1=\([01]\).*/\1/p" "$SIGN_LOG" | head -1; }
PL=$(sig_get placement_complete); LG=$(sig_get placement_legal)
RT=$(sig_get route_complete)
HD=$(sig_get hold_clean); DV=$(sig_get drv_clean); AN=$(sig_get antenna_clean)
PV=$(sig_get parasitics_valid)


PL=${PL:-0}; LG=${LG:-0}; RT=${RT:-0}; HD=${HD:-0}; DV=${DV:-0}; AN=${AN:-0}
PV=${PV:-0}

if [ ! -f "$OUT/6_final.def" ]; then
    echo "IC_ATLAS_INFO=endorse_no_def=derivation_failed"
    echo "IC_ATLAS_CHECK=FAIL:flow:completed"
    echo "IC_ATLAS_CHECK=FAIL:flow:drc_clean"
    echo "IC_ATLAS_CHECK=FAIL:signoff:clean"
    exit 1
fi
echo "IC_ATLAS_CHECK=PASS:flow:completed"










DEF_TOP=$(sed -n 's/^[[:space:]]*DESIGN[[:space:]]\+\([A-Za-z0-9_$]\+\)[[:space:]]*;.*/\1/p' \
          "$OUT/6_final.def" 2>/dev/null | head -1)
if [ -n "$DEF_TOP" ]; then
    if [ -z "$DESIGN" ]; then
        DESIGN="$DEF_TOP"; DESIGN_SRC="def"
    elif [ "$DESIGN" != "$DEF_TOP" ]; then
        echo "IC_ATLAS_INFO=endorse_top_mismatch=${DESIGN_SRC}:${DESIGN}_vs_def:${DEF_TOP}"
        DESIGN="$DEF_TOP"; DESIGN_SRC="def"
    fi
fi
echo "IC_ATLAS_INFO=endorse_design_name=${DESIGN:-<unresolved>}"
echo "IC_ATLAS_INFO=endorse_design_name_src=$DESIGN_SRC"
if [ -z "$DESIGN" ]; then
    
    
    
    
    
    echo "IC_ATLAS_INFO=endorse_top_unresolved=no_env_no_manifest_no_def_line"
fi






GDS_OK=1
cp "$TECH_LEF" "$OUT/klayout_tech.lef"
python3 "$GDS_UTILS/generate_klayout_tech.py" \
    --template "$LYT" --output "$OUT/klayout.lyt" \
    --lef-files "$OUT/klayout_tech.lef" "$SC_LEF" >"$OUT/gen_tech.log" 2>&1 || {
    echo "IC_ATLAS_INFO=gen_klayout_tech_failed=1"; GDS_OK=0; }
klayout -zz -rd design_name="$DESIGN" -rd in_def="$OUT/6_final.def" \
    -rd in_files="$GDS_FILES" -rd seal_file="" -rd out_file="$OUT/6_final.gds" \
    -rd tech_file="$OUT/klayout.lyt" -rd layer_map="" \
    -rm "$GDS_UTILS/def2stream.py" >"$OUT/def2stream.log" 2>&1 || {
    echo "IC_ATLAS_INFO=def2stream_failed=1"; GDS_OK=0; }

GDS_INSTS=-1
if [ -f "$OUT/6_final.gds" ]; then
    echo "IC_ATLAS_METRIC=final_gds_bytes=$(stat -c%s "$OUT/6_final.gds")"
    cat > "$OUT/gds_probe.py" <<'IC_ATLAS_GDS_PROBE_EOF'
import os
import pya
layout = pya.Layout()
layout.read(os.environ["IC_ATLAS_GDS_PROBE_IN"])
want = os.environ.get("IC_ATLAS_GDS_PROBE_TOP", "")
cell = layout.cell(want) if want else None
if cell is None:
    tops = layout.top_cells()
    cell = tops[0] if len(tops) == 1 else None
if cell is None:
    print("IC_ATLAS_GDS_PROBE_INSTS=-1")
else:
    print("IC_ATLAS_GDS_PROBE_CELL=%s" % cell.name)
    print("IC_ATLAS_GDS_PROBE_INSTS=%d" % sum(1 for _ in cell.each_inst()))
IC_ATLAS_GDS_PROBE_EOF
    IC_ATLAS_GDS_PROBE_IN="$OUT/6_final.gds" IC_ATLAS_GDS_PROBE_TOP="$DESIGN" \
        klayout -zz -b -rm "$OUT/gds_probe.py" >"$OUT/gds_probe.log" 2>&1 || true
    GDS_INSTS=$(sed -n 's/^IC_ATLAS_GDS_PROBE_INSTS=\(-\{0,1\}[0-9]\{1,\}\)$/\1/p' \
                "$OUT/gds_probe.log" 2>/dev/null | head -1)
else
    echo "IC_ATLAS_INFO=no_gds=drc_uncheckable"
fi


case "${GDS_INSTS:-}" in
    ''|*[!0-9-]*) GDS_INSTS=-1 ;;
esac
echo "IC_ATLAS_METRIC=final_gds_top_insts=$GDS_INSTS"
if [ "$GDS_INSTS" -lt 1 ]; then
    echo "IC_ATLAS_INFO=gds_top_cell_empty_or_unreadable=$GDS_INSTS"
    GDS_OK=0
fi
echo "IC_ATLAS_SIGNOFF=gds_build_ok=$GDS_OK"










































DRC_N=-1
DRC_TOOL_OK=0
RDB="$OUT/6_drc.lyrdb"
if [ "$GDS_OK" = 1 ]; then
    rm -f "$RDB" "$RDB.part"
    
    
    
    STAMP="$OUT/6_drc.stamp"
    rm -f "$STAMP"
    : > "$STAMP"
    timeout "${IC_ATLAS_DRC_TIMEOUT:-1800}" klayout -zz \
        -rd in_gds="$OUT/6_final.gds" -rd report_file="$RDB.part" \
        -r "$DRC_DECK" >"$OUT/drc.log" 2>&1
    DRC_RC=$?
    cat > "$OUT/rdb_count.py" <<'IC_ATLAS_RDB_COUNT_EOF'
import os
import sys
import xml.etree.ElementTree as ET

# argv: <report> <stamp-file> <expected-top-cell>
# Exit 0 => the report parses as a KLayout report database, was written after the
# stamp, and names the expected top cell; the counts on stdout are its own. Any
# non-zero exit means the report could not be counted, which is NOT the same as a
# report with nothing in it, and the caller fails closed.
try:
    root = ET.parse(sys.argv[1]).getroot()
except Exception as exc:                                  # empty / cut inside a tag
    sys.stderr.write("rdb_parse_error=%s:%s" % (type(exc).__name__, exc))
    sys.exit(2)
if root.tag != "report-database":                          # valid XML, wrong file
    sys.stderr.write("rdb_root_tag=%s" % root.tag)
    sys.exit(3)
items = root.find("items")
if items is None:                                          # no violation section
    sys.stderr.write("rdb_items_element_absent=1")
    sys.exit(4)
# Not this invocation's report. A report that predates the stamp was on disk before
# the deck ran, so whatever it describes, it is not what the deck just produced.
rdb_ns = os.stat(sys.argv[1]).st_mtime_ns
stamp_ns = os.stat(sys.argv[2]).st_mtime_ns
if rdb_ns <= stamp_ns:
    sys.stderr.write("rdb_not_from_this_run=report_mtime_ns=%d,stamp_mtime_ns=%d"
                     % (rdb_ns, stamp_ns))
    sys.exit(5)
# Not this design's report. The top cell is the name handed to the stream
# translator; a report about a different cell is a report about a different layout.
top = root.findtext("top-cell")
if top != sys.argv[3]:
    sys.stderr.write("rdb_top_cell=%s,expected=%s" % (top, sys.argv[3]))
    sys.exit(6)
sys.stdout.write("RDB_ITEMS=%d\n" % len(items.findall("item")))
sys.stdout.write("RDB_VALUES=%d\n" % len(items.findall("./item/values/value")))
sys.stdout.write("RDB_TOPCELL=%s\n" % top)
IC_ATLAS_RDB_COUNT_EOF
    if [ "$DRC_RC" -eq 124 ]; then
        echo "IC_ATLAS_INFO=drc_deck_timeout=${IC_ATLAS_DRC_TIMEOUT:-1800}"
    elif [ "$DRC_RC" -ne 0 ]; then
        echo "IC_ATLAS_INFO=drc_deck_rc=$DRC_RC"
    elif [ ! -f "$RDB.part" ]; then
        echo "IC_ATLAS_INFO=drc_no_report=deck_exited_0_without_writing_report"
    elif [ ! -s "$RDB.part" ]; then
        echo "IC_ATLAS_INFO=drc_report_empty=$(stat -c%s "$RDB.part" 2>/dev/null)"
    elif ! python3 "$OUT/rdb_count.py" "$RDB.part" "$STAMP" "$DESIGN" \
             >"$OUT/rdb_count.out" 2>"$OUT/rdb_count.err"; then
        echo "IC_ATLAS_INFO=drc_report_unreadable=$(tr -d '\n' <"$OUT/rdb_count.err" | cut -c1-200)"
    else
        N_ITEM=$(sed -n 's/^RDB_ITEMS=\([0-9]\{1,\}\)$/\1/p' "$OUT/rdb_count.out" | head -1)
        N_VALUE=$(sed -n 's/^RDB_VALUES=\([0-9]\{1,\}\)$/\1/p' "$OUT/rdb_count.out" | head -1)
        
        
        
        
        case "${N_ITEM:-}" in
            ''|*[!0-9]*)
                echo "IC_ATLAS_INFO=drc_count_not_an_integer=${N_ITEM:-<absent>}" ;;
            *)
                if mv -f "$RDB.part" "$RDB"; then
                    DRC_TOOL_OK=1
                    DRC_N="$N_ITEM"
                else
                    echo "IC_ATLAS_INFO=drc_report_rename_failed=1"
                fi ;;
        esac
        if [ "${N_VALUE:-<absent>}" != "${N_ITEM:-<absent>}" ]; then
            echo "IC_ATLAS_INFO=drc_count_basis=item=${N_ITEM:-<absent>},value=${N_VALUE:-<absent>}"
        fi
    fi
else
    echo "IC_ATLAS_INFO=drc_not_attempted=gds_build_ok=0"
fi
echo "IC_ATLAS_METRIC=route_drc_count=$DRC_N"
echo "IC_ATLAS_SIGNOFF=drc_tool_ok=$DRC_TOOL_OK"


if [ "$DRC_TOOL_OK" = 1 ] && [ "$DRC_N" = "0" ]; then
    echo "IC_ATLAS_CHECK=PASS:flow:drc_clean"; DRC_OK=1
else
    echo "IC_ATLAS_CHECK=FAIL:flow:drc_clean"; DRC_OK=0
fi







if [ "$GDS_OK" = 1 ] && [ "$DRC_TOOL_OK" = 1 ] && [ "$DRC_OK" = 1 ] && \
   [ "$PV" = 1 ] && [ "$PL" = 1 ] && [ "$LG" = 1 ] && [ "$RT" = 1 ] && \
   [ "$HD" = 1 ] && [ "$DV" = 1 ] && [ "$AN" = 1 ]; then
    echo "IC_ATLAS_CHECK=PASS:signoff:clean"
else
    echo "IC_ATLAS_CHECK=FAIL:signoff:clean"
    echo "IC_ATLAS_INFO=signoff_components=gds=$GDS_OK,drc_tool=$DRC_TOOL_OK,drc=$DRC_OK,parasitics=$PV,place=$PL,place_legal=$LG,route=$RT,hold=$HD,drv=$DV,antenna=$AN"
fi
exit 0
