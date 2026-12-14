#!/usr/bin/env bash
# Register a design checkpoint for later hidden evaluation.
#
# Usage: ic_atlas_checkpoint [--iter N] [--note "text"]
#        ic_atlas_checkpoint --status
#
# The command archives /app/out/6_final.odb and its source/flow inputs, verifies
# the copy, and registers the database with the protected CPU-work stamper.
# It does not run official tests, return correctness verdicts, or measure PPA.
# A successful exit means the submission was recorded, not that it passed.
# Official functional and physical checks run from /tests during grading.
# Author and run your own tests under /app/tb before submitting.
#
# Bootstrap is disabled. This command only registers agent-produced artifacts.
#
# Exit codes: 0 registered; 2 invalid arguments;
# 3 rate-limited/busy; 4 checkpoint budget exhausted; 5 missing/stale database;
# 6 bootstrap disabled; 8 archive failure;
# 9 root-stamp failure; 10 CPU-work budget exhausted.

set -uo pipefail

ITER=""
NOTE=""
BOOTSTRAP=0
STATUS=0
while [ $# -gt 0 ]; do
    case "$1" in
        --iter)  ITER="$2"; shift 2 ;;
        --note)  NOTE="$2"; shift 2 ;;
        --bootstrap|--bootstrap=*)
            echo "ic_atlas_checkpoint: bootstrap is disabled; author and run your own flow." >&2
            exit 6 ;;
        --status) STATUS=1; shift ;;
        --help|-h)
            sed -n '2,/^set/p' "$0" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *) echo "ic_atlas_checkpoint: unknown arg: $1" >&2; exit 2 ;;
    esac
done

# --iter is agent-supplied and travels far: it lands in archive/snapshot paths
# here, in the checkpoints.jsonl record, and at GRADE time it is substituted
# into the sealed measurement command template. Validate it as a bare decimal
# integer (no sign, no leading zero, no shell metacharacter) before anything
# reads it — this is the first of two gates; the frozen OTQ kernel re-validates
# what it reads back out of the log.
if [ -n "$ITER" ] && ! printf '%s' "$ITER" | grep -qE '^(0|[1-9][0-9]*)$'; then
    echo "ic_atlas_checkpoint: --iter must be a bare decimal integer (got: $ITER)" >&2
    exit 2
fi

GRADER_DIR="${IC_ATLAS_GRADER_DIR:-/etc/ic_atlas}"
LOG=/logs/agent/checkpoints.jsonl
REFUSALS=/logs/agent/checkpoint_refusals.log
HASHES=/logs/agent/.file_hashes
LOCK=/tmp/ic_atlas_checkpoint.lock
APP_DIR="${IC_ATLAS_APP_DIR:-/app}"
ODB="$APP_DIR/out/6_final.odb"
ENDORSE_OUT="${IC_ATLAS_ENDORSE_OUT:-/tmp/ic_atlas_endorse}"
mkdir -p /logs/agent

if ! SETTINGS=$(python3 -I - <<'IC_ATLAS_PUBLIC_CONFIG'
import json
import os
from pathlib import Path
import stat

path = Path('/etc/ic_atlas/runtime_config.json')
metadata = path.lstat()
if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != 0
        or metadata.st_mode & 0o022):
    raise ValueError('untrusted runtime configuration')
config = json.loads(path.read_text())
if (set(config) != {'budget_n', 'work_budget_enabled', 'work_slot_cpu_s', 'trajectory_axis', 'storage_mb'}
        or type(config['budget_n']) is not int or config['budget_n'] <= 0
        or config['work_budget_enabled'] is not False
        or type(config['work_slot_cpu_s']) is not int or config['work_slot_cpu_s'] != 0
        or config['trajectory_axis'] != 'agent_cpu_end_v1'
        or type(config['storage_mb']) is not int or config['storage_mb'] <= 0):
    raise ValueError('invalid trusted runtime configuration')
