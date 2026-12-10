#!/bin/bash
set -euo pipefail
/opt/chip/start_oracle.sh
exec "$@"
