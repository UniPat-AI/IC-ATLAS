# verigpu reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/cpb-v2opt-verigpu-reference@sha256:ecd33999... (image ID sha256:15f7ab136a4f...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub); Ubuntu packages from snapshot.ubuntu.com 20261105T145000Z; OSS CAD Suite
# 2026-11-01 (GitHub release asset); Nangate45 files (GitHub); the shipped files in this context (hardware/, runtime/ = the task
# package's environment/reference files; rebuild/ = build helpers). gate_replay.vvp / gate_session.vvp are recompiled with the
# receipt's argv (runtime/compile-receipt.json) and must hash to the receipt's sha256 (rebuild/vvp_build.py).
# Build: docker build -t cpb-rebuild/ref-verigpu:20261126 <this context>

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

# --- helper: official OSS CAD Suite 2026-11-01, cut to the 72 Icarus members of /opt/native (libvvp.so.1 is a plain copy)
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc1101
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-11-01/oss-cad-suite-linux-x64-20261101.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20261101-native-files.txt /dl/
RUN echo "c61fb5b91c72ecb1f2a61b166d65fd387d5ad51b12476078e96ef8db1c6f37a3  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /out/opt/native \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /out/opt/native --strip-components=1 --no-recursion -T /dl/osc20261101-native-files.txt \
 && cp -p /out/opt/native/lib/libvvp.so.1.14.0 /out/opt/native/lib/libvvp.so.1 \
 && chmod -R a+rX /out/opt/native && chmod -R a-w /out/opt/native \
 && rm /dl/oss-cad-suite.tgz

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
ENV DEBIAN_FRONTEND=noninteractive TMPDIR=/scratch PYTHONDONTWRITEBYTECODE=1
ENV REFERENCE_DIAGNOSTICS=/scratch/reference-diagnostics
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN mkdir -p /scratch && chmod 1777 /scratch
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261105T145000Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && apt-get install -y --no-install-recommends python3 ca-certificates \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && python3 -c "import shutil;shutil.rmtree('/var/lib/apt/lists')"
RUN python3 -c "import subprocess;subprocess.run(['userdel','ubuntu'],check=True)"
# SOURCE_DATE_EPOCH = 2026-11-05 keeps the original /etc/shadow change day (20762)
RUN export SOURCE_DATE_EPOCH=1793836800 && useradd -M -u 1001 oracle && mkdir -p /run/oracle /scratch && chown 1001:1001 /run/oracle && chmod 755 /run/oracle && chmod 1777 /scratch
COPY --from=osc1101 /out/opt/ /opt/

# --- helper: recompile the gate models exactly as the receipt (same /opt/native Icarus, official flags and cell model)
FROM system AS compile
COPY --from=nangate /dl/NangateOpenCellLibrary.v /input/hardware/cells.v
COPY source/runtime/gate_replay_tb.sv source/runtime/gate_session_tb.sv /input/runtime/
COPY source/hardware/oracle.v /candidate/oracle.v
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: the reference role's own files with their final owner/mode
FROM system AS circuit-base
RUN mkdir -p /opt/circuit_reference /opt/hardware /opt/hardware/licenses /run/oracle \
 && chown 0:0 /opt/circuit_reference /opt/hardware /opt/hardware/licenses \
 && chown 1001:1001 /run/oracle \
 && chmod 555 /opt/circuit_reference /opt/hardware /opt/hardware/licenses \
 && chmod 755 /run/oracle
COPY --from=compile --chown=0:0 --chmod=0755 /output/gate_replay.vvp /opt/circuit_reference/gate_replay.vvp
COPY --from=compile --chown=0:0 --chmod=0755 /output/gate_session.vvp /opt/circuit_reference/gate_session.vvp
COPY --from=nangate --chown=0:0 --chmod=0444 /dl/NangateOpenCellLibrary.v /opt/hardware/cells.v
COPY --from=nangate --chown=0:0 --chmod=0444 /dl/Nangate45.LICENSE /opt/hardware/licenses/Nangate45.LICENSE
COPY --from=nangate --chown=0:0 --chmod=0444 /dl/Nangate45.README.md /opt/hardware/licenses/Nangate45.README.md
COPY --chown=0:0 --chmod=0444 source/runtime/binary_reference_service.py source/runtime/chipprobe.py source/runtime/gate_replay_tb.sv source/runtime/gate_session_tb.sv source/runtime/gate_sim.py source/runtime/gate_transport.py source/runtime/interface.json source/runtime/named_settle.vpi source/runtime/output_qualify.py source/runtime/output_view.py source/runtime/qualification.json /opt/circuit_reference/
COPY --chown=0:0 --chmod=0555 source/runtime/gate_replay /opt/circuit_reference/
COPY --chown=0:0 --chmod=0644 source/runtime/compile-receipt.json source/runtime/reference.json /opt/circuit_reference/
COPY --chown=0:0 --chmod=0444 source/hardware/functional-profile.json /opt/hardware/
COPY --chown=0:0 --chmod=0644 source/hardware/oracle.v /opt/hardware/
RUN ln -s /opt/native /opt/ppa-cad
USER 1001:1001
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/circuit_reference/binary_reference_service.py"]

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV DEBIAN_FRONTEND="noninteractive"
ENV TMPDIR="/scratch"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference-diagnostics"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/circuit_reference/binary_reference_service.py"]
