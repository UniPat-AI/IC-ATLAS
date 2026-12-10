#!/bin/bash
set -euo pipefail
mkdir -p /work/build-evidence
cd /work/cudd-f54f533303640afd5dbe47a05ebeabb3066f2a25
if test ! -f configure; then autoreconf -fi; fi
./configure --prefix=/work/install-cudd --enable-shared=no --enable-obj=no --enable-dddmp=no
make -j4
make install
cmake -S /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a -B /work/build -DCMAKE_BUILD_TYPE=RelWithDebInfo '-DCMAKE_CXX_FLAGS_RELWITHDEBINFO=-O2 -DNDEBUG' -DCUDD_DIR=/work/install-cudd -DUSE_TCL_READLINE=OFF -DBUILD_TESTS=OFF -DCMAKE_INSTALL_PREFIX=/work/install
cmake --build /work/build -j4
cmake --install /work/build
/work/install/bin/sta -version > /work/build-evidence/sta-version.txt
ldd /work/install/bin/sta > /work/build-evidence/ldd.txt
