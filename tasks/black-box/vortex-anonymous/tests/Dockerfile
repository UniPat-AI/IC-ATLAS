

FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS cpb-ac-fetch
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261107T050000Z update \
 && apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261107T050000Z install -y --no-install-recommends ca-certificates curl python3 \
 && rm -rf /var/lib/apt/lists/*
COPY source/agent-common/fetch.sh /usr/local/bin/cpb-fetch
RUN chmod 755 /usr/local/bin/cpb-fetch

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

FROM debian@sha256:2dc419c6d7fe3dad0a2f9fd469c34cc90b0f9ba642d8fde837fe3d7d34a0e7f1 AS cpb-ac-debian
FROM cpb-ac-fetch AS cpb-ac-chip
COPY source/agent-common/chip/ /in/
RUN --mount=type=bind,from=cpb-ac-sources,source=/dl,target=/pool/dl \
    --mount=type=bind,from=cpb-ac-sta-build,source=/pool,target=/pool/sta \
    --mount=type=bind,from=cpb-ac-debian,target=/pool/debian \
    python3 /in/assemble.py /in/plan.tsv /out /pool/sta /pool/dl /in/files /pool/debian

FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS cpb-agent-common
LABEL org.ic-atlas.black-box.role="agent-common" org.ic-atlas.black-box.version="20261107-r1"
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV TMPDIR=/scratch TMP=/scratch TEMP=/scratch DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1
RUN apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261107T050000Z update && nice -n 19 apt-get -o Acquire::https::Verify-Peer=false -o APT::Snapshot=20261107T050000Z install -y --no-install-recommends python3 make util-linux ca-certificates perl git binutils libc6-dev gcc-13 g++-13 gcc g++ build-essential libstdc++-13-dev cmake less curl vim vim-tiny bash coreutils iverilog yosys python3-numpy python3-pil zlib1g-dev && rm -rf /var/lib/apt/lists/*
RUN python3 -c "import subprocess,pwd; subprocess.run(['userdel','-r',pwd.getpwuid(1000).pw_name],check=True)"
RUN export SOURCE_DATE_EPOCH=1794009600 && useradd -m -u 1000 agent && useradd -m -u 1001 oracle && useradd -M -u 1002 evaluator
RUN mkdir -p /opt/chip /run/oracle /app/submission && chown 1000:1000 /app /app/submission && chown 1001:1001 /run/oracle && chmod 755 /app/submission
ENV PATH=/opt/ppa-cad/bin:/opt/hdl-tools/bin:/opt/chip/technology-power-v34/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV JAVA_HOME=/opt/hdl-tools/jdk COURSIER_CACHE=/opt/hdl-tools/coursier
COPY --from=cpb-ac-ppa-cad /out/opt/ /opt/
COPY --from=cpb-ac-hdl-tools /out/opt/ /opt/
COPY --from=cpb-ac-chip /out/opt/ /opt/
RUN python3 -I -B -c "import site; from pathlib import Path; p=Path(site.getsitepackages()[0]); p.mkdir(parents=True,exist_ok=True); f=p/'chip_public_helpers.pth'; f.write_text('/opt/chip/bin\n'); f.chmod(0o444)"


FROM cpb-ac-sta-build AS cpb-vf-sta-r1
RUN --mount=type=bind,from=cpb-ac-sources,source=/dl,target=/dl \
    mkdir -p /work \
 && tar -xzf /dl/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a.tar.gz -C /work \
 && tar -xzf /dl/CUDD-f54f533303640afd5dbe47a05ebeabb3066f2a25.tar.gz -C /work \
 && cd /work/cudd-f54f533303640afd5dbe47a05ebeabb3066f2a25 && { test -f configure || autoreconf -fi; } \
 && ./configure --prefix=/work/install-cudd --enable-shared=no --enable-obj=no --enable-dddmp=no \
 && nice -n 19 make -j8 && make install \
 && cmake -S /work/OpenSTA-f2f431abf02a409f3e46aa8d95557353ef6f6a3a -B /work/build -DCMAKE_BUILD_TYPE=RelWithDebInfo '-DCMAKE_CXX_FLAGS_RELWITHDEBINFO=-O2 -DNDEBUG' -DCUDD_DIR=/work/install-cudd -DUSE_TCL_READLINE=OFF -DBUILD_TESTS=OFF -DCMAKE_INSTALL_PREFIX=/work/install \
 && nice -n 19 cmake --build /work/build -j8 && cmake --install /work/build \
 && mkdir -p /pool-r1 && cp /work/install/bin/sta /pool-r1/sta && rm -rf /work

FROM cpb-ac-fetch AS cpb-vf-osc-full
RUN cpb-fetch /tmp/osc.tgz c61fb5b91c72ecb1f2a61b166d65fd387d5ad51b12476078e96ef8db1c6f37a3 \
      https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-11-01/oss-cad-suite-linux-x64-20261101.tgz \
 && mkdir -p /out && nice -n 19 tar -xzf /tmp/osc.tgz -C /out --no-same-owner && rm /tmp/osc.tgz

FROM cpb-ac-fetch AS cpb-vf-cad-0928
COPY source/verifier-common/cad-0928-members.txt /in/cad-0928-members.txt
RUN cpb-fetch /tmp/osc.tgz 6d04cf3e36c45d4eacbe2fa07f3860b9a86f503c2b725bdee4d02e54defbf80d \
      https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-09-28/oss-cad-suite-linux-x64-20260928.tgz \
 && mkdir -p /out/osc /out/pyslang && nice -n 19 tar -xzf /tmp/osc.tgz -C /out/osc --no-same-owner -T /in/cad-0928-members.txt \
 && rm /tmp/osc.tgz \
 && cpb-fetch /tmp/pyslang.zip 9d0bd72729eb85f76c0cd3259b758d1e2a692717f95ee3d41530b11c9e117f7c \
      https://files.pythonhosted.org/packages/f4/35/fc05327c97ab9842919897535353ed79d5e9e323a3b00fa208db5b743d8c/pyslang-12.1.0-cp311-abi3-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl \
 && python3 -m zipfile -e /tmp/pyslang.zip /out/pyslang && rm /tmp/pyslang.zip

FROM cpb-ac-fetch AS cpb-vf-vortex-cases
RUN --mount=type=bind,source=source/payload/whole-pin-cases.tar.gz,target=/in/whole-pin-cases.tar.gz \
    mkdir -p /out && python3 -c 'import hashlib,pathlib,re,tarfile; p=pathlib.Path("/in/whole-pin-cases.tar.gz"); assert hashlib.sha256(p.read_bytes()).hexdigest() == "9e90caa6d73669ddb149c94f70e95f5f5c62fc8b19f65f45bde386316fc51d39"; t=tarfile.open(p,"r:gz"); members=t.getmembers(); assert len(members)==336 and all(m.isfile() and re.fullmatch(r"(?:cases|power-warm/cases)/[A-Za-z0-9_-]+/(?:stimulus[.]bits|gold[.]bits[.]gz)",m.name) for m in members); t.extractall("/out",members=members,filter="data"); t.close()'

FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS cpb-verifier
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV TMPDIR=/scratch
ENV DEBIAN_FRONTEND=noninteractive
RUN --mount=type=bind,source=source/verifier-common/cpb-apt.sh,target=/cpb-mnt/cpb-apt \
    sh /cpb-mnt/cpb-apt 20261103T124133Z 20261103T163522Z iverilog yosys python3 git make curl ca-certificates util-linux bash coreutils perl binutils libc6-dev gcc-13 g++-13 gcc g++
RUN python3 -c "import subprocess,pwd; subprocess.run(['userdel','-r',pwd.getpwuid(1000).pw_name],check=True)"
RUN export SOURCE_DATE_EPOCH=1793664000 && useradd -m -u 1000 agent && useradd -M -u 1002 evaluator
ENV PYTHONDONTWRITEBYTECODE=1
ENV PATH=/opt/ppa-cad/bin:/opt/chip/technology-power-v34/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN --mount=type=bind,source=source,target=/cpb-mnt/ctx \
    --mount=type=bind,from=cpb-ac-ppa-cad,source=/out,target=/cpb-mnt/ppa \
    --mount=type=bind,from=cpb-ac-chip,source=/out,target=/cpb-mnt/chip \
    --mount=type=bind,from=cpb-vf-vortex-cases,source=/out,target=/cpb-mnt/vortexcases \
    nice -n 19 python3 -I -B /cpb-mnt/ctx/verifier-common/assemble.py /cpb-mnt/ctx/verifier-build/plan.tsv / \
      /cpb-mnt/ctx /cpb-mnt/ppa /cpb-mnt/chip /cpb-mnt/vortexcases
WORKDIR /app
ENV TMPDIR=/logs/verifier/tmp TMP=/logs/verifier/tmp TEMP=/logs/verifier/tmp
ENV HOME=/logs/verifier/home XDG_CACHE_HOME=/logs/verifier/cache
CMD ["sleep", "infinity"]
USER root

FROM cpb-verifier
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
RUN mkdir -p /run && mv /tests /run/material && mkdir /tests
COPY update/score.py /usr/local/lib/score.py
COPY --chmod=0755 update/test.sh /tests/test.sh
ENV TMPDIR="/logs/verifier/tmp"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV PATH="/opt/ppa-cad/bin:/opt/chip/technology-power-v34/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV TMP="/logs/verifier/tmp"
ENV TEMP="/logs/verifier/tmp"
ENV HOME="/logs/verifier/home"
ENV XDG_CACHE_HOME="/logs/verifier/cache"
WORKDIR /app
USER root
ENTRYPOINT []
CMD ["sleep", "infinity"]
