#!/bin/sh
set -eu
set +e
python3 -B /opt/chip/compute/compute_verify.py --output /logs/verifier
code=$?
set -e
if [ "$code" -ne 0 ]; then exit "$code"; fi
exec python3 -I -B /tests/wlm_stage.py
