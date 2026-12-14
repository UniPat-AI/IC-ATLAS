#!/bin/bash
# Full build: synthesis + place & route into $OUT (default /app/out).
#   CORE_UTIL / CTS_MODE / ... are passed through to flow.tcl.
# If place & route fails (e.g. routing congestion) it is retried at a
# slightly lower core utilization.
OUT="${OUT:-/app/out}"
mkdir -p "$OUT"
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
SYNTH_OUT="$OUT" yosys -c /app/flow/synth.tcl > "$OUT/synth.log" 2>&1 || { echo "synth failed"; exit 1; }
UTIL="${CORE_UTIL:-0.85}"
for try in 1 2 3; do
  NETLIST="$OUT/1_synth.v" FLOW_OUT="$OUT" CORE_UTIL="$UTIL" \
    openroad -exit /app/flow/flow.tcl > "$OUT/flow.log" 2>&1
  if grep -q FLOW_DONE "$OUT/flow.log"; then
    echo "build done: $OUT (util $UTIL)"
    exit 0
  fi
  echo "flow failed at util $UTIL"
  mv "$OUT/flow.log" "$OUT/flow_fail_$UTIL.log"
  UTIL=$(python3 -c "print(round($UTIL - 0.03, 2))")
done
exit 1
