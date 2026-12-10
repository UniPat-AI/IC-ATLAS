#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
mkdir -p /work/activity-build-evidence
apt-get update
apt-get install -y --no-install-recommends g++ make cmake swig bison flex libfl-dev tcl-dev zlib1g-dev libeigen3-dev libfmt-dev pkg-config ca-certificates
dpkg-query -W -f='${Package}\t${Version}\t${Architecture}\n' > /work/activity-build-evidence/installed-packages.tsv
c++ --version > /work/activity-build-evidence/compiler-version.txt
cmake --version > /work/activity-build-evidence/cmake-version.txt
swig -version > /work/activity-build-evidence/swig-version.txt
cp /etc/os-release /work/activity-build-evidence/os-release
for package in libeigen3-dev libfmt-dev tcl8.6-dev gcc-13 g++-13; do
  if test -f "/usr/share/doc/$package/copyright"; then
    cp "/usr/share/doc/$package/copyright" "/work/activity-build-evidence/$package-copyright"
  fi
done
# Original CMake and object paths are /work. The isolated copy is mounted there;
# unchanged objects/CUDD are reused, never linked from the live original tree.
cmake --build /work/build -j2
cmake --install /work/build
/work/install/bin/sta -version > /work/activity-build-evidence/sta-base-version.txt
ldd /work/install/bin/sta > /work/activity-build-evidence/ldd.txt
