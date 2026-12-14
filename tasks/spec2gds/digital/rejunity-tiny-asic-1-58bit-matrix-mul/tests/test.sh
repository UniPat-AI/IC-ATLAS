#!/bin/bash



set -uo pipefail
source /tests/verifier_prelude.sh
mkdir -p /logs/verifier
GRADING_ERRORS=()
record_grading_error() {
    GRADING_ERRORS+=(--grading-error "$1")
    echo "IC_ATLAS_GRADING_ERROR=$1"
}






exec 2> >(tee -a /logs/verifier/test-stderr.txt >&2)
trap 'echo "IC_ATLAS_VERIFIER_EXIT rc=$? last_cmd=[$BASH_COMMAND]" >&2' EXIT
trap 'echo "IC_ATLAS_VERIFIER_SIGNAL=TERM" >&2; exit 143' TERM
trap 'echo "IC_ATLAS_VERIFIER_SIGNAL=HUP" >&2; exit 129' HUP












W_TOTAL=$(python3 -I -c 'import sys; sys.path.insert(0, "/tests"); from history_runtime import read_agent_interval; print(read_agent_interval()["total_cpu_ns"])') || {
    record_grading_error "sealed_agent_clock_unavailable"
    W_TOTAL=unknown
}
echo "IC_ATLAS_INFO=work_total_ns=$W_TOTAL"


if [ -L /var/lib/ic_atlas/stamps.jsonl ] || \
   { [ -e /var/lib/ic_atlas/stamps.jsonl ] && [ ! -f /var/lib/ic_atlas/stamps.jsonl ]; }; then
    record_grading_error "trusted_root_ledger_not_regular"
elif [ -f /var/lib/ic_atlas/stamps.jsonl ]; then
    cp /var/lib/ic_atlas/stamps.jsonl /logs/verifier/stamps.jsonl \
        || record_grading_error "trusted_root_ledger_copy_failed"
else
    : > /logs/verifier/stamps.jsonl \
        || record_grading_error "trusted_root_empty_ledger_write_failed"
    echo "IC_ATLAS_INFO=work_ledger=root_confirmed_empty"
fi
if [ -f /logs/verifier/stamps.jsonl ]; then
    echo "IC_ATLAS_INFO=work_stamps=$(wc -l < /logs/verifier/stamps.jsonl | tr -d ' ')"
fi










