print(config['budget_n'], 'false', 0, config['trajectory_axis'], config['storage_mb'])
IC_ATLAS_PUBLIC_CONFIG
); then
    echo "ic_atlas_checkpoint: trusted runtime configuration is unavailable; use the IC-Atlas runner" >&2
    exit 9
fi
read -r BUDGET_N WORK_BUDGET_ENABLED WORK_SLOT_S TRAJECTORY_AXIS STORAGE_MB <<< "$SETTINGS"
# The root-owned stamper (setuid 4755, compiled from /etc/ic_atlas/ic_atlas_stamp.c
# at image build). Fixed path on purpose: the stamp is scoring truth, not
# feedback, so no IC_ATLAS_* override redirects it.
STAMP_BIN=/usr/local/bin/ic_atlas_stamp
if [ "$TRAJECTORY_AXIS" = "agent_cpu_end_v1" ]; then
    if [ "$WORK_BUDGET_ENABLED" != "false" ] || [ "$WORK_SLOT_S" != "0" ] \
       || [ ! -r /var/lib/ic_atlas/agent_session/start.json ] \
       || [ -e /var/lib/ic_atlas/agent_session/end.json ]; then
        echo "ic_atlas_checkpoint: an active trusted agent interval is required; use the IC-Atlas rollout adapter" >&2
        exit 9
    fi
fi

# work_status_line [cpu_ns] -- one human line: CPU-seconds used / work budget.
# Reads the clock itself (ic_atlas_stamp --clock, no ledger write) when no
# reading is passed in; emit passes the reading the stamp just recorded.
work_status_line() {
    local cpu_ns="${1:-}" used_s budget_s
    if [ "$TRAJECTORY_AXIS" = "agent_cpu_end_v1" ]; then
        python3 -I /etc/ic_atlas/session_clock.py status
        return $?
    fi
    if [ -z "$cpu_ns" ]; then
        cpu_ns=$("$STAMP_BIN" --clock 2>/dev/null | sed -n 's/.*"cpu_ns":\([0-9]\+\).*/\1/p' | head -1)
    fi
    if [ -z "$cpu_ns" ]; then
        echo "work clock: unreadable ($STAMP_BIN --clock failed) -- report this to the verifier"
        return 0
    fi
    used_s=$(awk "BEGIN{printf \"%.1f\", $cpu_ns/1e9}")
    if [ "$WORK_BUDGET_ENABLED" = "false" ]; then
        echo "work clock: ${used_s} CPU-s used; work budget: disabled (slot=0; CPU clock audit only)"
    elif [ "$WORK_SLOT_S" -gt 0 ] && [ "$BUDGET_N" -gt 0 ]; then
        budget_s=$(( WORK_SLOT_S * BUDGET_N ))
        if [ "$cpu_ns" -ge $(( budget_s * 1000000000 )) ]; then
            echo "work clock: ${used_s} CPU-s used of ${budget_s} CPU-s budget -- WORK BUDGET EXHAUSTED: no further checkpoint can be scored; the final /app/out/6_final.odb is excluded from the trajectory but IS still checked at grade -- leave a complete, functional database there before finishing"
        else
            echo "work clock: ${used_s} CPU-s used of ${budget_s} CPU-s budget"
        fi
    else
        echo "work clock: ${used_s} CPU-s used; work budget: uncalibrated"
    fi
}

# --status: both budgets, used / total. Touches no lock, no ledger, no record.
if [ "$STATUS" -eq 1 ]; then
    USED_S=0
    [ -f "$LOG" ] && USED_S=$(wc -l < "$LOG" | tr -d ' ')
    if [ "$BUDGET_N" -gt 0 ]; then
        echo "checkpoints: ${USED_S:-0} used of $BUDGET_N"
    else
        echo "checkpoints: ${USED_S:-0} used (no budget_n declared)"
    fi
    work_status_line ""
    exit 0
fi

