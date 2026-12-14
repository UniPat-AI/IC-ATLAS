#!/usr/bin/env bash
set -euo pipefail
: "${INPUT_DIR:?Set INPUT_DIR to a routed candidate}"
: "${RESULT_DIR:?Set RESULT_DIR to a new repair directory}"
if [[ -e "$RESULT_DIR/flow_snapshot" ]]; then
    echo "Repair result already exists: $RESULT_DIR" >&2
    exit 1
fi
mkdir -p "$RESULT_DIR"
cp -a /app/flow "$RESULT_DIR/flow_snapshot"
flowroot="$RESULT_DIR/flow_snapshot"
find "$flowroot" -maxdepth 1 -type f \( -name '*.tcl' -o -name '*.sh' -o -name '*.py' \) -exec sed -i \
    -e "s|/app/flow/|$flowroot/|g" {} +
sha256sum "$INPUT_DIR/6_final.odb" "$INPUT_DIR/6_final.spef" > "$RESULT_DIR/inputs.sha256"
export AUTO_DRIVERS=${AUTO_DRIVERS:-1}
openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
if ! "$openroad" -exit "$flowroot/eco.tcl" > "$RESULT_DIR/flow.log" 2>&1; then
    if ! rg -q 'GRT-0232' "$RESULT_DIR/flow.log"; then exit 1; fi
    mv "$RESULT_DIR/flow.log" "$RESULT_DIR/initial_route_failure.log"
    ECO_INIT_ROUTE=1 "$openroad" -exit "$flowroot/eco.tcl" > "$RESULT_DIR/flow.log" 2>&1
fi
sha256sum -c "$RESULT_DIR/inputs.sha256" > "$RESULT_DIR/input_identity.log"
echo "PASS completed repair: $RESULT_DIR"
