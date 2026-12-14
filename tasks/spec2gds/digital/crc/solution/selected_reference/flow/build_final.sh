#!/bin/bash
set -e
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
XGATE=nand RST_Q=1 RQ_SPLIT=1 NETSTA_WIRE=v2 python3 /app/flow/gen/gen_rtl3.py x s17 0 1.0 2 60000 1.0 1425 > /app/src/lfsr_crc.v
/app/flow/run.sh /app/out PIN_ADJ=0 IMPROVE_PL=1 TD_GPL=1 PLACE_DENS=0.97 CORE_W=39.10 CORE_H=38.08 RST_BUF=none SEED=19