# Keep one writer through ledger append and archiving.
# This is separate from the 30-second timestamp in $LOCK and is never unlinked.
if ! exec {CHECKPOINT_LOCK_FD}>/logs/agent/.checkpoint.lock; then
    echo "ic_atlas_checkpoint: INFRASTRUCTURE FAULT -- cannot open the checkpoint lock." >&2
    exit 8
fi
if ! flock -n "$CHECKPOINT_LOCK_FD"; then
    echo "ic_atlas_checkpoint: another checkpoint is running; retry after it finishes. Nothing recorded or charged." >&2
    exit 3
fi

require_unused_iteration() {
    local candidate="$1" suffix root
    if [ -f "$LOG" ] && grep -q "^{\"iter\":$candidate," "$LOG"; then
        echo "ic_atlas_checkpoint: --iter $candidate is already recorded; each checkpoint slot is written once" >&2
        exit 2
    fi
    suffix=$(printf '%03d' "$candidate")
    for root in /logs/agent/checkpoint_inputs /logs/agent/snapshots; do
        if [ -e "$root/iter_$suffix" ] || [ -L "$root/iter_$suffix" ]; then
            echo "ic_atlas_checkpoint: archive already exists at $root/iter_$suffix; refusing to overwrite it." >&2
            exit 2
        fi
    done
}

# --iter range + uniqueness. Slots are 0-based, so the addressable set is
# 0..BUDGET_N-1; a duplicate would overwrite the archived inputs of the earlier
# checkpoint that grade-time re-measurement depends on.
if [ -n "$ITER" ]; then
    if [ "$BUDGET_N" -gt 0 ] && [ "$ITER" -ge "$BUDGET_N" ]; then
        echo "ic_atlas_checkpoint: --iter $ITER is outside the budget (valid: 0..$((BUDGET_N - 1)))" >&2
        exit 2
    fi
    require_unused_iteration "$ITER"
fi

# --- Precondition: database exists and is not stale (exit 5, no budget spent) ---
if [ ! -f "$ODB" ]; then
    echo "ic_atlas_checkpoint: no database at $ODB — author & run /app/flow/{synth,flow}.tcl first." >&2
    exit 5
fi
NEWEST_SRC=$(find /app/src /app/flow -type f \( -name '*.v' -o -name '*.sv' -o -name '*.svh' -o -name '*.tcl' -o -name '*.sdc' \) -newer "$ODB" 2>/dev/null | head -1)
if [ -n "$NEWEST_SRC" ]; then
    echo "ic_atlas_checkpoint: STALE database — $NEWEST_SRC is newer than $ODB." >&2
    echo "  Re-run your flow to regenerate $ODB before checkpointing." >&2
    exit 5
fi

# Rate-limit: 30 s between calls
if [ -f "$LOCK" ]; then
    now=$(date +%s)
    prev=$(cat "$LOCK" 2>/dev/null || echo 0)
    delta=$(( now - prev ))
    if [ "$delta" -lt 30 ]; then
        echo "ic_atlas_checkpoint: rate-limited (last call ${delta}s ago; wait $((30 - delta))s)" >&2
        exit 3
    fi
fi

# Budget gate (BUDGET_N was parsed above, before registration)
USED=0
[ -f "$LOG" ] && USED=$(wc -l < "$LOG" | tr -d ' ')
if [ "$BUDGET_N" -gt 0 ] && [ "$USED" -ge "$BUDGET_N" ]; then
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) BUDGET_EXHAUSTED used=$USED budget=$BUDGET_N" >> "$REFUSALS"
    echo "ic_atlas_checkpoint: BUDGET_EXHAUSTED — all $BUDGET_N checkpoints used. No further checkpoints will be recorded or scored." >&2
    exit 4
fi

[ -z "$ITER" ] && ITER=$USED
require_unused_iteration "$ITER"
date +%s > "$LOCK"
TS=$(date -u +%Y-%m-%dT%H:%M:%SZ)

