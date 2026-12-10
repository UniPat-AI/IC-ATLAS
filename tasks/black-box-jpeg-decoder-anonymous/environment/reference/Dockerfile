# jpeg_decoder reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/cpb-v2opt-jpeg_decoder-reference-20261114@sha256:ef1bc583... (image ID sha256:4b03ca53bb1f...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub); Ubuntu packages and package lists from snapshot.ubuntu.com 20261103T172400Z;
# OSS CAD Suite 2026-11-01 (GitHub release asset); Nangate45 Verilog model (GitHub); the shipped files in this context
# (reference/, reference_runtime/ = the task package's environment/reference files; rebuild/ = build helpers).
# reference/batch.vvp is not shipped: it is recompiled with the original argv and must hash to its recorded sha256.
# Build: docker build -t cpb-rebuild/ref-jpeg_decoder:20261126 <this context>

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

# --- helper: official OSS CAD Suite 2026-11-01, cut to the 62 Icarus runtime members of /opt/ppa-cad
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc1101
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-11-01/oss-cad-suite-linux-x64-20261101.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20261101-files.txt source/rebuild/simulation-runtime-manifest.json /dl/
RUN echo "c61fb5b91c72ecb1f2a61b166d65fd387d5ad51b12476078e96ef8db1c6f37a3  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /out/opt/ppa-cad \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /out/opt/ppa-cad --strip-components=1 --no-recursion -T /dl/osc20261101-files.txt \
 && install -m 644 /dl/simulation-runtime-manifest.json /out/opt/ppa-cad/simulation-runtime-manifest.json \
 && rm /dl/oss-cad-suite.tgz

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV TMPDIR=/scratch
ENV REFERENCE_DIAGNOSTICS=/scratch/reference
ENV DEBIAN_FRONTEND=noninteractive
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261103T172400Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 bash coreutils \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && cd /var/lib/apt/lists && rm -f archive.ubuntu.com_* security.ubuntu.com_* \
 && for f in snapshot.ubuntu.com_ubuntu_20261103T172400Z_dists_*; do s=${f#snapshot.ubuntu.com_ubuntu_20261103T172400Z_}; case $s in dists_noble-security_*) h=security;; *) h=archive;; esac; mv "$f" "$h.ubuntu.com_ubuntu_$s"; done
# SOURCE_DATE_EPOCH = 2026-11-03 keeps the original /etc/shadow change day (20760)
RUN SOURCE_DATE_EPOCH=1793664000 useradd -m -u 1001 oracle
ENV PATH=/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
COPY --from=osc1101 /out/opt/ /opt/

# --- helper: recompile batch.vvp exactly as the original probe build (official flags and cell model)
FROM system AS compile
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/oracle/cells.v
COPY source/reference/mapped.v source/reference/sram_1rw.v source/reference/sram_1w1r.v source/reference/chip.v source/reference/chip_view.v source/reference_runtime/replay_tb.v /opt/oracle/
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: the reference role's own files with their final owner/mode
FROM system AS circuit-base
RUN mkdir -p /opt/oracle /opt/probe /run/oracle \
 && chown 1001:1001 /opt/oracle /opt/probe /run/oracle \
 && chmod 500 /opt/oracle /opt/probe \
 && chmod 755 /run/oracle
COPY --from=compile --chown=1001:1001 --chmod=0400 /opt/oracle/batch.vvp /opt/oracle/batch.vvp
COPY --from=nangate --chown=1001:1001 --chmod=0400 /dl/NangateOpenCellLibrary.v /opt/oracle/cells.v
COPY --chown=1001:1001 --chmod=0400 source/reference/chip.v source/reference/chip_view.v source/reference/manifest.json source/reference/mapped.v source/reference/sram_1rw.v source/reference/sram_1w1r.v /opt/oracle/
COPY --chown=1001:1001 --chmod=0400 source/reference_runtime/backend-interface.json source/reference_runtime/bundle_compile.py source/reference_runtime/chipprobe.py source/reference_runtime/instance_quota.py source/reference_runtime/interface.json source/reference_runtime/native_backend-runtime.json source/reference_runtime/native_backend_runtime.py source/reference_runtime/native_pin_protocol.py source/reference_runtime/native_sim.py source/reference_runtime/oracle.py source/reference_runtime/output-qualification.json source/reference_runtime/output_qualification.py source/reference_runtime/pin-aliases.json source/reference_runtime/pin_alias.py source/reference_runtime/probe.py source/reference_runtime/reference_event.vpi source/reference_runtime/replay.py source/reference_runtime/replay_tb.v source/reference_runtime/rtl_paths.py source/reference_runtime/stream_records.py source/reference_runtime/submission-interface.json /opt/probe/
ENV PROBE_MAX_SESSIONS=1 PROBE_MAX_RUNS=1 PROBE_MAX_PARALLEL=1
USER 1001:1001
WORKDIR /tmp
ENTRYPOINT ["python3", "/opt/probe/oracle.py"]

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV TMPDIR="/scratch"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PROBE_MAX_SESSIONS="1"
ENV PROBE_MAX_RUNS="1"
ENV PROBE_MAX_PARALLEL="1"
WORKDIR /tmp
USER 1001:1001
ENTRYPOINT ["python3", "/opt/probe/oracle.py"]