freeze_scored_surface() {
    local logs="${IC_ATLAS_LOGS_AGENT:-/logs/agent}" app="${IC_ATLAS_APP:-/app}"
    local ci="$logs/checkpoint_inputs" jsonl="$logs/checkpoints.jsonl"
    local final="$app/out/6_final.odb" aside src d name bad tmp=""
    mkdir -p "$logs" || record_grading_error "freeze:logs_mkdir_failed"
    
    
    chown root:root "$logs" "$app" 2>/dev/null || record_grading_error "freeze:chown_failed"
    chmod go-w "$logs" "$app" 2>/dev/null || record_grading_error "freeze:chmod_failed"
    
    
    aside=$(mktemp -d "$logs/.checkpoint_inputs.XXXXXX") || {
        aside=""; record_grading_error "freeze:archive_mktemp_failed"; }
    src="$aside/agent"
    if [ -d "$ci" ] && [ ! -L "$ci" ]; then
        if [ -z "$aside" ] || ! mv "$ci" "$src"; then
            record_grading_error "freeze:dropped:checkpoint_inputs:move_failed"; rm -rf "$ci"
        fi
    elif [ -e "$ci" ] || [ -L "$ci" ]; then
        echo "IC_ATLAS_FREEZE=dropped:checkpoint_inputs:not_a_directory"; rm -rf "$ci"
    fi
    
    
    if ! mkdir "$ci"; then
        record_grading_error "freeze:dropped:checkpoint_inputs:mkdir_failed"
    elif [ -d "$src" ]; then
        for d in "$src"/* "$src"/.[!.]* "$src"/..?*; do
            [ -e "$d" ] || [ -L "$d" ] || continue
            name="${d##*/}"
            case "$name" in
                iter_*) ;;
                *) echo "IC_ATLAS_FREEZE=dropped:$name:not_an_iter_dir"; continue ;;
            esac
            if [ -L "$d" ] || [ ! -d "$d" ]; then
                echo "IC_ATLAS_FREEZE=dropped:$name:not_a_directory"; continue
            fi
            
            
            
            
            
            
            
            bad=$(find "$d" -maxdepth 1 ! -type f ! -type d -print -quit 2>/dev/null)
            [ -z "$bad" ] && [ -e "$d/out" ] && \
                bad=$(find "$d/out" ! -type f ! -type d -print -quit 2>/dev/null)
            if [ -n "$bad" ]; then
                echo "IC_ATLAS_FREEZE=dropped:$name:symlink_or_special:${bad#"$src"/}"; continue
            fi
            if ! cp -r --no-preserve=all "$d" "$ci/$name"; then
                record_grading_error "freeze:dropped:$name:copy_failed"; rm -rf "$ci/$name"
            fi
        done
    fi
    [ -n "$aside" ] && rm -rf "$aside"
    
    
    
    if [ -f "$jsonl" ] && [ ! -L "$jsonl" ]; then
        if ! { tmp=$(mktemp "$logs/.checkpoints.jsonl.XXXXXX") && \
               cp --no-preserve=all "$jsonl" "$tmp" && chmod 0644 "$tmp" && mv -f "$tmp" "$jsonl"; }; then
            record_grading_error "freeze:dropped:checkpoints.jsonl:copy_failed"; rm -f "$jsonl" "$tmp"
        fi
    elif [ -e "$jsonl" ] || [ -L "$jsonl" ]; then
        echo "IC_ATLAS_FREEZE=dropped:checkpoints.jsonl:not_a_regular_file"; rm -rf "$jsonl"
    fi
    
    if [ -L "$app/out" ]; then
        echo "IC_ATLAS_FREEZE=dropped:out:symlink"; rm -f "$app/out"
    elif [ -d "$app/out" ]; then
        
        chown root:root "$app/out" 2>/dev/null || record_grading_error "freeze:chown_failed"
        chmod go-w "$app/out" 2>/dev/null || record_grading_error "freeze:chmod_failed"
    fi
    if [ -L "$final" ]; then
        echo "IC_ATLAS_FREEZE=dropped:6_final.odb:symlink"; rm -f "$final"
    elif [ -f "$final" ]; then
        if ! { tmp=$(mktemp "$app/out/.6_final.odb.XXXXXX") && \
               cp --no-preserve=all "$final" "$tmp" && chmod 0644 "$tmp" && mv -f "$tmp" "$final"; }; then
            record_grading_error "freeze:dropped:6_final.odb:copy_failed"; rm -f "$final" "$tmp"
        fi
    elif [ -e "$final" ]; then
        echo "IC_ATLAS_FREEZE=dropped:6_final.odb:not_a_regular_file"; rm -rf "$final"
    fi
    
    
    
    
    
    local p
    for p in "$ci" "$jsonl" "$final"; do
        [ -e "$p" ] || continue
        chown -R root:root "$p" 2>/dev/null || record_grading_error "freeze:chown_failed:${p##*/}"
        chmod -R go-w "$p" 2>/dev/null || record_grading_error "freeze:chmod_failed:${p##*/}"
    done
    chown root:root "$logs" 2>/dev/null || record_grading_error "freeze:chown_failed:logs"
    chmod go-w "$logs" 2>/dev/null || record_grading_error "freeze:chmod_failed:logs"
    return 0
}
freeze_scored_surface



chown -R root:root /app 2>/dev/null || record_grading_error "freeze:app_chown_failed"
chmod -R go-w /app 2>/dev/null || record_grading_error "freeze:app_chmod_failed"












chmod -R go-rwx /tests 2>/dev/null || record_grading_error "freeze:tests_chmod_failed"







export IC_ATLAS_GRADE_TMP=/tmp/ic_atlas_grade
rm -rf "$IC_ATLAS_GRADE_TMP" || record_grading_error "grade_scratch_remove_failed"
mkdir -m 0700 "$IC_ATLAS_GRADE_TMP" || {
    record_grading_error "grade_scratch_create_failed"
    python3 /tests/grading_result.py --output-dir /logs/verifier \
        --runner-rc 2 "${GRADING_ERRORS[@]}"
    exit 0
}
export TMPDIR="$IC_ATLAS_GRADE_TMP"












source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1 \
    || record_grading_error "grade_tool_environment_unavailable"
export PLATFORM_DIR=/OpenROAD-flow-scripts/flow/platforms/sky130hd
echo "IC_ATLAS_GRADE_ENV=PLATFORM_DIR=$PLATFORM_DIR"   
python3 /tests/test_runner.py \
    --workspace /app \
    --tests-dir /tests \
    --task-toml /tests/task.toml \
    --rubric    /tests/rubric.yaml \
    --output    /logs/verifier/rubric_result.json \
    --work-total-ns "$W_TOTAL" \
    --work-ledger   /logs/verifier/stamps.jsonl \
    "${GRADING_ERRORS[@]}"
