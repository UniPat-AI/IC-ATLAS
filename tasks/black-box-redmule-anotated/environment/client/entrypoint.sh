#!/bin/sh
set -eu
/opt/chip/runtime/start_oracle.sh
exec "$@"
