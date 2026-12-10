#!/bin/bash
# camellia crypto rebuild, step 1/3: build tools + sources from official archives, sha256-verified, then our patch.
# Replays scripts/fetch-sources.sh, build-openssl-ubuntu-3.5.5.sh, build-jitter-final-ssl.sh and patch-deps.py of
# /data/chiprogrambench/work/v2-rollout-qc-20261114/camellia-image (2026-11-14), with the archive pinned to the
# snapshot of that morning and every package version pinned (packages.txt = what the original builder installed).
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
H=/work/camellia-crypto
SNAP=https://snapshot.ubuntu.com/ubuntu/20261114T080000Z
cat > /etc/apt/sources.list.d/ubuntu.sources <<EOF
Types: deb
URIs: $SNAP
Suites: noble noble-updates noble-backports noble-security
Components: main restricted universe multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
EOF
apt-get update
# libzstd-dev is installed later by build.sh: the original builder only got it right before OpenSSL 3.5.5,
# after GnuTLS had been configured (GnuTLS would otherwise pick up zstd)
apt-get install -y --no-install-recommends $(grep -v -e '^#' -e '^libzstd-dev=' $H/packages.txt)
mkdir -p /work/build/ubuntu-3.5.5
cd /work/build
grep -v '^#' $H/sources.txt | while read -r sum url dest; do
  curl -fsSL --retry 5 --max-time 600 "$url" -o "$dest"
  echo "$sum  $dest" | sha256sum -c -
done
# apt-get source openssl=3.0.13-0ubuntu3.16 libgcrypt20=1.10.3-2ubuntu0.2 nettle=3.9.1-2.2build1.1 gnutls28=3.8.3-1.1ubuntu3.6 krb5=1.20.1-6ubuntu2.10
for dsc in openssl_3.0.13-0ubuntu3.16.dsc libgcrypt20_1.10.3-2ubuntu0.2.dsc nettle_3.9.1-2.2build1.1.dsc gnutls28_3.8.3-1.1ubuntu3.6.dsc krb5_1.20.1-6ubuntu2.10.dsc; do
  dpkg-source -x "$dsc"
done
# our patch: drop the Camellia units from nettle, GnuTLS and krb5 (OpenSSL and libgcrypt use configure options)
patch -p0 --no-backup-if-mismatch < $H/source-patches.diff
sha256sum -c $H/source-patches.sha256
# Ubuntu openssl 3.5.5 (orig = the GitHub release tarball) and jitterentropy
cp openssl-3.5.5.tar.gz ubuntu-3.5.5/openssl_3.5.5.orig.tar.gz
(cd ubuntu-3.5.5 && dpkg-source -x openssl_3.5.5-1ubuntu3.2.dsc)
dpkg-source -x jitterentropy-library_3.6.3-1.dsc
