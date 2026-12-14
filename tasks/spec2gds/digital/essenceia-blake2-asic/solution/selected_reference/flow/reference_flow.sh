#!/bin/bash
# Private reference flow; installed only with /solution for oracle verification.
set -uo pipefail

APP="${IC_ATLAS_APP_DIR:-/app}"
GRADER_DIR="${IC_ATLAS_GRADER_DIR:-/etc/ic_atlas}"
WORK=/tmp/ic_atlas_orfs_boot
BOOT_FLOW="${IC_ATLAS_REFERENCE_FLOW:?private reference flow not prepared}"
CFG="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/reference_config.mk"
FLOW_TIMEOUT="${IC_ATLAS_BOOT_TIMEOUT:-10800}"

# Pre-flight refusal: NOTHING has been executed, so the caller must not charge
# the single-use entitlement for it (exit 2, distinct from a flow failure).
refuse() {
    echo "IC_ATLAS_INFO=bootstrap_refused=$1"
    echo "IC_ATLAS_CHECK=REFUSED:flow:preflight"
    exit 2
}

if [ ! -d "$BOOT_FLOW" ] || [ ! -f "$CFG" ]; then
    refuse "missing_sealed_flow_or_config"
fi

# Sealed-config readers (keeps this script design-agnostic; the config is
# root-owned and read-only, so these values are not agent-writable).
cfg_val() {
    sed -n "s/^[[:space:]]*export[[:space:]]*$1[[:space:]]*=[[:space:]]*\(.*\)\$/\1/p" \
        "$CFG" | head -1 | tr -d '[:space:]'
}
NICK=$(cfg_val DESIGN_NICKNAME); NICK="${NICK:-design}"
BOOT_CLK=$(cfg_val IC_ATLAS_BOOT_CLK_NS)
BOOT_SEED=$(cfg_val IC_ATLAS_BOOT_SEED)   # no default: the config is authoritative
case "$BOOT_CLK" in
    ''|*[!0-9.]*) refuse "sealed_config_missing_clk_pin" ;;
esac
case "$BOOT_SEED" in
    ''|*[!0-9]*) refuse "sealed_config_bad_seed_pin" ;;
esac

# --- Stage the agent's current submissions (fresh every run) ------------------
rm -rf "$WORK"
mkdir -p "$WORK/src" "$WORK/work"
if [ ! -d "$APP/src" ] || [ -z "$(ls "$APP"/src/*.v "$APP"/src/*.sv 2>/dev/null)" ] \
   || [ ! -f "$APP/constraint.sdc" ]; then
    refuse "missing_inputs"
