#!/bin/bash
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
apt-get install -y --no-install-recommends $(grep -v -e '^#' -e '^libzstd-dev=' $H/packages.txt)
mkdir -p /work/build/ubuntu-3.5.5
cd /work/build
grep -v '^#' $H/sources.txt | while read -r sum url dest; do
  curl -fsSL --retry 5 --max-time 600 "$url" -o "$dest"
  echo "$sum  $dest" | sha256sum -c -
done
for dsc in openssl_3.0.13-0ubuntu3.16.dsc libgcrypt20_1.10.3-2ubuntu0.2.dsc nettle_3.9.1-2.2build1.1.dsc gnutls28_3.8.3-1.1ubuntu3.6.dsc krb5_1.20.1-6ubuntu2.10.dsc; do
  dpkg-source -x "$dsc"
done
patch -p0 --no-backup-if-mismatch < $H/source-patches.diff
sha256sum -c $H/source-patches.sha256
cp openssl-3.5.5.tar.gz ubuntu-3.5.5/openssl_3.5.5.orig.tar.gz
(cd ubuntu-3.5.5 && dpkg-source -x openssl_3.5.5-1ubuntu3.2.dsc)
dpkg-source -x jitterentropy-library_3.6.3-1.dsc