# --- Action-layer tagging: which submission files changed since last checkpoint
hash_of() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
H_RTL=$(find /app/src -type f \( -name '*.sv' -o -name '*.v' -o -name '*.svh' \) 2>/dev/null | sort | xargs cat 2>/dev/null | sha256sum | cut -d' ' -f1)
H_SDC=$(hash_of /app/constraint.sdc)
H_SYN=$(hash_of /app/flow/synth.tcl)
H_FLW=$(hash_of /app/flow/flow.tcl)
ACTION_LAYER="initial"
if [ -f "$HASHES" ]; then
    read -r P_RTL P_SDC P_SYN P_FLW < "$HASHES" || true
    ACTION_LAYER=""
    [ "$H_RTL" != "${P_RTL:-}" ] && ACTION_LAYER="${ACTION_LAYER}rtl,"
    [ "$H_SDC" != "${P_SDC:-}" ] && ACTION_LAYER="${ACTION_LAYER}sdc,"
    [ "$H_SYN" != "${P_SYN:-}" ] && ACTION_LAYER="${ACTION_LAYER}synth,"
    [ "$H_FLW" != "${P_FLW:-}" ] && ACTION_LAYER="${ACTION_LAYER}flow,"
    ACTION_LAYER="${ACTION_LAYER%,}"
    [ -z "$ACTION_LAYER" ] && ACTION_LAYER="none"
fi
echo "$H_RTL $H_SDC $H_SYN $H_FLW" > "$HASHES"

# --- Unconditional input+database archive (grade-time re-measure reads this) ---
IN_DIR="/logs/agent/checkpoint_inputs/iter_$(printf '%03d' "$ITER" 2>/dev/null || echo "$ITER")"
mkdir -p "$IN_DIR/out"
[ -d /app/src ]  && cp -r /app/src  "$IN_DIR/src"  2>/dev/null || true
[ -d /app/flow ] && cp -r /app/flow "$IN_DIR/flow" 2>/dev/null || true
[ -f /app/constraint.sdc ] && cp /app/constraint.sdc "$IN_DIR/" 2>/dev/null || true
# Archive the delivered database before consuming a registration slot.
# Refuse incomplete copies and verify their size and checksum.
_DST="$IN_DIR/out/6_final.odb"
if ! cp "$ODB" "$_DST" 2>/dev/null \
   || [ "$(wc -c < "$ODB" 2>/dev/null)" != "$(wc -c < "$_DST" 2>/dev/null)" ] \
   || ! _DST_SHA=$(sha256sum "$_DST" 2>/dev/null | cut -d' ' -f1) \
   || [ -z "$_DST_SHA" ] \
   || [ "$_DST_SHA" != "$(sha256sum "$ODB" 2>/dev/null | cut -d' ' -f1)" ]; then
    echo "ic_atlas_checkpoint: INFRASTRUCTURE FAULT -- not a problem with your design." >&2
    echo "  Could not archive the routed database to $_DST" >&2
    echo "  (copy failed, or the copy differs from the source in length or sha256)." >&2
    echo "  The source $ODB is present and fresh, so the destination is at fault:" >&2
    echo "  /logs is unmounted, read-only, or out of space." >&2
    echo "  Nothing was recorded and no budget slot was consumed. Re-running your" >&2
    echo "  flow will not help -- report this to the verifier. (Wait 30 s first if" >&2
    echo "  you retry: the rate-limit window for this call is already stamped.)" >&2
    exit 8
fi
# Record the archive checksum for verification and the trusted stamp.
# The root-owned stamp binds the database to its CPU-work position.
if ! printf '%s  6_final.odb\n' "$_DST_SHA" > "$IN_DIR/out/6_final.odb.sha256" 2>/dev/null; then
    echo "ic_atlas_checkpoint: note -- could not write $IN_DIR/out/6_final.odb.sha256." >&2
    echo "  This checkpoint is still measurable; its archive will be recorded at" >&2
    echo "  grade time as unverifiable rather than verified." >&2