fi
cp "$APP"/src/*.v  "$WORK/src/" 2>/dev/null || true
cp "$APP"/src/*.sv "$WORK/src/" 2>/dev/null || true
[ -d "$APP/src/include" ] && cp -r "$APP/src/include" "$WORK/src/include"

# --- Pin the flow clock to the sealed reference period ------------------------
# Everything else in the agent's SDC (clock port and name, io percentage, timing
# exceptions) is honoured verbatim — only the period is overridden, and only
# where it is stated unambiguously. A period the pin cannot rewrite (computed
# expression, no create_clock at all) is a refusal, not a silent pass-through:
# passing such a file through would restore exactly the loophole this closes.
STAGED="$WORK/src/constraint.sdc"
if ! grep -qE '^[[:space:]]*create_clock' "$APP/constraint.sdc"; then
    refuse "sdc_has_no_create_clock"
fi
if grep -E '^[[:space:]]*(create_clock|set[[:space:]]+clk_period)' "$APP/constraint.sdc" \
        | grep -q 'expr'; then
    refuse "sdc_clock_period_is_an_expression"
fi
awk -v clk="$BOOT_CLK" '
    /^[[:space:]]*set[[:space:]]+clk_period[[:space:]]/ {
        print "set clk_period " clk; next }
    /^[[:space:]]*create_clock/ {
        sub(/-period[[:space:]]+[^[:space:]]+/, "-period " clk); print; next }
    { print }
' "$APP/constraint.sdc" > "$STAGED"
# Verify: no period specification survives at a value other than the sealed one.
if grep -E '^[[:space:]]*set[[:space:]]+clk_period[[:space:]]|-period' "$STAGED" \
        | grep -vE -- "(set[[:space:]]+clk_period[[:space:]]+${BOOT_CLK}([[:space:]]|\$)|-period[[:space:]]+${BOOT_CLK}([[:space:]]|\$))" \
        | grep -q .; then
    refuse "sdc_clock_period_not_pinnable"
fi
echo "IC_ATLAS_INFO=boot_clk_ns=$BOOT_CLK"
echo "IC_ATLAS_INFO=boot_seed=$BOOT_SEED"

# --- Thread budget: pin NUM_CORES to the cgroup quota (v1 AND v2 hosts) -------
CG_QUOTA=""
if [ -f /sys/fs/cgroup/cpu.max ]; then
    read -r q p < /sys/fs/cgroup/cpu.max
    if [ "$q" != "max" ] && [ -n "$p" ] && [ "$p" -gt 0 ]; then
        CG_QUOTA=$(( q / p ))
    fi
elif [ -f /sys/fs/cgroup/cpu/cpu.cfs_quota_us ]; then
    q=$(cat /sys/fs/cgroup/cpu/cpu.cfs_quota_us 2>/dev/null)
    p=$(cat /sys/fs/cgroup/cpu/cpu.cfs_period_us 2>/dev/null)
    if [ -n "$q" ] && [ "$q" -gt 0 ] && [ -n "$p" ] && [ "$p" -gt 0 ]; then
        CG_QUOTA=$(( q / p ))
    fi
fi
NUM_CORES="${IC_ATLAS_NUM_CORES:-${CG_QUOTA:-$(nproc)}}"
[ "$NUM_CORES" -lt 1 ] && NUM_CORES=1
echo "IC_ATLAS_INFO=num_cores=$NUM_CORES"

# --- Run the sealed flow (seed from the sealed config; fixed sealed config) ---
# The seed lives in the sealed config, NOT in an env var: the reference
# measurement has to be able to vary it to measure placement noise (a fixed seed
# measures determinism, not noise), while the agent must have no way to re-roll
# placement — so the sealed config is the seed's only writer and no environment
# variable is consulted.
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1 || true
T0=$(date +%s)
timeout "$FLOW_TIMEOUT" make -C "$BOOT_FLOW" \
    FLOW_HOME="$BOOT_FLOW" \
    DESIGN_CONFIG="$CFG" \
    WORK_HOME="$WORK/work" \
    GPL_RANDOM_SEED="$BOOT_SEED" OR_SEED="$BOOT_SEED" \
    NUM_CORES="$NUM_CORES" \
    finish > "$WORK/flow.log" 2>&1
RC=$?
T1=$(date +%s)
echo "IC_ATLAS_METRIC=flow_wall_sec=$(( T1 - T0 ))"

RES="$WORK/work/results/sky130hd/$NICK/base"
LOGS="$WORK/work/logs/sky130hd/$NICK/base"
REPS="$WORK/work/reports/sky130hd/$NICK/base"
STAGE="none"
[ -f "$RES/1_synth.odb" ]     && STAGE="synth"
[ -f "$RES/2_floorplan.odb" ] && STAGE="floorplan"
[ -f "$RES/3_place.odb" ]     && STAGE="place"
[ -f "$RES/4_cts.odb" ]       && STAGE="cts"
[ -f "$RES/5_route.odb" ]     && STAGE="route"
[ -f "$RES/6_final.v" ] && [ -f "$RES/6_final.odb" ] && STAGE="finish"
echo "IC_ATLAS_METRIC=flow_stage_reached=$STAGE"
[ $RC -eq 124 ] && echo "IC_ATLAS_INFO=flow_timeout=after_${FLOW_TIMEOUT}s"

# --- Worked example: keep EVERYTHING visible, success or failure --------------
EX="$APP/orfs_example"
rm -rf "$EX"
mkdir -p "$EX"
[ -d "$LOGS" ] && cp -r "$LOGS" "$EX/logs"
[ -d "$REPS" ] && cp -r "$REPS" "$EX/reports"
if [ -d "$RES" ]; then
    mkdir -p "$EX/results"
    cp "$RES"/*.odb "$RES"/*.v "$RES"/*.sdc "$EX/results/" 2>/dev/null || true
fi
cp "$WORK/flow.log" "$EX/flow.log" 2>/dev/null || true
# readable copy of the stage scripts the flow executed (learn from them; your
# own flow may adapt their ideas — what is prohibited is re-invoking the
# push-button orchestration itself)
cp -r "$BOOT_FLOW/scripts" "$EX/scripts" 2>/dev/null || true
chmod -R u+rw "$EX" 2>/dev/null || true

if [ "$STAGE" = "finish" ] && [ $RC -eq 0 ]; then
    mkdir -p "$APP/out"
    cp "$RES/6_final.odb" "$APP/out/6_final.odb"
    [ -f "$RES/6_final.def" ]  && cp "$RES/6_final.def"  "$APP/out/6_final.def"
    [ -f "$RES/6_final.spef" ] && cp "$RES/6_final.spef" "$APP/out/6_final.spef"
    echo "IC_ATLAS_CHECK=PASS:flow:completed"
    echo "IC_ATLAS_INFO=orfs_example=$EX"
    exit 0
else
    echo "IC_ATLAS_CHECK=FAIL:flow:completed"
    tail -20 "$WORK/flow.log" 2>/dev/null | sed 's/^/FLOWLOG: /'
    exit 1
fi
