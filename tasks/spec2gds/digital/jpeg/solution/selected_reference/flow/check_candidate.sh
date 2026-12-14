#!/usr/bin/env bash
set -euo pipefail
: "${INPUT_DIR:?Set INPUT_DIR to a completed routed candidate}"
: "${RESULT_DIR:?Set RESULT_DIR to a new result directory}"
: "${RTL_DIR:?Set RTL_DIR to the matching RTL}"
openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
if [[ -e "$RESULT_DIR/flow_snapshot" ]]; then
    echo "Candidate result already exists: $RESULT_DIR" >&2
    exit 1
fi
mkdir -p "$RESULT_DIR/rtl"
cp "$RTL_DIR"/jpeg*.v "$RESULT_DIR/rtl/"
cp /app/constraint.sdc "$RESULT_DIR/target.sdc"
cp -a /app/flow "$RESULT_DIR/flow_snapshot"
flowroot="$RESULT_DIR/flow_snapshot"
find "$flowroot" -maxdepth 1 -type f \( -name '*.tcl' -o -name '*.sh' -o -name '*.py' \) -exec sed -i "s|/app/flow/|$flowroot/|g" {} +
candidate_result="$RESULT_DIR"
stage="$INPUT_DIR"
fah_done=0
for iteration in $(seq 0 8); do
    if ! rg -q VIOLATED "$stage/drv.rpt" "$stage/antenna.rpt"; then
        if RESULT_DIR="$stage" "$openroad" -exit "$flowroot/verify_odb.tcl" > "$stage/verify_odb.log" 2>&1; then
            if [[ ${FAH_THRESHOLD:-0} != 0 && "$fah_done" == 0 ]]; then
                next_stage="$candidate_result/fulladders"
                mkdir -p "$next_stage"
                if ! env -u TIMING_ECO_PERIOD INPUT_DIR="$stage" RESULT_DIR="$next_stage" AUTO_DRIVERS=1 \
                    ECO_FIXES="$flowroot/remap_fulladders.tcl" FA_SLACK_MAX="$FAH_THRESHOLD" \
                    "$openroad" -exit "$flowroot/eco.tcl" > "$next_stage/flow.log" 2>&1; then
                    if ! rg -q 'GRT-0232' "$next_stage/flow.log"; then exit 1; fi
                    mv "$next_stage/flow.log" "$next_stage/initial_route_failure.log"
                    env -u TIMING_ECO_PERIOD INPUT_DIR="$stage" RESULT_DIR="$next_stage" AUTO_DRIVERS=1 ECO_INIT_ROUTE=1 \
                        ECO_FIXES="$flowroot/remap_fulladders.tcl" FA_SLACK_MAX="$FAH_THRESHOLD" \
                        "$openroad" -exit "$flowroot/eco.tcl" > "$next_stage/flow.log" 2>&1
                fi
                stage="$next_stage"
                fah_done=1
                continue
            fi
            break
        fi
    fi
    if [[ "$iteration" == 8 ]]; then
        echo "Candidate still needs repair after eight passes" >&2
        exit 1
    fi
    next_stage="$candidate_result/eco$iteration"
    mkdir -p "$next_stage"
    if ! INPUT_DIR="$stage" RESULT_DIR="$next_stage" AUTO_DRIVERS=1 "$openroad" -exit "$flowroot/eco.tcl" > "$next_stage/flow.log" 2>&1; then
        if ! rg -q 'GRT-0232' "$next_stage/flow.log"; then
            exit 1
        fi
        mv "$next_stage/flow.log" "$next_stage/initial_route_failure.log"
        INPUT_DIR="$stage" RESULT_DIR="$next_stage" AUTO_DRIVERS=1 ECO_INIT_ROUTE=1 \
            "$openroad" -exit "$flowroot/eco.tcl" > "$next_stage/flow.log" 2>&1
    fi
    stage="$next_stage"
done
cp "$stage"/6_final.{odb,def,v,cdl,spef} "$candidate_result/"
cp "$stage/6_final_pg.v" "$candidate_result/"
export RESULT_DIR="$candidate_result"
bash "$flowroot/signoff.sh" > "$RESULT_DIR/signoff.log" 2>&1
bash "$flowroot/power.sh" > "$RESULT_DIR/power_flow.log" 2>&1
"$openroad" -exit -python "$flowroot/metrics.py" > "$RESULT_DIR/metrics.log" 2>&1
echo "PASS completed candidate: $RESULT_DIR"
