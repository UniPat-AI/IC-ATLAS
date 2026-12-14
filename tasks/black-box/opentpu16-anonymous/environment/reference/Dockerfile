# opentpu16 reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/cpb-v2opt-opentpu16-reference-20261114@sha256:6753f351... (image ID sha256:aaf3835699b9...).
# Base: task-free-native-v58, rebuilt below (agent-common stage block of WP-A + the n58 block). Inputs: ubuntu@sha256:534baea6
# and debian@sha256:2dc419c6 (Docker Hub); Ubuntu packages from snapshot.ubuntu.com (2026-11-02/05/07 snapshots); OSS CAD Suite
# 2026-11-01, OpenSTA f2f431ab and CUDD f54f5333 (GitHub); Nangate45 files (GitHub); the shipped files in this context
# (hardware/, runtime/ = the task package's environment/reference files; agent-common/ = WP-A's shipped files; rebuild/ =
# build helpers and the n58 /opt/chip plan). runtime/model.vvp and session.vvp are recompiled with the
# receipt argv (runtime/model-receipt.json, out dir /out) and must hash to its sha256 (rebuild/vvp_build.py).
# Build: docker build -t cpb-rebuild/ref-opentpu16:20261126 <this context>

# ==== BEGIN agent-common stage block (ChiprogramBench agent-common 20261107-r1, rebuilt from public sources 2026-11-26) ====
# Embed this block verbatim at the top of a task Dockerfile and ship context/agent-common/ as <build context>/agent-common/;
# the task layers then continue with "FROM cpb-agent-common". Every download is pinned by sha256 (cpb-fetch fails otherwise),
# Ubuntu packages come from snapshot.ubuntu.com at fixed times (apt checks the archive signatures, so TLS peer checks are not
# needed for those), the Nangate Verilog model and its licence (agent-common/nangate/) and four Debian .debs
# (agent-common/debian/) are shipped and sha256-checked, and /opt/chip is verified file by file against
# agent-common/chip/plan.tsv.

FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS cpb-ac-fetch
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261107T050000Z update \
 && apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261107T050000Z install -y --no-install-recommends ca-certificates curl python3 \
 && rm -rf /var/lib/apt/lists/*
COPY source/agent-common/fetch.sh /usr/local/bin/cpb-fetch
RUN chmod 755 /usr/local/bin/cpb-fetch

# /opt/ppa-cad: official OSS CAD Suite 2026-11-01 release, cut down to the kept subtrees (yosys/abc, iverilog, verilator, GHDL,
# the bundled Python 3.11 with Amaranth/cocotb/Migen), plus our native-runtime-manifest.json.
FROM cpb-ac-fetch AS cpb-ac-ppa-cad
COPY source/agent-common/ppa-cad/ /in/
RUN cpb-fetch /tmp/osc.tgz c61fb5b91c72ecb1f2a61b166d65fd387d5ad51b12476078e96ef8db1c6f37a3 \
      https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-11-01/oss-cad-suite-linux-x64-20261101.tgz \
 && mkdir -p /x /out/opt/ppa-cad \
 && nice -n 19 tar -xzf /tmp/osc.tgz -C /x --no-same-owner && rm /tmp/osc.tgz \
 && tar -C /x/oss-cad-suite -cf - -T /in/keep.txt | tar -C /out/opt/ppa-cad -xpf - \
 && rm -rf /x \
 && chmod 644 /out/opt/ppa-cad/lib/libghdlvpi.so \
 && install -m 644 /in/native-runtime-manifest.json /out/opt/ppa-cad/native-runtime-manifest.json

# /opt/hdl-tools: Temurin JDK 21.0.13+9, bsc 2026.07.1 (ubuntu-24.04 build), scala-cli 1.18.0, two exec wrappers and the
# coursier cache (Chisel 7.16.0 + llvm-firtool 1.160.0, SpinalHDL 1.15.1, Scala 2.13.18) from Maven Central; read-only.
FROM cpb-ac-fetch AS cpb-ac-hdl-tools
COPY source/agent-common/hdl-tools/ /in/
RUN mkdir -p /x /out/opt/hdl-tools/bin /out/opt/hdl-tools/firtool/bin \
 && cpb-fetch /tmp/jdk.tgz d7f5d5cf865a2902b70ff549b97586a7d3f234e016f041ab447ea740c7d66d1c \
      https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13%2B9/OpenJDK21U-jdk_x64_linux_hotspot_21.0.13_9.tar.gz \
 && nice -n 19 tar -xzf /tmp/jdk.tgz -C /x --no-same-owner && mv /x/jdk-21.0.13+9 /out/opt/hdl-tools/jdk && rm /tmp/jdk.tgz \
 && cpb-fetch /tmp/bsc.tgz 4e69030f3a28cb819192a3780e20fd174ff7caf30cacf1cdbf2195cce913a933 \
      https://github.com/B-Lang-org/bsc/releases/download/2026.07.1/bsc-2026.07.1-ubuntu-24.04.tar.gz \
 && nice -n 19 tar -xzf /tmp/bsc.tgz -C /x --no-same-owner && mv /x/bsc-2026.07.1-ubuntu-24.04 /out/opt/hdl-tools/bsc && rm /tmp/bsc.tgz \
 && cpb-fetch /tmp/scala-cli.gz eb41442f870bcae75aa5d6622ac96a173dae14fed59f71c97125eb21536bb060 \
      https://github.com/VirtusLab/scala-cli/releases/download/v1.18.0/scala-cli-x86_64-pc-linux.gz \
 && gzip -dc /tmp/scala-cli.gz > /out/opt/hdl-tools/bin/scala-cli && rm /tmp/scala-cli.gz && chmod 755 /out/opt/hdl-tools/bin/scala-cli \
 && echo "0cc959026df8dd78ab93d93fa20baa0fcd5350a15e703cd7a3f7c27c7a9bd4f1  /out/opt/hdl-tools/bin/scala-cli" | sha256sum -c --quiet - \
 && install -m 755 /in/bin/bsc /in/bin/bluetcl /out/opt/hdl-tools/bin/ \
 && ln -s ../jdk/bin/jar /out/opt/hdl-tools/bin/jar && ln -s ../jdk/bin/java /out/opt/hdl-tools/bin/java \
 && ln -s ../jdk/bin/javac /out/opt/hdl-tools/bin/javac && ln -s scala-cli /out/opt/hdl-tools/bin/scala \
 && python3 /in/coursier.py /in/maven.tsv /in/maven-snapshot /out/opt/hdl-tools/coursier \
 && chmod -R a-w /out/opt/hdl-tools && rmdir /x

# Source inputs of /opt/chip: OpenSTA and CUDD source archives (GitHub) and the Nangate45 Liberty/licences
# (OpenROAD-flow-scripts) are downloaded. Shipped and sha256-checked: the official Nangate Verilog model and its licence
# (agent-common/nangate/, the files of github.com/JulianKemmerer/Drexel-ECEC575 at 6f388c0c), and the four Debian trixie
# packages of the bundled STA runtime that are not in the Debian base image (agent-common/debian/, sha256 = Debian archive
# index values).
FROM cpb-ac-fetch AS cpb-ac-sources
RUN mkdir -p /dl/x \
 && cpb-fetch /dl/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a.tar.gz c5635af68eabff46ea532c117c6cea7f736af99b1d57ad3c0860e411bce6aef0 \
      https://github.com/The-OpenROAD-Project/OpenSTA/archive/f2f431abf02a409f3e46aa8d95557353ef6f6a3a.tar.gz \
 && cpb-fetch /dl/CUDD-f54f533303640afd5dbe47a05ebeabb3066f2a25.tar.gz dbe6b90f8745bf1f755953b76f1c639e07f7ee079f4abf18c871ae878f47431d \
      https://github.com/ivmai/cudd/archive/f54f533303640afd5dbe47a05ebeabb3066f2a25.tar.gz \
 && cpb-fetch /dl/NangateOpenCellLibrary_typical.lib 8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1 \
      https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib \
 && cpb-fetch /dl/Nangate45.LICENSE 0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594 \
      https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/LICENSE \
 && cpb-fetch /dl/Nangate45.README.md 0e3c8a8cbe5429552764c6531dc454d64f6aa7c1f7128175b5f06070a3de578d \
      https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/README.md
COPY source/agent-common/nangate/ /in/nangate/
RUN cd /in/nangate && printf '%s  %s\n' \
      7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363 NangateOpenCellLibrary.v \
      361e9d7d8c20713015e441b6d22193b134e06cdc7f407be9625d243f68d5ae8e LICENSE | sha256sum -c --quiet - \
 && cp NangateOpenCellLibrary.v /dl/NangateOpenCellLibrary.v && cp LICENSE /dl/NangateOpenCellLibrary.LICENSE
COPY source/agent-common/debian/ /in/debian/
RUN cd /in/debian && sha256sum -c --quiet SHA256SUMS && for d in *.deb; do dpkg-deb -x "$d" "/dl/x/${d%%_*}"; done

# Patched OpenSTA 3.1.0 (upstream f2f431ab + annotation-source-and-audit.patch), built exactly like the 2026-11-02/03 pipeline
# build: same base image, same Ubuntu packages (snapshot 2026-11-02 19:00 UTC), same /work paths and flags.
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS cpb-ac-sta-build
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261102T190000Z update \
 && apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261102T190000Z install -y --no-install-recommends build-essential cmake swig bison flex libfl-dev tcl-dev zlib1g-dev libeigen3-dev libfmt-dev autoconf automake libtool pkg-config ca-certificates git \
 && rm -rf /var/lib/apt/lists/*
COPY source/agent-common/chip/files/annotation-source-and-audit.patch /in/annotation-source-and-audit.patch
RUN --mount=type=bind,from=cpb-ac-sources,source=/dl,target=/dl \
    mkdir -p /work \
 && tar -xzf /dl/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a.tar.gz -C /work \
 && tar -xzf /dl/CUDD-f54f533303640afd5dbe47a05ebeabb3066f2a25.tar.gz -C /work \
 && cd /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a && patch -p1 < /in/annotation-source-and-audit.patch \
 && cd /work/cudd-f54f533303640afd5dbe47a05ebeabb3066f2a25 && { test -f configure || autoreconf -fi; } \
 && ./configure --prefix=/work/install-cudd --enable-shared=no --enable-obj=no --enable-dddmp=no \
 && nice -n 19 make -j8 && make install \
 && cmake -S /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a -B /work/build -DCMAKE_BUILD_TYPE=RelWithDebInfo '-DCMAKE_CXX_FLAGS_RELWITHDEBINFO=-O2 -DNDEBUG' -DCUDD_DIR=/work/install-cudd -DUSE_TCL_READLINE=OFF -DBUILD_TESTS=OFF -DCMAKE_INSTALL_PREFIX=/work/install \
 && nice -n 19 cmake --build /work/build -j8 && cmake --install /work/build \
 && mkdir -p /pool/power \
 && cp /work/install/bin/sta /pool/sta \
 && cp /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a/power/Power.cc /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a/power/Power.hh /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a/power/Power.i /pool/power/ \
 && cp /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a/LICENSE /pool/OpenSTA.LICENSE \
 && cp /work/cudd-f54f533303640afd5dbe47a05ebeabb3066f2a25/LICENSE /pool/CUDD.LICENSE \
 && for p in libeigen3-dev libfmt-dev tcl8.6-dev gcc-13 g++-13; do cp -L "/usr/share/doc/$p/copyright" "/pool/$p-copyright"; done \
 && rm -rf /work

# /opt/chip: cell library (library/, technology/), patched STA with its private Debian runtime (technology-power-v34/) and
# the shared power overlay packs, assembled by content hash from the inputs above and verified against plan.tsv.
FROM debian@sha256:2dc419c6d7fe3dad0a2f9fd469c34cc90b0f9ba642d8fde837fe3d7d34a0e7f1 AS cpb-ac-debian
FROM cpb-ac-fetch AS cpb-ac-chip
COPY source/agent-common/chip/ /in/
RUN --mount=type=bind,from=cpb-ac-sources,source=/dl,target=/pool/dl \
    --mount=type=bind,from=cpb-ac-sta-build,source=/pool,target=/pool/sta \
    --mount=type=bind,from=cpb-ac-debian,target=/pool/debian \
    python3 /in/assemble.py /in/plan.tsv /out /pool/sta /pool/dl /in/files /pool/debian

# The agent base itself: same instructions, order, users, environment and labels as agent-common 20261107-r1.
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS cpb-agent-common
LABEL org.chiprogrambench.role="agent-common" org.chiprogrambench.version="20261107-r1"
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV TMPDIR=/scratch TMP=/scratch TEMP=/scratch DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1
RUN apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261107T050000Z update && nice -n 19 apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261107T050000Z install -y --no-install-recommends python3 make util-linux ca-certificates perl git binutils libc6-dev gcc-13 g++-13 gcc g++ build-essential libstdc++-13-dev cmake less curl vim vim-tiny bash coreutils iverilog yosys python3-numpy python3-pil zlib1g-dev && rm -rf /var/lib/apt/lists/*
RUN python3 -c "import subprocess,pwd; subprocess.run(['userdel','-r',pwd.getpwuid(1000).pw_name],check=True)"
RUN export SOURCE_DATE_EPOCH=1794009600 && useradd -m -u 1000 agent && useradd -m -u 1001 oracle && useradd -M -u 1002 evaluator
RUN mkdir -p /opt/chip /run/oracle /app/submission && chown 1000:1000 /app /app/submission && chown 1001:1001 /run/oracle && chmod 755 /app/submission
ENV PATH=/opt/ppa-cad/bin:/opt/hdl-tools/bin:/opt/chip/technology-power-v34/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV JAVA_HOME=/opt/hdl-tools/jdk COURSIER_CACHE=/opt/hdl-tools/coursier
# Copy the parent directory so the tool roots keep their own modes (/opt/hdl-tools is read-only, 0555).
COPY --from=cpb-ac-ppa-cad /out/opt/ /opt/
COPY --from=cpb-ac-hdl-tools /out/opt/ /opt/
COPY --from=cpb-ac-chip /out/opt/ /opt/
RUN python3 -I -B -c "import site; from pathlib import Path; p=Path(site.getsitepackages()[0]); p.mkdir(parents=True,exist_ok=True); f=p/'chip_public_helpers.pth'; f.write_text('/opt/chip/bin\n'); f.chmod(0o444)"
# ==== END agent-common stage block ====

# --- helper: Nangate45 cell library files: ORFS 202c7fcc Liberty, licence and README; the official Verilog model and its
# licence shipped in agent-common/nangate/ (Drexel-ECEC575 6f388c0c files) (all sha256 pinned)
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS nangate
ADD https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib /dl/cells.lib
ADD https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/LICENSE /dl/Nangate45.LICENSE
ADD https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/README.md /dl/Nangate45.README.md
COPY --chmod=0600 source/agent-common/nangate/NangateOpenCellLibrary.v /dl/NangateOpenCellLibrary.v
COPY --chmod=0600 source/agent-common/nangate/LICENSE /dl/LICENSE
RUN printf '%s  %s\n' \
      8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1 /dl/cells.lib \
      0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594 /dl/Nangate45.LICENSE \
      0e3c8a8cbe5429552764c6531dc454d64f6aa7c1f7128175b5f06070a3de578d /dl/Nangate45.README.md \
      7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363 /dl/NangateOpenCellLibrary.v \
      361e9d7d8c20713015e441b6d22193b134e06cdc7f407be9625d243f68d5ae8e /dl/LICENSE | sha256sum -c -

# --- helper: official OSS CAD Suite 2026-11-01 release, cut to the 1,182 native-four-tools members (yosys/abc, iverilog/vvp,
# verilator and their runtime libraries) plus our native-runtime-manifest.json; this is /opt/ppa-cad of the old carrier
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc1101
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-11-01/oss-cad-suite-linux-x64-20261101.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20261101-native-four-tools-files.txt source/rebuild/native-runtime-manifest.json /dl/
RUN echo "c61fb5b91c72ecb1f2a61b166d65fd387d5ad51b12476078e96ef8db1c6f37a3  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /out/opt/ppa-cad \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /out/opt/ppa-cad --strip-components=1 --no-recursion -T /dl/osc20261101-native-four-tools-files.txt \
 && install -m 644 /dl/native-runtime-manifest.json /out/opt/ppa-cad/native-runtime-manifest.json \
 && rm /dl/oss-cad-suite.tgz

# ==== BEGIN task-free-native-v58 stage block (the shared native runtime base of the ita/hw/opentpu16/vortex references) ====
# The original base (local image 4c45d11b64f8, label chip.runtime_base=task-free-native-v58) was a flattened `docker import`
# (no /tmp, no ubuntu label). It is rebuilt as a root filesystem stage copied into FROM scratch with the import's config.
# Needs the agent-common stage block above (cpb-ac-fetch/-sources/-sta-build/-debian) and the osc1101 stage.

# OpenSTA 3.1.0 f2f431ab *without* the annotation patch (= /opt/chip/technology-power/install/bin/sta, 58cff002), built
# like cpb-ac-sta-build: same base image, Ubuntu snapshot 2026-11-02 19:00 UTC, /work paths and flags.
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS n58-sta-plain
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261102T190000Z update \
 && apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261102T190000Z install -y --no-install-recommends build-essential cmake swig bison flex libfl-dev tcl-dev zlib1g-dev libeigen3-dev libfmt-dev autoconf automake libtool pkg-config ca-certificates git \
 && rm -rf /var/lib/apt/lists/*
RUN --mount=type=bind,from=cpb-ac-sources,source=/dl,target=/dl \
    mkdir -p /work \
 && tar -xzf /dl/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a.tar.gz -C /work \
 && tar -xzf /dl/CUDD-f54f533303640afd5dbe47a05ebeabb3066f2a25.tar.gz -C /work \
 && cd /work/cudd-f54f533303640afd5dbe47a05ebeabb3066f2a25 && { test -f configure || autoreconf -fi; } \
 && ./configure --prefix=/work/install-cudd --enable-shared=no --enable-obj=no --enable-dddmp=no \
 && nice -n 19 make -j8 && make install \
 && cmake -S /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a -B /work/build -DCMAKE_BUILD_TYPE=RelWithDebInfo '-DCMAKE_CXX_FLAGS_RELWITHDEBINFO=-O2 -DNDEBUG' -DCUDD_DIR=/work/install-cudd -DUSE_TCL_READLINE=OFF -DBUILD_TESTS=OFF -DCMAKE_INSTALL_PREFIX=/work/install \
 && nice -n 19 cmake --build /work/build -j8 && cmake --install /work/build \
 && mkdir -p /pool-plain && cp /work/install/bin/sta /pool-plain/sta && rm -rf /work

# /opt/chip of the base: technology/ (Debian opensta runtime), technology-power/ (unpatched build above) and
# technology-power-v34/ (identical to agent-common's), assembled by content hash and verified against rebuild/n58/chip-plan.tsv.
FROM cpb-ac-fetch AS n58-chip
COPY source/agent-common/chip/assemble.py /in/assemble.py
COPY source/rebuild/n58/chip-plan.tsv /in/chip-plan.tsv
COPY source/rebuild/n58/files/ /in/n58-files/
RUN --mount=type=bind,from=cpb-ac-sources,source=/dl,target=/pool/dl \
    --mount=type=bind,from=cpb-ac-sta-build,source=/pool,target=/pool/sta \
    --mount=type=bind,from=n58-sta-plain,source=/pool-plain,target=/pool/plain \
    --mount=type=bind,from=cpb-ac-debian,target=/pool/debian \
    --mount=type=bind,source=source/agent-common/chip/files,target=/pool/files \
    cd /in/n58-files && for f in *__*; do mkdir -p "/pool/n58/$(dirname "$(echo "$f" | sed 's#__#/#g')")" && cp "$f" "/pool/n58/$(echo "$f" | sed 's#__#/#g')"; done \
 && python3 /in/assemble.py /in/chip-plan.tsv /out /pool/sta /pool/plain /pool/dl /pool/files /pool/n58 /pool/debian

# Root filesystem of the base: ubuntu + the native build/runtime packages (package lists kept), the agent/oracle/evaluator
# accounts, /opt/ppa-cad (native-four-tools) and /opt/chip; /tmp removed as in the import.
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS n58-rootfs
ENV DEBIAN_FRONTEND=noninteractive
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261105T145400Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 build-essential gcc-13 g++-13 binutils libc6-dev perl git make curl ca-certificates util-linux \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && cd /var/lib/apt/lists && rm -f archive.ubuntu.com_* security.ubuntu.com_* \
 && for f in snapshot.ubuntu.com_ubuntu_20261105T145400Z_dists_*; do s=${f#snapshot.ubuntu.com_ubuntu_20261105T145400Z_}; case $s in dists_noble-security_*) h=security;; *) h=archive;; esac; mv "$f" "$h.ubuntu.com_ubuntu_$s"; done
# SOURCE_DATE_EPOCH = 2026-11-05 keeps the original /etc/shadow change day (20762)
RUN export SOURCE_DATE_EPOCH=1793836800 && usermod -l agent -d /nonexistent ubuntu && groupmod -n agent ubuntu && useradd -m -u 1001 oracle && useradd -M -u 1002 evaluator
COPY --from=osc1101 /out/opt/ /opt/
COPY --from=n58-chip /out/opt/ /opt/
RUN rm -rf /tmp

FROM scratch AS n58
COPY --from=n58-rootfs / /
ENV PATH=/opt/ppa-cad/bin:/opt/chip/technology-power/bin:/opt/chip/technology/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive TMPDIR=/scratch PYTHONDONTWRITEBYTECODE=1 MAKEFLAGS=-j2 YOSYS_MAX_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 GOMAXPROCS=1
LABEL chip.runtime_base=task-free-native-v58
CMD ["sleep", "infinity"]
# ==== END task-free-native-v58 stage block ====

# --- task layers of the ita reference role, replayed in the original order
FROM n58 AS system
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV TMPDIR=/scratch
ENV PYTHONDONTWRITEBYTECODE=1
ENV REFERENCE_DIAGNOSTICS=/scratch/reference/diagnostics.log
ENV DEBIAN_FRONTEND=noninteractive
RUN if ! getent passwd 1001 >/dev/null; then useradd -m -u 1001 oracle; fi
ENV PATH=/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
COPY --from=osc1101 /out/opt/ppa-cad/ /opt/ppa-cad/

# --- helper: recompile model.vvp / session.vvp exactly as the receipt (native-four-tools Icarus, official flags and cells)
FROM system AS compile
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/oracle/NangateOpenCellLibrary.v
COPY source/hardware/chip_model.v /opt/oracle/chip_model.v
COPY source/runtime/chip_replay.v source/runtime/chip_session.v /opt/chip/private/probe/
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: the reference role's own files with their final owner/mode
FROM system AS circuit-base
RUN mkdir -p /opt/chip/private /opt/chip/private/probe /opt/oracle /run/oracle /scratch/reference \
 && chown 1001:1001 /opt/chip/private /opt/chip/private/probe /opt/oracle /run/oracle /scratch/reference \
 && chmod 700 /opt/chip/private /opt/chip/private/probe /opt/oracle \
 && chmod 755 /run/oracle /scratch/reference
COPY --from=compile --chown=1001:1001 --chmod=0600 /out/model.vvp /opt/chip/private/probe/model.vvp
COPY --from=compile --chown=1001:1001 --chmod=0600 /out/session.vvp /opt/chip/private/probe/session.vvp
COPY --from=nangate --chown=1001:1001 --chmod=0400 /dl/NangateOpenCellLibrary.v /opt/oracle/NangateOpenCellLibrary.v
COPY --chown=1001:1001 --chmod=0600 source/runtime/chip_replay.v source/runtime/chip_session.v source/runtime/model-receipt.json source/runtime/output-qualify.json source/runtime/output_qualify.py source/runtime/ports.json source/runtime/ports.py source/runtime/probe.py source/runtime/replay_runtime.py source/runtime/replay_service.py source/runtime/service-config.json /opt/chip/private/probe/
COPY --chown=1001:1001 --chmod=0400 source/hardware/simulation.json /opt/oracle/
COPY --chown=1001:1001 --chmod=0600 source/hardware/chip_model.v /opt/oracle/
USER 1001:1001
RUN python3 -I -B -c "import os,sys,pathlib; assert os.geteuid()==1001; assert all(os.access(p,os.X_OK) for p in ['/opt','/opt/chip','/opt/chip/private','/opt/chip/private/probe']); sys.path.insert(0,'/opt/chip/private/probe'); import replay_service; from replay_runtime import Settings; s=Settings.read('/opt/chip/private/probe/service-config.json'); assert os.access(s.config['vvp_path'],os.X_OK); p=pathlib.Path(s.config['work_root'])/'.permission-preflight'; p.write_bytes(b''); p.unlink(); print('reference UID1001 installation preflight passed')"
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/chip/private/probe/replay_service.py", "--config", "/opt/chip/private/probe/service-config.json"]

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV DEBIAN_FRONTEND="noninteractive"
ENV TMPDIR="/scratch"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV MAKEFLAGS="-j2"
ENV YOSYS_MAX_THREADS="1"
ENV OMP_NUM_THREADS="1"
ENV OPENBLAS_NUM_THREADS="1"
ENV GOMAXPROCS="1"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference/diagnostics.log"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip/private/probe/replay_service.py", "--config", "/opt/chip/private/probe/service-config.json"]
