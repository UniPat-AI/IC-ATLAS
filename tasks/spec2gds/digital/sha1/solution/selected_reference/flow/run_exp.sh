#!/bin/bash
# run_exp.sh <name> <netlist> [ENV=VAL ...] : exploration run of flow.tcl into runs/<name>
n=$1; net=$2; shift 2
mkdir -p /app/flow/runs/$n && cd /app/flow/runs/$n
env FLOW_NETLIST=$net FLOW_OUT=/app/flow/runs/$n "$@" \
  /OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit /app/flow/flow.tcl > /app/flow/runs/$n/flow.log 2>&1
echo "$n $(grep '^STAGE' /app/flow/runs/$n/flow.log | tail -1) $(grep -A10 '^Group' /app/flow/runs/$n/flow.log | grep '^Total' | tail -1 | awk '{print "P="$5}')"