RUNNER_RC=$?


python3 /tests/grading_result.py --output-dir /logs/verifier \
    --runner-rc "$RUNNER_RC" "${GRADING_ERRORS[@]}" || {
    printf '%s\n' '{"scoring_policy_version":"history-qualification-cpu-end-v4","grading_status":"grading_error","grading_errors":["reward_finalizer_failed"],"score_available":false,"total_score_raw":null,"total_score":0.0,"final_qualified":false,"task_passed":false}' > /logs/verifier/rubric_result.json
    printf '0\n' > /logs/verifier/reward.txt
}

echo "==> reward.txt:"
cat /logs/verifier/reward.txt
echo











(
    set +e
    DST=/logs/verifier/artifacts
    rm -rf "$DST"; mkdir -p "$DST" || exit 0
    EF="$IC_ATLAS_GRADE_TMP/endorse_final"
    if [ -d "$IC_ATLAS_GRADE_TMP/backend_final" ]; then
        EF="$IC_ATLAS_GRADE_TMP/backend_final/corner_tt_025C_1v80"
    fi
    echo "artifacts: start $(date -u +%FT%TZ) endorse_final=$([ -d "$EF" ] && echo present || echo absent)"

    
    
    
    
    
    _OR=""; _YS=""
    if [ -f /OpenROAD-flow-scripts/env.sh ]; then
        _OR=$( (source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1; openroad -version 2>/dev/null | head -1) )
        _YS=$( (source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1; yosys -V 2>/dev/null | head -1) )
    fi
    GF="$DST/graded_final"; mkdir -p "$GF"
    TOOL_OR="$_OR" TOOL_YS="$_YS" python3 - /app/out "$EF" "$GF" <<'PY'
import gzip, hashlib, json, os, shutil, sys, time
src_out, ef, gf = sys.argv[1], sys.argv[2], sys.argv[3]
GZ_MIN = 2 * 1024 * 1024
KEEP_ENDORSE = ("6_final.gds", "6_final.def", "6_final.v", "6_drc.lyrdb", "drc.log",
                "def2stream.log", "gen_tech.log", "endorse_signoff.out")
rows = []
def take(path, rel):
    if not os.path.isfile(path) or os.path.islink(path):
        return
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    size = os.path.getsize(path)
    dst = os.path.join(gf, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if size > GZ_MIN:
        dst += ".gz"
        with open(path, "rb") as fi, gzip.open(dst, "wb", compresslevel=6) as fo:
            shutil.copyfileobj(fi, fo)
    else:
        shutil.copyfile(path, dst)
    rows.append({"path": rel, "bytes": size, "sha256": h.hexdigest(),
                 "stored_as": os.path.relpath(dst, gf)})
if os.path.isdir(src_out):
    for root, _d, files in os.walk(src_out):
        for n in sorted(files):
            p = os.path.join(root, n)
            take(p, os.path.relpath(p, src_out))
if os.path.isdir(ef):
    for n in KEEP_ENDORSE:
        take(os.path.join(ef, n), os.path.join("endorse", n))
doc = {"schema": "ic_atlas-graded-final/0.1", "label": "final_graded",
       "produced_by": "grader_endorse",
       "source_dirs": {"delivered": src_out, "endorse": ef},
       "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "tool_versions": {"openroad": os.environ.get("TOOL_OR", ""),
                         "yosys": os.environ.get("TOOL_YS", "")},
       "gz_min_bytes": GZ_MIN, "file_count": len(rows),
       "raw_bytes": sum(e["bytes"] for e in rows),
       "not_a_scoring_input": "Kept for inspection only; scoring read the endorse chain, never this directory.",
       "files": rows}
tmp = os.path.join(gf, ".MANIFEST.json.tmp")
with open(tmp, "w") as fh:
    json.dump(doc, fh, indent=1)
    fh.write("\n")
os.replace(tmp, os.path.join(gf, "MANIFEST.json"))
print("artifacts: graded_final %d files, %d raw bytes" % (len(rows), doc["raw_bytes"]))
PY

    
    
    mkdir -p "$DST/grade_logs"
    for f in "$IC_ATLAS_GRADE_TMP"/*.log "$EF"/endorse_signoff.out "$EF"/drc.log; do
        [ -f "$f" ] && cp --no-preserve=all "$f" "$DST/grade_logs/" 2>/dev/null
    done

    
    ARCHIVE_HELPER=/tests/measure/backend_verifier/archive_artifacts.py
    if [ -f "$ARCHIVE_HELPER" ]; then
        python3 "$ARCHIVE_HELPER" --source "$IC_ATLAS_GRADE_TMP" --output "$DST/backend_checks" \
            || echo "artifacts: backend archive incomplete; see backend_checks/MANIFEST.json and artifacts.log" >&2
    else
        mkdir -p "$DST/backend_checks"
        echo "backend archive helper unavailable: $ARCHIVE_HELPER" > "$DST/backend_checks/ARCHIVE_ERROR.txt"
    fi

    
    
    mkdir -p "$DST/delivered"
    find /app/src /app/flow -maxdepth 3 -type f \
        \( -name '*.v' -o -name '*.sv' -o -name '*.vh' -o -name '*.svh' -o -name '*.tcl' \
           -o -name '*.sdc' -o -name '*.mk' -o -name '*.cfg' -o -name '*.json' -o -name '*.md' \) \
        -size -4M 2>/dev/null | LC_ALL=C sort | while IFS= read -r f; do
            rel="${f#/app/}"; mkdir -p "$DST/delivered/$(dirname "$rel")"
            cp --no-preserve=all "$f" "$DST/delivered/$rel" 2>/dev/null
        done
    [ -f /app/constraint.sdc ] && [ ! -L /app/constraint.sdc ] && cp --no-preserve=all /app/constraint.sdc "$DST/delivered/constraint.sdc"

    
    
    if [ -f "$EF/6_final.gds" ]; then
        mkdir -p "$DST/render"
        RS=$(mktemp "$IC_ATLAS_GRADE_TMP/render_XXXXXX.py")
        cat > "$RS" <<PYEOF
import pya
try:
    lv = pya.LayoutView.new()
except Exception:
    lv = pya.LayoutView()
lv.load_layout("$EF/6_final.gds", 0)
lv.max_hier()
lv.zoom_fit()
lv.save_image("$DST/render/6_final.png", 2000, 2000)
lv.save_image("$DST/render/6_final_thumb.png", 400, 400)
PYEOF
        if QT_QPA_PLATFORM=offscreen timeout 600 klayout -zz -r "$RS" > "$DST/render/render.log" 2>&1 \
             && [ -s "$DST/render/6_final.png" ]; then
            echo "artifacts: rendered $(stat -c%s "$DST/render/6_final.png") bytes"
        else
            echo "render failed or klayout unavailable; see render.log" > "$DST/render/SKIPPED.txt"
        fi
        rm -f "$RS"
    else
        echo "artifacts: no endorsed GDS to render"
    fi

    
    python3 - "$DST" <<'PY'
import hashlib, json, os, sys, time
dst = sys.argv[1]; rows = []
for root, _dirs, files in os.walk(dst):
    for n in sorted(files):
        p = os.path.join(root, n)
        if n == "INDEX.json" or os.path.islink(p): continue
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""): h.update(chunk)
        rows.append({"path": os.path.relpath(p, dst), "bytes": os.path.getsize(p), "sha256": h.hexdigest()})
doc = {"schema": "ic_atlas-trial-artifacts/0.1",
       "written_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "layout": {"graded_final": "grader-endorsed final: netlist/DEF/GDS/DRC (endorse/) + the agent's delivered /app/out; MANIFEST.json inside has the sha256 of raw bytes",
                  "grade_logs": "verifier-side logs (endorse, GL sim, signoff metrics)",
                  "delivered": "RTL (src/), flow scripts (flow/) and constraint.sdc as delivered under /app",
                  "render": "PNG renders of the endorsed GDS (visual only)"},
       "note": "Decoration written after reward.txt; not a scoring input. Trajectory snapshots live in /logs/agent/checkpoint_inputs/iter_NNN/.",
       "files": rows}
tmp = os.path.join(dst, ".INDEX.json.tmp")
with open(tmp, "w") as fh: json.dump(doc, fh, indent=1); fh.write("\n")
os.replace(tmp, os.path.join(dst, "INDEX.json"))
print("artifacts: indexed %d files, %d bytes" % (len(rows), sum(e["bytes"] for e in rows)))
PY
    chmod -R a+rX "$DST" 2>/dev/null
    echo "artifacts: done $(date -u +%FT%TZ)"
) > /logs/verifier/artifacts.log 2>&1 || true

exit 0  
