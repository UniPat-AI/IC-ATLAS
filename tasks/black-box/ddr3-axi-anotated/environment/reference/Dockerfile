# ddr3_axi reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/v3-rgt1-reviewed-ddr3_axi-reference@sha256:293975d3... (image ID sha256:a22d902e66e8...).
# Its base was a flattened import (task-free-native-v58 / ddr3-axi-v2-reference-base, no /tmp, no ubuntu label); it is rebuilt
# as a root filesystem stage copied into FROM scratch with the base's own config. Inputs: ubuntu@sha256:534baea6 (Docker Hub);
# Ubuntu packages and lists from snapshot.ubuntu.com 20261105T145000Z; OSS CAD Suite 2026-09-28 (GitHub release asset);
# Nangate45 Verilog model (GitHub); the shipped files in this context (hardware/, reference_runtime/, replay/ = the task
# package's environment/reference files; rebuild/ = build helpers and our /opt/cad source-binding.json).
# replay/model/replay.vvp is recompiled with the receipt's argv and must hash to the receipt's sha256 (rebuild/vvp_build.py);
# build_replay.py then verifies the cached model as in the original build. Build: docker build -t cpb-rebuild/ref-ddr3_axi:20261126 <this context>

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

# --- helper: OSS CAD Suite 2026-09-28 (Icarus s20260301-500-g2e81fcccb), the 57 members of /opt/cad (+ libvvp.so.1 copy)
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc0928
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-09-28/oss-cad-suite-linux-x64-20260928.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20260928-files.txt source/rebuild/source-binding.json /dl/
RUN echo "6d04cf3e36c45d4eacbe2fa07f3860b9a86f503c2b725bdee4d02e54defbf80d  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /out/opt/cad \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /out/opt/cad --strip-components=1 --no-recursion -T /dl/osc20260928-files.txt oss-cad-suite/lib/libvvp.so.1.14.0 \
 && mv /out/opt/cad/lib/libvvp.so.1.14.0 /out/opt/cad/lib/libvvp.so.1 \
 && install -m 664 /dl/source-binding.json /out/opt/cad/license/source-binding.json \
 && chmod 775 /out/opt/cad/bin /out/opt/cad/lib /out/opt/cad/libexec /out/opt/cad/license \
 && rm /dl/oss-cad-suite.tgz

# --- the imported base's root filesystem: ubuntu + python3 (lists kept) + user oracle + /opt/cad, no /tmp
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS base-rootfs
ENV DEBIAN_FRONTEND=noninteractive
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261105T145000Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && cd /var/lib/apt/lists && rm -f archive.ubuntu.com_* security.ubuntu.com_* \
 && for f in snapshot.ubuntu.com_ubuntu_20261105T145000Z_dists_*; do s=${f#snapshot.ubuntu.com_ubuntu_20261105T145000Z_}; case $s in dists_noble-security_*) h=security;; *) h=archive;; esac; mv "$f" "$h.ubuntu.com_ubuntu_$s"; done
# SOURCE_DATE_EPOCH = 2026-11-05 keeps the original /etc/shadow change day (20762)
RUN SOURCE_DATE_EPOCH=1793836800 useradd -m -u 1001 oracle
COPY --from=osc0928 /out/opt/ /opt/
RUN rm -rf /tmp

# --- the base image itself: the flattened root filesystem with the import's config
FROM scratch AS system
COPY --from=base-rootfs / /
ENV PATH=/opt/cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin PROBE_MAX_INSTANCES=1 PROBE_MAX_SESSIONS=1 PROBE_MAX_RUNS=1 DEBIAN_FRONTEND=noninteractive TMPDIR=/scratch PYTHONDONTWRITEBYTECODE=1 MAKEFLAGS=-j2 REFERENCE_DIAGNOSTICS=/scratch/reference
LABEL chip.runtime_base=task-free-native-v58
CMD ["sleep", "infinity"]
RUN mkdir -p /scratch /tmp && chmod 1777 /scratch /tmp

# --- helper: recompile replay.vvp exactly as the receipt (base /opt/cad Icarus, official flags and cell model)
FROM system AS compile
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/oracle/cells.v
COPY source/hardware/submit.v /opt/oracle/submit.v
COPY source/replay/driver.v /opt/ref_replay/driver.v
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: the reference role's own files with their final owner/mode
FROM system AS circuit-base
RUN mkdir -p /opt/oracle /opt/ref_replay /opt/ref_replay/model /opt/ref_runtime /run/oracle \
 && chown 1001:1001 /opt/oracle /opt/ref_replay /opt/ref_replay/model /opt/ref_runtime /run/oracle \
 && chmod 700 /opt/oracle /opt/ref_replay /opt/ref_replay/model /opt/ref_runtime \
 && chmod 755 /run/oracle
COPY --from=nangate --chown=1001:1001 --chmod=0600 /dl/NangateOpenCellLibrary.v /opt/oracle/cells.v
COPY --from=compile --chown=1001:1001 --chmod=0700 /opt/ref_replay/model/replay.vvp /opt/ref_replay/model/replay.vvp
COPY --chown=1001:1001 --chmod=0600 source/hardware/LICENSE source/hardware/NOTICE source/hardware/manifest.json source/hardware/submit.v /opt/oracle/
COPY --chown=1001:1001 --chmod=0600 source/replay/build_replay.py source/replay/driver.v source/replay/replay.json source/replay/replay_service.py /opt/ref_replay/
COPY --chown=1001:1001 --chmod=0600 source/replay/model/receipt.json /opt/ref_replay/model/
COPY --chown=1001:1001 --chmod=0600 source/reference_runtime/chipprobe.py source/reference_runtime/interface.json source/reference_runtime/native_backend-runtime.json source/reference_runtime/native_backend_runtime.py source/reference_runtime/native_pin_protocol.py source/reference_runtime/native_sim.py source/reference_runtime/oracle.py source/reference_runtime/output_qualification.py source/reference_runtime/probe.py source/reference_runtime/reference_event.vpi source/reference_runtime/simulation.json source/reference_runtime/single_instance.py /opt/ref_runtime/
RUN python3 -I -B /opt/ref_replay/build_replay.py
USER 1001:1001
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/ref_runtime/oracle.py"]
LABEL chip.owner="anonymous-circuit"

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV PROBE_MAX_INSTANCES="1"
ENV PROBE_MAX_SESSIONS="1"
ENV PROBE_MAX_RUNS="1"
ENV DEBIAN_FRONTEND="noninteractive"
ENV TMPDIR="/scratch"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV MAKEFLAGS="-j2"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/ref_runtime/oracle.py"]
