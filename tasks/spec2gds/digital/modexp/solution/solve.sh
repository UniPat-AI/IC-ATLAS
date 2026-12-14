#!/bin/bash
# Private reference control; its trajectory reward is measured, not forced to one.
set -euo pipefail
bash /solution/run_reference_flow.sh
ic_atlas_checkpoint --note "private selected reference validation"
echo "Selected reference delivered and registered; hidden qualification is pending."