fi
ODB_SHA256="$_DST_SHA"

# Stamp the archive with a trusted CPU reading and verify its digest.
# Official design qualification occurs later, in the hidden verifier.
STAMP_OUT=$("$STAMP_BIN" "$_DST" 2>&1)
STAMP_RC=$?
WORK_CPU_NS=$(printf '%s' "$STAMP_OUT" | sed -n 's/^{"seq":[0-9]\+,"cpu_ns":\([0-9]\+\),.*/\1/p' | head -1)
STAMP_SEQ=$(printf '%s' "$STAMP_OUT" | sed -n 's/^{"seq":\([0-9]\+\),.*/\1/p' | head -1)
STAMP_SHA=$(printf '%s' "$STAMP_OUT" | sed -n 's/.*"sha256":"\([0-9a-f]\{64\}\)"}$/\1/p' | head -1)
if [ "$STAMP_RC" -ne 0 ] || [ -z "$WORK_CPU_NS" ] || [ -z "$STAMP_SEQ" ] \
   || [ "$STAMP_SHA" != "$_DST_SHA" ]; then
    echo "ic_atlas_checkpoint: INFRASTRUCTURE FAULT -- not a problem with your design." >&2
    echo "  The root work-clock stamper could not stamp the archived database" >&2
    echo "  ($STAMP_BIN $_DST -> rc=$STAMP_RC):" >&2
    printf '%s\n' "$STAMP_OUT" | sed 's/^/    /' >&2
    echo "  Nothing was recorded and no budget slot was consumed. Re-running your" >&2
    echo "  flow will not help -- report this to the verifier. (Wait 30 s first if" >&2
    echo "  you retry: the rate-limit window for this call is already stamped.)" >&2
    exit 9
fi
# The current CPU-end policy disables this compatibility budget branch.
if [ "$WORK_BUDGET_ENABLED" != "false" ] \
   && [ "$WORK_SLOT_S" -gt 0 ] && [ "$BUDGET_N" -gt 0 ] \
   && [ "$WORK_CPU_NS" -ge $(( WORK_SLOT_S * BUDGET_N * 1000000000 )) ]; then
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) WORK_BUDGET_EXHAUSTED cpu_ns=$WORK_CPU_NS budget_s=$(( WORK_SLOT_S * BUDGET_N ))" >> "$REFUSALS"
    echo "ic_atlas_checkpoint: WORK BUDGET EXHAUSTED -- $(work_status_line "$WORK_CPU_NS")" >&2
    echo "  This checkpoint was stamped past the last work slot and cannot be scored," >&2
    echo "  so nothing was recorded or endorsed. The final /app/out/6_final.odb is excluded" >&2
    echo "  from the trajectory but IS still checked at grade (a broken or missing final" >&2
    echo "  fails that check). Before finishing, re-run your flow or restore your best" >&2
    echo "  database there. (ic_atlas_checkpoint --status shows both budgets.)" >&2
    exit 10
fi
for e in def spef; do
    [ -f "$APP_DIR/out/6_final.$e" ] && cp "$APP_DIR/out/6_final.$e" "$IN_DIR/out/" 2>/dev/null || true
done

# Official verdicts and measurements are intentionally absent from this record.
LINE=$(python3 - "$ITER" "$TS" "$BOOTSTRAP" "$ACTION_LAYER" "$NOTE" \
    "$ODB_SHA256" "$WORK_CPU_NS" "$STAMP_SEQ" <<'PY'
import json
import sys

iteration, timestamp, bootstrap, action, note, digest, cpu, sequence = sys.argv[1:]
record = dict(iter=int(iteration), ts=timestamp, bootstrap=bootstrap == "1",
              evaluation_status="PENDING_HIDDEN_EVALUATION", func_pass=None,
              gl_pass_count=None, gl_total_count=None, drc_count=None,
              signoff_clean=None, wns_ns=None, effcp_ns=None, avg_op_cycles=None,
              perf_ns=None, chip_area_um2=None, power_mw=None, die_area_um2=None,
              core_area_um2=None, action_layer=action, flow_stage="submitted",
              note=note, reason="awaiting_hidden_evaluation", odb_sha256=digest,
              work_cpu_ns=int(cpu), stamp_seq=int(sequence))
print(json.dumps(record, separators=(",", ":"), allow_nan=False))
PY
)
if [ $? -ne 0 ] || ! printf '%s\n' "$LINE" >> "$LOG"; then
    echo "ic_atlas_checkpoint: could not record submission; the root stamp remains registered." >&2
    exit 8
