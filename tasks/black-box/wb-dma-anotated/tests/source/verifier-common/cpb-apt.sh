#!/bin/sh
# cpb-apt ARCHIVE_SNAPSHOT SECURITY_SNAPSHOT PACKAGE...
# Install Ubuntu packages exactly as an apt run at an earlier date saw them: the noble, -updates and -backports pockets come
# from snapshot.ubuntu.com at ARCHIVE_SNAPSHOT, noble-security at SECURITY_SNAPSHOT (each is the "Date:" of the InRelease
# that the original run had, so both pockets and the installed versions are those of that run). apt verifies the archive
# signatures, so no TLS peer check is needed. /etc/apt is not touched. The downloaded index files are renamed
# to the names the original archive.ubuntu.com / security.ubuntu.com run left in /var/lib/apt/lists (same bytes).
set -eu
a=$1; s=$2; shift 2
d=$(mktemp -d /cpb-apt.XXXXXX)
cat > "$d/snap.sources" <<SRC
Types: deb
URIs: https://snapshot.ubuntu.com/ubuntu/$a/
Suites: noble noble-updates noble-backports
Components: main universe restricted multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg

Types: deb
URIs: https://snapshot.ubuntu.com/ubuntu/$s/
Suites: noble-security
Components: main universe restricted multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
SRC
o="-o Acquire::https::Verify-Peer=false -o Dir::Etc::SourceList=/dev/null -o Dir::Etc::SourceParts=$d -o Acquire::Retries=5"
apt-get $o update
nice -n 19 apt-get $o install -y --no-install-recommends "$@"
L=/var/lib/apt/lists

for f in "$L"/snapshot.ubuntu.com_ubuntu_${a}_dists_* "$L"/snapshot.ubuntu.com_ubuntu_${s}_dists_*; do
  [ -e "$f" ] || continue
  rest=${f#"$L"/snapshot.ubuntu.com_ubuntu_*_dists_}
  case "$rest" in noble-security*) host=security.ubuntu.com ;; *) host=archive.ubuntu.com ;; esac
  mv "$f" "$L/${host}_ubuntu_dists_$rest"
done

rm -rf "$d"
