#!/usr/bin/env bash
# Archive auxiliary flow products for inspection and reuse.
# These products are not trusted scoring inputs; archiving is best-effort.
#
# Env in (no positional args):
#   IC_ATLAS_ARCH_SRC          flow results dir            (default /app/out)
#   IC_ATLAS_ARCH_DST          archive dir                 (required)
#   IC_ATLAS_ARCH_TIER         full | reports              (default full)
#   IC_ATLAS_ARCH_LABEL        free-form provenance label  (default unlabeled)
#   IC_ATLAS_ARCH_PRODUCED_BY  who wrote the source files; the checkpoint passes
#                              agent_flow                  (default unknown)
#   IC_ATLAS_ARCH_IMAGE        image tag, when the caller knows it
#   IC_ATLAS_ARCH_IMAGE_DIGEST content-addressed image id, when the caller knows it
#   IC_ATLAS_ARCH_GZ_MIN       compress files larger than this  (default 2 MiB)
#   IC_ATLAS_ARCH_{OPENROAD,YOSYS}_VERSION
#                              override the version probe, for a caller running
#                              outside the container where the tools are not on
#                              PATH and the versions are known from elsewhere
#   IC_ATLAS_ARCH_KEEP_EXISTING  1 = do not clear a non-empty $DST first
#   IC_ATLAS_ENDORSE_OUT       endorse scratch, pulled in on tier=full
#
# Store artifacts and checksums under IC_ATLAS_ARCH_DST.
set -u

SRC="${IC_ATLAS_ARCH_SRC:-/app/out}"
DST="${IC_ATLAS_ARCH_DST:-}"
TIER="${IC_ATLAS_ARCH_TIER:-full}"
LABEL="${IC_ATLAS_ARCH_LABEL:-unlabeled}"
PRODUCED_BY="${IC_ATLAS_ARCH_PRODUCED_BY:-unknown}"
ARCH_IMAGE="${IC_ATLAS_ARCH_IMAGE:-}"
ARCH_DIGEST="${IC_ATLAS_ARCH_IMAGE_DIGEST:-}"
GZ_MIN="${IC_ATLAS_ARCH_GZ_MIN:-2097152}"
ENDORSE="${IC_ATLAS_ENDORSE_OUT:-}"

if [ -z "$DST" ]; then
    echo "archive_flow_artifacts: IC_ATLAS_ARCH_DST unset; archived nothing" >&2
    exit 0
fi
if [ ! -d "$SRC" ]; then
    echo "archive_flow_artifacts: no source dir $SRC; archived nothing" >&2
    exit 0
fi
mkdir -p "$DST" 2>/dev/null || {
    echo "archive_flow_artifacts: cannot create $DST; archived nothing" >&2
    exit 0; }
# Empty an existing archive unless explicitly retaining its contents.
if [ "${IC_ATLAS_ARCH_KEEP_EXISTING:-0}" != "1" ] && [ -e "$DST/MANIFEST.json" ]; then
    find "$DST" -mindepth 1 -delete 2>/dev/null || true
fi

WORK=$(mktemp -d /tmp/ic_atlas_arch_XXXXXX 2>/dev/null) || WORK="/tmp/ic_atlas_arch.$$"
mkdir -p "$WORK" 2>/dev/null || true
LIST="$WORK/list"
ROWS="$WORK/rows"
: > "$LIST" 2>/dev/null || true
: > "$ROWS" 2>/dev/null || true

# --- 1. what to take ----------------------------------------------------------
# `printf '%s\t%s\n' <abs source> <archive-relative dest>`, deduplicated by dest.
add() {
    [ -f "$1" ] || return 0
    printf '%s\t%s\n' "$1" "$2" >> "$LIST" 2>/dev/null || true
}

case "$TIER" in
  full)
    # Preserve the complete flow output tree.
    while IFS= read -r p; do
        add "$p" "${p#"$SRC"/}"
    done <<EOF
