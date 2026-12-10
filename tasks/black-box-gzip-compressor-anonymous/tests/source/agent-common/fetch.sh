#!/bin/sh
# cpb-fetch OUT SHA256 URL [URL ...]: download OUT from the first URL that answers and has the pinned sha256.
set -eu
out=$1; sum=$2; shift 2
for url in "$@"; do
  if curl -fsSL --retry 5 --retry-delay 5 --connect-timeout 30 -o "$out.part" "$url"; then
    if echo "$sum  $out.part" | sha256sum -c --quiet - >/dev/null 2>&1; then mv "$out.part" "$out"; exit 0; fi
    echo "cpb-fetch: sha256 mismatch from $url" >&2
  else
    echo "cpb-fetch: download failed from $url" >&2
  fi
done
rm -f "$out.part"
echo "cpb-fetch: no source with sha256 $sum for $out" >&2
exit 1
