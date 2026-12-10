#!/bin/bash
# camellia crypto rebuild, step 3/3: strip the nine outputs into /out/rootfs (scripts/stage-image.py of 2026-11-14:
# copy, strip --strip-unneeded, chmod) and report how each compares with the binaries of the original image.
set -euo pipefail
H=/work/camellia-crypto
mkdir -p /out/rootfs
grep -v '^#' $H/expected-binaries.txt | while read -r src usum dst ssum mode; do
  mkdir -p "/out/rootfs/$(dirname "$dst")"
  cp "/work/build/$src" "/out/rootfs/$dst"
  strip --strip-unneeded "/out/rootfs/$dst"
  chmod "$mode" "/out/rootfs/$dst"
  got_u=$(sha256sum "/work/build/$src" | cut -d' ' -f1); got_s=$(sha256sum "/out/rootfs/$dst" | cut -d' ' -f1)
  echo "$dst unstripped=$([ "$got_u" = "$usum" ] && echo same || echo DIFF) stripped=$([ "$got_s" = "$ssum" ] && echo same || echo DIFF) $got_s"
done | tee /out/compare.txt
