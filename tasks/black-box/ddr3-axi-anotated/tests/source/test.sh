#!/bin/sh
set -eu
python3 -I -B /tests/netlist_shim.py /app/submission /logs/verifier/netlist-normalise.json || true
set +e
python3 -I -B -c 'import sys; sys.path.insert(0,"/tests"); import harbor_entry; from cycle_weighting import install; install(harbor_entry); raise SystemExit(harbor_entry.main("/tests/entry.json"))'
code=$?
set -e
if [ "$code" -ne 0 ]; then exit "$code"; fi
exec python3 -I -B /tests/wlm_stage.py
