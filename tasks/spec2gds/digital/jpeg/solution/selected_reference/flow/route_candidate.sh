#!/usr/bin/env bash
set -euo pipefail
: "${RTL_DIR:?Set RTL_DIR to the synthesized candidate}"
: "${RESULT_DIR:?Set RESULT_DIR to a new route directory}"
if [[ -e "$RESULT_DIR/flow_snapshot" ]]; then
    echo "Route result already exists: $RESULT_DIR" >&2
    exit 1
fi
mkdir -p "$RESULT_DIR"
cp -a /app/flow "$RESULT_DIR/flow_snapshot"
cp "$RTL_DIR/1_synth.v" "$RESULT_DIR/1_synth.v"
cp /app/constraint.sdc "$RESULT_DIR/target.sdc"
sha256sum "$RTL_DIR"/jpeg*.v "$RTL_DIR"/fa_map.v "$RTL_DIR"/synth_run.tcl \
    "$RTL_DIR"/1_synth.v > "$RESULT_DIR/inputs.sha256"
flowroot="$RESULT_DIR/flow_snapshot"
find "$flowroot" -maxdepth 1 -type f \( -name '*.tcl' -o -name '*.sh' -o -name '*.py' \) -exec sed -i \
    -e "s|/app/flow/|$flowroot/|g" \
    -e "s|/app/constraint.sdc|$RESULT_DIR/target.sdc|g" {} +
export NETLIST="$RESULT_DIR/1_synth.v"
export SETUP_PERIOD=${SETUP_PERIOD:-4.5}
export CTS_CLUSTER_SIZE=${CTS_CLUSTER_SIZE:-60}
export CTS_CLUSTER_DIAMETER=${CTS_CLUSTER_DIAMETER:-100}
export UTILIZATION=${UTILIZATION:-30}
export DENSITY=${DENSITY:-0.50}
printf '%s=%s\n' SETUP_PERIOD "$SETUP_PERIOD" CTS_CLUSTER_SIZE "$CTS_CLUSTER_SIZE" \
    CTS_CLUSTER_DIAMETER "$CTS_CLUSTER_DIAMETER" UTILIZATION "$UTILIZATION" \
    DENSITY "$DENSITY" > "$RESULT_DIR/route_settings.txt"
/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit "$flowroot/physical.tcl" \
    > "$RESULT_DIR/flow.log" 2>&1
sha256sum -c "$RESULT_DIR/inputs.sha256" > "$RESULT_DIR/input_identity.log"
echo "PASS completed initial route: $RESULT_DIR"
