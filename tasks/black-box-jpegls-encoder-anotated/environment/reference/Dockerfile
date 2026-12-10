# jpegls_encoder reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/v2-reviewed-jpegls_encoder-reference@sha256:c06636d2... (image ID sha256:f9cd2f3ce991...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub); Ubuntu packages from snapshot.ubuntu.com 20261105T145100Z; OSS CAD Suite
# 2026-11-01 (GitHub release asset); Nangate45 Verilog model (GitHub); the shipped files in this context (service/,
# payload/model/ = the task package's environment/reference files; rebuild/ = build helpers, our native manifest and the small
# session metadata written by build_reference.py). model/replay.vvp and session/pins.vvp are recompiled with the recorded argv
# and must hash to the recorded sha256 (rebuild/vvp_build.py); build_reference.py then verifies the retained session.
# Build: docker build -t cpb-rebuild/ref-jpegls_encoder:20261126 <this context>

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

# --- helper: official OSS CAD Suite 2026-11-01, cut to the 75 Icarus members of /opt/ppa-cad (owner 1001, go-rwx as original)
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc1101
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-11-01/oss-cad-suite-linux-x64-20261101.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20261101-files.txt source/rebuild/ppa-cad-manifest.json /dl/
RUN echo "c61fb5b91c72ecb1f2a61b166d65fd387d5ad51b12476078e96ef8db1c6f37a3  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /out/opt/ppa-cad \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /out/opt/ppa-cad --strip-components=1 --no-recursion -T /dl/osc20261101-files.txt \
 && install -m 644 /dl/ppa-cad-manifest.json /out/opt/ppa-cad/manifest.json \
 && rm /dl/oss-cad-suite.tgz \
 && cp -a /out/opt/ppa-cad /kit && chmod -R go-rwx /out/opt/ppa-cad && chown -R 1001:1001 /out/opt/ppa-cad

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
ENV TMPDIR=/scratch PYTHONDONTWRITEBYTECODE=1 DEBIAN_FRONTEND=noninteractive
ENV PATH=/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN mkdir -p /scratch && chmod 1777 /scratch
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261105T145100Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && python3 -c "import shutil; shutil.rmtree('/var/lib/apt/lists',ignore_errors=True)"
# SOURCE_DATE_EPOCH = 2026-11-05 keeps the original /etc/shadow change day (20762)
RUN SOURCE_DATE_EPOCH=1793836800 useradd -m -u 1001 oracle

# --- helper: recompile the batch model and the pin shell exactly as recorded (official flags and cell model)
FROM system AS compile
COPY --from=osc1101 /kit/ /opt/ppa-cad/
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/chip_reference/model/cells.v
COPY source/payload/model/functional.v source/payload/model/batch-driver.sv /opt/chip_reference/model/
COPY source/rebuild/files/opt/chip_reference/session/pins.sv /opt/chip_reference/session/pins.sv
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: the native runtime and the reference role's own files with their final owner/mode
FROM system AS circuit-base
COPY --from=osc1101 /out/opt/ /opt/
RUN mkdir -p /opt/chip_reference /opt/chip_reference/model /opt/chip_reference/session /run/oracle \
 && chown 0:0 /opt/chip_reference/model /opt/chip_reference/session \
 && chown 1001:1001 /opt/chip_reference /run/oracle \
 && chmod 700 /opt/chip_reference \
 && chmod 755 /opt/chip_reference/model /opt/chip_reference/session /run/oracle
COPY --from=nangate --chown=0:0 --chmod=0644 /dl/NangateOpenCellLibrary.v /opt/chip_reference/model/cells.v
COPY --from=compile --chown=0:0 --chmod=0755 /opt/chip_reference/model/replay.vvp /opt/chip_reference/model/replay.vvp
COPY --from=compile --chown=0:0 --chmod=0755 /opt/chip_reference/session/pins.vvp /opt/chip_reference/session/pins.vvp
COPY --chown=1001:1001 --chmod=0600 source/service/build_reference.py source/service/extract_native.py source/service/gate_probe_adapter.py source/service/gate_runtime.py source/service/gate_shell.py source/service/healthcheck.py source/service/instance_quota.py source/service/interface.json source/service/native_pin_protocol.py source/service/oracle.py source/service/output_qualification.py source/service/qualification.json source/service/row_codec.py /opt/chip_reference/
COPY --chown=0:0 --chmod=0644 source/payload/model/batch-driver.sv source/payload/model/functional.v source/payload/model/identity.json source/payload/model/named_settle.vpi source/payload/model/official-batch-compile.json source/payload/model/simulation.json source/payload/model/state-policy.json /opt/chip_reference/model/
COPY --chown=0:0 --chmod=0644 source/rebuild/files/opt/chip_reference/session/compile-receipt.json source/rebuild/files/opt/chip_reference/session/compile.stderr source/rebuild/files/opt/chip_reference/session/compile.stdout source/rebuild/files/opt/chip_reference/session/pins.sv source/rebuild/files/opt/chip_reference/session/profile.json /opt/chip_reference/session/
ENV PROBE_MAX_SESSIONS=1 PROBE_MAX_RUNS=1 PROBE_MAX_PARALLEL=1
WORKDIR /scratch
ENV REFERENCE_DIAGNOSTICS=/scratch/reference-diagnostics
ENTRYPOINT ["python3", "/opt/chip_reference/oracle.py"]
RUN python3 -B /opt/chip_reference/build_reference.py
USER 1001:1001

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV TMPDIR="/scratch"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PROBE_MAX_SESSIONS="1"
ENV PROBE_MAX_RUNS="1"
ENV PROBE_MAX_PARALLEL="1"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference-diagnostics"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip_reference/oracle.py"]
