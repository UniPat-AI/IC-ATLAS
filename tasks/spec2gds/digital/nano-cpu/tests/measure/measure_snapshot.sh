#!/usr/bin/env bash



set -uo pipefail

GRADER_DIR="${IC_ATLAS_GRADER_DIR:-/etc/ic_atlas}"
ITER="${1:?usage: measure_snapshot.sh <iter>}"
IN_DIR="/logs/agent/checkpoint_inputs/iter_$(printf '%03d' "$ITER" 2>/dev/null || echo "$ITER")"
GLSIM_LIB="${IC_ATLAS_GLSIM_LIB:-/opt/pdk/sky130hd/verilog/sky130_fd_sc_hd_glsim.v}"
ENDORSE_OUT="${IC_ATLAS_ENDORSE_OUT:-/tmp/ic_atlas_endorse}"
if [ -d /atlas_diagnostics ] && [ -r /etc/ic_atlas/anchor_capture.sh ]; then
    source /etc/ic_atlas/anchor_capture.sh
    atlas_diag_start snapshot /atlas_diagnostics /tmp/ic_atlas_orfs_boot /app/orfs_example "$ENDORSE_OUT" || exit 2
fi
trap 'snapshot_rc=$?; if declare -F atlas_diag_finish >/dev/null; then atlas_diag_finish "$snapshot_rc"; fi; rm -f "${GL_OUT:-}"; exit "$snapshot_rc"' EXIT







if [ ! -r "$GRADER_DIR/reference_tb.v" ]; then
    echo "measure_snapshot: no graded testbench at $GRADER_DIR/reference_tb.v" >&2
    echo "  (set IC_ATLAS_GRADER_DIR to the verifier's measure dir)" >&2
    exit 2
fi














if [ ! -d "$IN_DIR" ] || [ ! -f "$IN_DIR/out/6_final.odb" ]; then
    echo "IC_ATLAS_INFO=measure_missing_odb=$IN_DIR/out/6_final.odb"
    echo "measure_snapshot: the archived database for iteration $ITER is gone" >&2
    echo "  ($IN_DIR/out/6_final.odb). That file is the grader's own input, written" >&2
    echo "  by ic_atlas_checkpoint -- its absence is an infrastructure fault, NOT a" >&2
    echo "  functional failure of the submission." >&2
    exit 2
fi





source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1 || exit 2
python3 "$GRADER_DIR/backend_verifier/task_adapter.py" \
    --odb "$IN_DIR/out/6_final.odb" --sdc "$GRADER_DIR/measure.sdc" \
    --top Nano_cpu --testbench "$GRADER_DIR/reference_tb.v" \
    --glsim-lib "$GLSIM_LIB" --profile "$GRADER_DIR/backend_profile.json" \
    --check-policy "$GRADER_DIR/grading_checks.json" \
    --evaluation-inputs-file "${IC_ATLAS_EVALUATION_INPUTS_FILE:?missing trusted evaluation inputs}" \
    --output "$ENDORSE_OUT" --mode history
adapter_rc=$?
exit "$adapter_rc"
