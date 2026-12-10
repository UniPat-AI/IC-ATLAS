#!/bin/sh
set -eu
python3 -I -B /tests/netlist_shim.py /app/submission /logs/verifier/netlist-normalise.json || true
set +e
python3 -I -B -c 'import sys; sys.path.insert(0,"/tests"); from gold_entry import run; raise SystemExit(run("/tests/gold-entry-settings.json","/tests/entry.json"))'
code=$?
set -e
if [ "$code" -ne 0 ]; then exit "$code"; fi
exec python3 -I -B /tests/wlm_stage.py
