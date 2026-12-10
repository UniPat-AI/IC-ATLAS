#!/bin/bash
set -euo pipefail
probe info >/dev/null
exec "$@"
