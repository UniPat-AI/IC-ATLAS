# cores_veer_eh1 reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/cpb-v2opt-cores_veer_eh1-reference-20261114@sha256:8f4efe17... (image ID sha256:e3651167e3d6...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub); Ubuntu packages and package lists from snapshot.ubuntu.com 20261106T181700Z;
# OSS CAD Suite 2026-11-01 (GitHub release asset); Nangate45 files (GitHub); the shipped files in this context (hardware/,
# runtime/ = the task package's environment/reference files; rebuild/ = build helpers).
# The original build ran runtime/build_reference.py, which compiles model.vvp and writes compile-receipt.json/service-config.json
# (with timings). Here model.vvp is recompiled with the receipt's argv/cwd and must hash to the receipt's sha256; the receipt,
# config and empty compile.log are the package's copies. Build: docker build -t cpb-rebuild/ref-cores_veer_eh1:20261126 <this context>

# --- helper: Nangate45 cell library files: ORFS 202c7fcc Liberty, licence and README; the official Verilog model and its
# licence shipped in rebuild/nangate/ (Drexel-ECEC575 6f388c0c files) (all sha256 pinned)
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS nangate
ADD https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib /dl/cells.lib
ADD https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/LICENSE /dl/Nangate45.LICENSE
ADD https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/README.md /dl/Nangate45.README.md
COPY --chmod=0600 source/rebuild/nangate/NangateOpenCellLibrary.v /dl/NangateOpenCellLibrary.v
COPY --chmod=0600 source/rebuild/nangate/LICENSE /dl/LICENSE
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

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
ENV DEBIAN_FRONTEND=noninteractive
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261106T181700Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 bash coreutils ca-certificates \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && cd /var/lib/apt/lists && rm -f archive.ubuntu.com_* security.ubuntu.com_* \
 && for f in snapshot.ubuntu.com_ubuntu_20261106T181700Z_dists_*; do s=${f#snapshot.ubuntu.com_ubuntu_20261106T181700Z_}; case $s in dists_noble-security_*) h=security;; *) h=archive;; esac; mv "$f" "$h.ubuntu.com_ubuntu_$s"; done
# SOURCE_DATE_EPOCH = 2026-11-06 keeps the original /etc/shadow change day (20763)
RUN SOURCE_DATE_EPOCH=1793923200 useradd -m -u 1001 oracle
ENV PYTHONDONTWRITEBYTECODE=1
ENV PATH=/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV TMPDIR=/var/lib/reference-sessions
ENV REFERENCE_DIAGNOSTICS=/var/lib/reference-sessions/diagnostics.log
COPY --from=osc1101 /out/opt/ppa-cad/ /opt/ppa-cad/

# --- helper: recompile model.vvp exactly as build_reference.py did (receipt argv and cwd, mapped-native target profile)
FROM system AS compile
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/library/NangateOpenCellLibrary.v
COPY source/hardware/oracle.v source/hardware/sram_sp.v source/hardware/chip.v /opt/oracle/
COPY source/runtime/chip_replay.v /opt/chip/private/probe/
COPY source/runtime/icarus_target/ /opt/chip/private/probe/icarus_target/
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN mkdir -p /var/lib/reference-sessions && nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: the reference role's own files with their final owner/mode
FROM system AS circuit-base
RUN mkdir -p /opt/chip /opt/chip/private /opt/chip/private/probe /opt/chip/private/probe/icarus_target /opt/library /opt/oracle /run/oracle /scratch /var/lib/reference-sessions \
 && chown 0:0 /opt/chip /opt/library /scratch \
 && chown 1001:1001 /opt/chip/private /opt/chip/private/probe /opt/chip/private/probe/icarus_target /opt/oracle /run/oracle /var/lib/reference-sessions \
 && chmod 1777 /scratch \
 && chmod 700 /opt/chip/private /opt/chip/private/probe /opt/chip/private/probe/icarus_target /opt/oracle \
 && chmod 755 /opt/chip /opt/library /run/oracle /var/lib/reference-sessions
COPY --from=compile --chown=1001:1001 --chmod=0755 /opt/chip/private/probe/model.vvp /opt/chip/private/probe/model.vvp
COPY --from=nangate --chown=0:0 --chmod=0644 /dl/LICENSE /opt/library/LICENSE
COPY --from=nangate --chown=0:0 --chmod=0644 /dl/NangateOpenCellLibrary.v /opt/library/NangateOpenCellLibrary.v
COPY --from=nangate --chown=0:0 --chmod=0644 /dl/cells.lib /opt/library/cells.lib
COPY --chown=1001:1001 --chmod=0600 source/runtime/build_reference.py source/runtime/chip_replay.v source/runtime/chipprobe.py source/runtime/native_model.py source/runtime/native_service.py source/runtime/output-qualify.json source/runtime/output_qualify.py source/runtime/ports.json source/runtime/ports.py source/runtime/probe.py /opt/chip/private/probe/
COPY --chown=1001:1001 --chmod=0644 source/runtime/compile-receipt.json source/runtime/compile.log source/runtime/service-config.json /opt/chip/private/probe/
COPY --chown=1001:1001 --chmod=0600 source/runtime/icarus_target/icarus_target_profile.py source/runtime/icarus_target/profile.json source/runtime/icarus_target/vvp.conf /opt/chip/private/probe/icarus_target/
COPY --chown=0:0 --chmod=0644 source/rebuild/files/opt/library/simulation.json /opt/library/
COPY --chown=1001:1001 --chmod=0600 source/hardware/chip.v source/hardware/oracle.v source/hardware/sram_sp.v /opt/oracle/
USER 1001:1001
RUN python3 -I -B -c "import os,sys; assert os.geteuid()==1001; sys.path.insert(0,'/opt/chip/private/probe'); from native_model import Installation; i=Installation('/opt/chip/private/probe/service-config.json'); assert os.access(i.root,os.W_OK); print('reference installation passed')"
WORKDIR /var/lib/reference-sessions
ENTRYPOINT ["python3", "-B", "/opt/chip/private/probe/native_service.py", "--config", "/opt/chip/private/probe/service-config.json"]

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV TMPDIR="/var/lib/reference-sessions"
ENV REFERENCE_DIAGNOSTICS="/var/lib/reference-sessions/diagnostics.log"
WORKDIR /var/lib/reference-sessions
USER 1001:1001
ENTRYPOINT ["python3", "-B", "/opt/chip/private/probe/native_service.py", "--config", "/opt/chip/private/probe/service-config.json"]
