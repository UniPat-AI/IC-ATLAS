# rs_decoder reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/v3-rgt1-r2-reviewed-rs_decoder-reference@sha256:a8ba04e0... (image ID sha256:78ece864147c...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub); Ubuntu packages (iverilog 12.0-2build2, python3) from snapshot.ubuntu.com
# 20261106T125800Z; Nangate45 files (GitHub); the shipped files in this context (hardware/, driver/, service/, model/ receipt =
# the task package's environment/reference files; rebuild/ = build helpers). The original ran service/build_reference.py,
# which compiles model/stream.vvp with /usr/bin/iverilog; here the same argv is run, the model must hash to the receipt's
# sha256 (rebuild/vvp_build.py), and the receipt is the package's copy. Build: docker build -t cpb-rebuild/ref-rs_decoder:20261126 <this context>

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

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
ENV TMPDIR=/var/lib/chip-reference/spool PYTHONDONTWRITEBYTECODE=1
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV DEBIAN_FRONTEND=noninteractive
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261106T125800Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends iverilog=12.0-2build2 python3=3.12.3-0ubuntu2.1 \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && python3 -c "import shutil; shutil.rmtree('/var/lib/apt/lists',ignore_errors=True)"
# SOURCE_DATE_EPOCH = 2026-11-06 keeps the original /etc/shadow change day (20763)
RUN SOURCE_DATE_EPOCH=1793923200 useradd -M -u 1001 oracle
RUN mkdir -p /var/lib/chip-reference/spool && chown -R 1001:1001 /var/lib/chip-reference && chmod 700 /var/lib/chip-reference/spool
RUN mkdir -p /run/oracle && chown 1001:1001 /run/oracle && chmod 755 /run/oracle

# --- helper: recompile model/stream.vvp exactly as service/build_reference.py (Ubuntu Icarus 12, official flags and cells)
FROM system AS compile
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/chip-reference/hardware/cells.v
COPY source/hardware/ /opt/chip-reference/hardware/
COPY source/driver/ /opt/chip-reference/driver/
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: the reference role's own files with their final owner/mode
FROM system AS circuit-base
RUN mkdir -p /opt/chip-reference /opt/chip-reference/driver /opt/chip-reference/hardware /opt/chip-reference/model /opt/chip-reference/service /run/oracle /var/lib/chip-reference /var/lib/chip-reference/spool \
 && chown 1001:1001 /opt/chip-reference /opt/chip-reference/driver /opt/chip-reference/hardware /opt/chip-reference/model /opt/chip-reference/service /run/oracle /var/lib/chip-reference /var/lib/chip-reference/spool \
 && chmod 700 /opt/chip-reference /opt/chip-reference/driver /opt/chip-reference/hardware /opt/chip-reference/model /opt/chip-reference/service /var/lib/chip-reference/spool \
 && chmod 755 /run/oracle /var/lib/chip-reference
COPY --from=nangate --chown=1001:1001 --chmod=0600 /dl/NangateOpenCellLibrary.v /opt/chip-reference/hardware/cells.v
COPY --from=compile --chown=1001:1001 --chmod=0700 /opt/chip-reference/model/stream.vvp /opt/chip-reference/model/stream.vvp
COPY --chown=1001:1001 --chmod=0600 source/driver/replay_tb.v /opt/chip-reference/driver/
COPY --chown=1001:1001 --chmod=0600 source/hardware/chip.v source/hardware/oracle.v source/rebuild/files/opt/chip-reference/hardware/simulation.json source/hardware/sram_dp.v /opt/chip-reference/hardware/
COPY --chown=1001:1001 --chmod=0600 source/model/stream-compile-receipt.json /opt/chip-reference/model/
COPY --chown=1001:1001 --chmod=0600 source/service/build_reference.py source/service/oracle.py source/service/qualify_trace.py source/service/vcd_view.py /opt/chip-reference/service/
ENV PROBE_MAX_RUNS=1
ENV REFERENCE_SPOOL=/var/lib/chip-reference/spool
USER 1001:1001
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/chip-reference/service/oracle.py"]
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/opt/ppa-cad/bin

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/opt/ppa-cad/bin"
ENV TMPDIR="/var/lib/chip-reference/spool"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PROBE_MAX_RUNS="1"
ENV REFERENCE_SPOOL="/var/lib/chip-reference/spool"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip-reference/service/oracle.py"]