$(find "$SRC" -type f 2>/dev/null | LC_ALL=C sort)
EOF
    # endorse_odb.sh `rm -rf`s its own output dir on its NEXT call, so the
    # grader-derived netlist/DEF/GDS + the real-deck DRC results have to be
    # copied out here or not at all.
    if [ -n "$ENDORSE" ] && [ -d "$ENDORSE" ]; then
        for f in 6_final.gds 6_final.def 6_final.v 6_drc.lyrdb drc.log \
                 def2stream.log gen_tech.log endorse_signoff.out; do
            add "$ENDORSE/$f" "endorse/$f"
        done
    fi
    ;;
  reports)
    # The reports tier omits intermediate routed databases.
    while IFS= read -r p; do
        add "$p" "${p#"$SRC"/}"
    done <<EOF
$(find "$SRC/reports" -type f 2>/dev/null | LC_ALL=C sort)
EOF
    for f in 1_synth.v 6_final.v clock_period.txt mem.json; do
        add "$SRC/$f" "$f"
    done
    while IFS= read -r p; do
        add "$p" "${p#"$SRC"/}"
    done <<EOF
$(find "$SRC" -maxdepth 1 -type f -name '*.sdc' 2>/dev/null | LC_ALL=C sort)
EOF
    ;;
  *)
    echo "archive_flow_artifacts: unknown tier '$TIER' (want full|reports); archived nothing" >&2
    rm -rf "$WORK" 2>/dev/null || true
    exit 0
    ;;
esac

# --- 2. copy, hash, compress --------------------------------------------------
NFILES=0
NGZ=0
RAWBYTES=0
SEEN="$WORK/seen"
: > "$SEEN" 2>/dev/null || true
while IFS="$(printf '\t')" read -r src rel; do
    [ -n "${rel:-}" ] || continue
    grep -Fxq "$rel" "$SEEN" 2>/dev/null && continue
    printf '%s\n' "$rel" >> "$SEEN" 2>/dev/null || true
    d="$DST/$rel"
    mkdir -p "$(dirname "$d")" 2>/dev/null || continue
    cp -p "$src" "$d" 2>/dev/null || continue
    bytes=$(stat -c%s "$d" 2>/dev/null || echo 0)
    sha=$(sha256sum "$d" 2>/dev/null | cut -d' ' -f1)
    stored="$rel"
    case "$rel" in
        *.gz|*.webp|*.png|*.jpg) ;;      # already compressed; gzip would only cost CPU
        *)
            if [ "${bytes:-0}" -gt "$GZ_MIN" ] && gzip -6 "$d" 2>/dev/null; then
                stored="$rel.gz"
                NGZ=$((NGZ + 1))
            fi
            ;;
    esac
    NFILES=$((NFILES + 1))
    RAWBYTES=$((RAWBYTES + ${bytes:-0}))
    printf '%s\t%s\t%s\t%s\n' "$rel" "${bytes:-0}" "${sha:-}" "$stored" \
        >> "$ROWS" 2>/dev/null || true
done < "$LIST"

# Record actual tool versions and the caller-supplied image identity.
OR_VER="${IC_ATLAS_ARCH_OPENROAD_VERSION:-$(openroad -version 2>/dev/null | head -1 | tr -d '\r')}"
YS_VER="${IC_ATLAS_ARCH_YOSYS_VERSION:-$(yosys -V 2>/dev/null | head -1 | tr -d '\r')}"
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)
STOREDBYTES=$(du -sb "$DST" 2>/dev/null | cut -f1)

json_esc() { printf '%s' "${1:-}" | sed 's/\\/\\\\/g; s/"/\\"/g'; }

