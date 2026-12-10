#!/bin/sh
set -eu
mkdir -p /app/submission
install -m 0644 /solution/hardware/dut.v /app/submission/dut.v
