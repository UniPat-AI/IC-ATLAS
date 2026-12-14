#!/usr/bin/env bash
set -euo pipefail
export NANO_OUT=${NANO_OUT:-/app/out}
openroad_bin=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
for pass in 0 1 2; do
    "$openroad_bin" -exit /app/flow/canonicalize.tcl > "$NANO_OUT/geometry_export.log" 2>&1
    klayout -b -r /app/flow/gds.py > "$NANO_OUT/geometry_gds.log" 2>&1
    klayout -b -rd "in_gds=$NANO_OUT/6_final.gds" -rd "report_file=$NANO_OUT/drc.rdb" -r /app/pdk/drc/sky130hd.lydrc > "$NANO_OUT/geometry_drc.log" 2>&1
    if klayout -b -r /app/flow/drc_report.py > "$NANO_OUT/geometry_drc_summary.log" 2>&1; then
        exit 0
    fi
    "$openroad_bin" -python -exit /app/flow/wire_geometry.py > "$NANO_OUT/wire_geometry.log" 2>&1
    klayout -b -r /app/flow/plan_area_repairs.py > "$NANO_OUT/area_plan_$pass.log" 2>&1
    cp "$NANO_OUT/area_repairs.json" "$NANO_OUT/area_repairs_$pass.json"
    NANO_REPAIRS="$NANO_OUT/area_repairs_$pass.json" "$openroad_bin" -python -exit /app/flow/extend_wires.py > "$NANO_OUT/area_repair_$pass.log" 2>&1
done
printf 'Geometry repair did not converge; inspect %s/geometry_drc_summary.log\n' "$NANO_OUT" >&2
exit 1
