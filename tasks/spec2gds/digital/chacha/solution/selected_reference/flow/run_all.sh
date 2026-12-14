#!/usr/bin/env bash
# /app/flow/run_all.sh — full reproduction: RTL -> synth -> P&R -> self-checks.
#   /app/flow/run_all.sh [out_dir]      (default /app/out)
# Flow knobs (CORE_UTIL, FLOW_PERIOD, ...) are read from the environment by
# flow.tcl; the defaults there are the delivered configuration.
set -eu -o pipefail
OUT=${1:-/app/out}
export PATH=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:/OpenROAD-flow-scripts/tools/install/yosys/bin:$PATH
mkdir -p "$OUT"
# adders are generated: Han-Carlson for the round adders, Kogge-Stone for the read path
( python3 /app/flow/gen_adder.py hc; python3 /app/flow/gen_adder.py ks chacha_add32f ) \
  | cmp -s - /app/src/chacha_add.v || { echo "chacha_add.v out of date"; exit 1; }
SYN_OUT=$OUT/1_synth.v yosys -c /app/flow/synth.tcl > "$OUT/1_synth.log" 2>&1
SYN_NETLIST=$OUT/1_synth.v OUT_DIR=$OUT openroad -exit /app/flow/flow.tcl > "$OUT/flow.log" 2>&1
ODB=$OUT/6_final.odb openroad -exit /app/flow/check.tcl > "$OUT/check.log" 2>&1
grep "^CHECK" "$OUT/check.log"
/app/flow/signoff.sh "$OUT"