fi
REMAINING=unlimited
[ "$BUDGET_N" -gt 0 ] && REMAINING=$(( BUDGET_N - USED - 1 ))
echo "checkpoint #$ITER registered: PENDING_HIDDEN_EVALUATION (budget remaining: $REMAINING)"
echo "  $(work_status_line "$WORK_CPU_NS") (stamp #$STAMP_SEQ)"

# Preserve the optional source snapshot and the agent's own flow reports.
case "${IC_ATLAS_SNAPSHOT_ARTIFACTS:-}" in
    1|true|yes|on)
        SNAP_DIR="/logs/agent/snapshots/iter_$(printf '%03d' "$ITER")"
        mkdir -p "$SNAP_DIR/artifacts" "$SNAP_DIR/logs"
        [ -f /app/constraint.sdc ] && cp /app/constraint.sdc "$SNAP_DIR/artifacts/" 2>/dev/null || true
        [ -d /app/src ] && cp -r /app/src "$SNAP_DIR/artifacts/src" 2>/dev/null || true
        [ -d /app/flow ] && cp -r /app/flow "$SNAP_DIR/artifacts/flow" 2>/dev/null || true
        printf '%s\n' "$LINE" > "$SNAP_DIR/meta.json"
        ;;
esac
ARCHIVE="$GRADER_DIR/archive_flow_artifacts.sh"
if [ -f "$ARCHIVE" ]; then
    ARCHIVE_BYTES=$(du -sb "$IN_DIR/out" 2>/dev/null | cut -f1)
    AVAILABLE_BYTES=$(df -Pk /logs/agent 2>/dev/null | awk 'NR==2{printf "%.0f", $4 * 1024}')
    FUTURE="$REMAINING"
    [ "$FUTURE" = unlimited ] && FUTURE=1
    SKIP=0
    if [ -n "$ARCHIVE_BYTES" ] && [ -n "$AVAILABLE_BYTES" ] && [ "$FUTURE" -ge 0 ] 2>/dev/null; then
        [ $(( ARCHIVE_BYTES * FUTURE )) -ge "$AVAILABLE_BYTES" ] && SKIP=1
    fi
    if [ "$STORAGE_MB" -gt 0 ] 2>/dev/null; then
        USED_BYTES=$(du -sb /logs/agent 2>/dev/null | cut -f1)
        [ -n "$USED_BYTES" ] && [ "$USED_BYTES" -ge $(( STORAGE_MB * 1048576 )) ] && SKIP=1
    fi
    if [ "$SKIP" -eq 0 ]; then
        IC_ATLAS_ARCH_SRC="$APP_DIR/out" IC_ATLAS_ARCH_DST="$IN_DIR/stages" \
        IC_ATLAS_ARCH_TIER=full IC_ATLAS_ARCH_PRODUCED_BY=agent_flow \
        IC_ATLAS_ARCH_LABEL="iter_$ITER" IC_ATLAS_ENDORSE_OUT="$ENDORSE_OUT" \
            bash "$ARCHIVE" > "$IN_DIR/stages_archive.log" 2>&1 || true
    else
        echo "Optional flow-report archive skipped to reserve space for checkpoint databases." \
            | tee "$IN_DIR/decoration_skipped.txt"
    fi
fi
exit 0