{
    printf '{\n'
    printf '  "schema_version": "1",\n'
    printf '  "label": "%s",\n'          "$(json_esc "$LABEL")"
    printf '  "tier": "%s",\n'           "$(json_esc "$TIER")"
    printf '  "produced_by": "%s",\n'    "$(json_esc "$PRODUCED_BY")"
    printf '  "created_utc": "%s",\n'    "$(json_esc "$NOW")"
    printf '  "source_dir": "%s",\n'     "$(json_esc "$SRC")"
    printf '  "image": "%s",\n'          "$(json_esc "$ARCH_IMAGE")"
    printf '  "image_digest": "%s",\n'   "$(json_esc "${ARCH_DIGEST:-unrecorded}")"
    printf '  "tool_versions": {"openroad": "%s", "yosys": "%s"},\n' \
        "$(json_esc "$OR_VER")" "$(json_esc "$YS_VER")"
    printf '  "gz_min_bytes": %s,\n'     "$GZ_MIN"
    printf '  "file_count": %s,\n'       "$NFILES"
    printf '  "raw_bytes": %s,\n'        "$RAWBYTES"
    printf '  "stored_bytes": %s,\n'     "${STOREDBYTES:-0}"
    printf '  "not_a_scoring_input": "These bytes are kept for inspection and reuse. Scoring reads the endorse chain and the re-measure archive, never this directory; on an agent-produced archive (produced_by=agent_flow) they are the agent'"'"'s own flow output and are not verified.",\n'
    printf '  "sha256_is_of": "the RAW file, before any gzip (see stored_as)",\n'
    printf '  "files": [\n'
    first=1
    while IFS="$(printf '\t')" read -r rel bytes sha stored; do
        [ -n "${rel:-}" ] || continue
        [ "$first" -eq 1 ] || printf ',\n'
        first=0
        printf '    {"path": "%s", "bytes": %s, "sha256": "%s", "stored_as": "%s"}' \
            "$(json_esc "$rel")" "${bytes:-0}" "$(json_esc "${sha:-}")" \
            "$(json_esc "${stored:-$rel}")"
    done < "$ROWS"
    [ "$first" -eq 1 ] || printf '\n'
    printf '  ]\n'
    printf '}\n'
} > "$DST/MANIFEST.json" 2>/dev/null || true

cat > "$DST/restore.sh" <<'RESTORE' 2>/dev/null || true
#!/usr/bin/env bash
# Decompress every gzipped member in place, keeping the .gz (gunzip -k), then
# verify each restored file against MANIFEST.json's sha256 of the RAW bytes.
#
#   restore.sh            restore + verify (leaves both the .gz and the raw file,
#                         so the directory temporarily costs raw + compressed)
#   restore.sh --clean    verify, then delete every restored file that still has
#                         a .gz beside it -- puts the archive back to its stored
#                         size. Only ever removes a file whose sha256 MATCHED.
#
# Run from anywhere: paths resolve against this script's own directory.
set -u
cd "$(dirname "$0")" || exit 1
python3 - "${1:-}" <<'PY'
import hashlib, json, pathlib, subprocess, sys
clean = sys.argv[1] == "--clean" if len(sys.argv) > 1 else False
man = json.loads(pathlib.Path("MANIFEST.json").read_text())
bad = removed = 0
for f in man["files"]:
    raw, stored = pathlib.Path(f["path"]), pathlib.Path(f["stored_as"])
    gzipped = stored.suffix == ".gz"
    if gzipped and not raw.exists():
        subprocess.run(["gunzip", "-k", str(stored)], check=False)
    if not raw.exists():
        print("MISSING %s" % raw); bad += 1; continue
    got = hashlib.sha256(raw.read_bytes()).hexdigest()
    if got != f["sha256"]:
        print("SHA MISMATCH %s" % raw); bad += 1; continue
    if clean and gzipped and stored.exists():
        raw.unlink(); removed += 1
print("restore: %d files, %d problem(s)%s"
      % (len(man["files"]), bad,
         ", %d verified copies removed (--clean)" % removed if clean else ""))
sys.exit(1 if bad else 0)
PY
RESTORE
chmod +x "$DST/restore.sh" 2>/dev/null || true

echo "archive_flow_artifacts: tier=$TIER files=$NFILES gzipped=$NGZ raw=${RAWBYTES}B stored=${STOREDBYTES:-?}B -> $DST"
rm -rf "$WORK" 2>/dev/null || true
exit 0
