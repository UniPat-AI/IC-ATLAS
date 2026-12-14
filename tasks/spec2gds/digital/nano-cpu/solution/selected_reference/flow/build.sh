#!/usr/bin/env bash
set -euo pipefail
export NANO_OUT=${NANO_OUT:-/app/out}
mkdir -p "$NANO_OUT"
export TMPDIR="$NANO_OUT/tmp"
mkdir -p "$TMPDIR"
rtl_files=(/app/src/*.v)
if [[ -n "${NANO_RTL:-}" ]]; then rtl_files=("$NANO_RTL"); fi
sha256sum "${rtl_files[@]}" /app/flow/*.tcl /app/flow/*.sh /app/flow/*.py /app/constraint.sdc > "$NANO_OUT/build_inputs.sha256"
yosys -c /app/flow/synth.tcl > "$NANO_OUT/synth.log" 2>&1
/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit /app/flow/flow.tcl > "$NANO_OUT/flow.log" 2>&1
cp "$NANO_OUT/6_final.odb" "$NANO_OUT/6_raw_final.odb"
bash /app/flow/geometry_finish.sh > "$NANO_OUT/geometry_finish.log" 2>&1
sha256sum -c "$NANO_OUT/build_inputs.sha256" > "$NANO_OUT/build_consistency.log"
bash /app/flow/selfcheck.sh > "$NANO_OUT/selfcheck.log" 2>&1
