#!/bin/sh
set -eu
/opt/circuit/start_oracle.sh
exec "$@"
