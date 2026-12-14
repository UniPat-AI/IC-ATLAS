# wb_dma reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/v3-rgt1-r2-reviewed-wb_dma-reference@sha256:4e93abf6... (image ID sha256:fa5ce47573aa...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub); Ubuntu packages and package lists from snapshot.ubuntu.com 20261105T144900Z;
# OSS CAD Suite 2026-11-01 (GitHub release asset); Nangate45 Verilog model (GitHub); the shipped files in this context
# (oracle/, chip-reference/ = the task package's environment/reference files; rebuild/ = build helpers). Two compiled models
# are regenerated, each checked against its recorded sha256 (rebuild/vvp_build.py): oracle/batch.vvp (rgt1 r2 receipt,
# rebuild/batch/) and the pin cache the original build's self-test left in /scratch/pin-cache (compiled from the 2026-11-07
# reference netlist, rebuild/pin-cache/model-20261107.v.xz, cache key = sha256 of argv + harness + sources).
# Build: docker build -t cpb-rebuild/ref-wb_dma:20261126 <this context>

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

# --- helper: official OSS CAD Suite 2026-11-01, cut to the 59 Icarus members of /opt/ppa-cad (libvvp.so.1 is a plain copy)
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc1101
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-11-01/oss-cad-suite-linux-x64-20261101.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20261101-files.txt /dl/
RUN echo "c61fb5b91c72ecb1f2a61b166d65fd387d5ad51b12476078e96ef8db1c6f37a3  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /out/opt/ppa-cad \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /out/opt/ppa-cad --strip-components=1 --no-recursion -T /dl/osc20261101-files.txt oss-cad-suite/lib/libvvp.so.1.14.0 \
 && mv /out/opt/ppa-cad/lib/libvvp.so.1.14.0 /out/opt/ppa-cad/lib/libvvp.so.1 \
 && rm /dl/oss-cad-suite.tgz

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
ENV PROBE_MAX_INSTANCES=1 PROBE_MAX_SESSIONS=1 PROBE_MAX_RUNS=1
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV DEBIAN_FRONTEND=noninteractive TMPDIR=/scratch
ENV PYTHONDONTWRITEBYTECODE=1
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV REFERENCE_DIAGNOSTICS=/scratch/reference
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261105T144900Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && cd /var/lib/apt/lists && rm -f archive.ubuntu.com_* security.ubuntu.com_* \
 && for f in snapshot.ubuntu.com_ubuntu_20261105T144900Z_dists_*; do s=${f#snapshot.ubuntu.com_ubuntu_20261105T144900Z_}; case $s in dists_noble-security_*) h=security;; *) h=archive;; esac; mv "$f" "$h.ubuntu.com_ubuntu_$s"; done
# SOURCE_DATE_EPOCH = 2026-11-05 keeps the original /etc/shadow change day (20762)
RUN SOURCE_DATE_EPOCH=1793836800 useradd -m -u 1001 oracle

# --- helper: /opt/ppa-cad with the original ownership/modes (same python step as the original image)
FROM system AS ppa
COPY --from=osc1101 /out/opt/ppa-cad/ /work/opt/ppa-cad/
RUN python3 -c "from pathlib import Path; import os; roots=[Path('/work/opt/ppa-cad')]; [(os.chown(p,1001,1001),p.chmod(0o700 if p.is_dir() else (0o500 if os.access(p,os.X_OK) else 0o400))) for root in roots for p in [root,*root.rglob('*')]]"

# --- helper: recompile batch.vvp (rgt1 r2 receipt) and the self-test pin cache (2026-11-07 netlist), official cell model
FROM system AS compile
COPY --from=osc1101 /out/opt/ppa-cad/ /opt/ppa-cad/
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/oracle/cells.v
COPY --from=nangate /dl/NangateOpenCellLibrary.v /work/Task/environment/reference/oracle/cells.v
COPY source/oracle/model.v /work/Task/environment/reference/oracle/model.v
COPY source/rebuild/batch/cycle-tb.sv /work/reference-compile/compiled/cycle-tb.sv
COPY source/rebuild/pin-cache/harness.v /scratch/native-reference-build/harness.v
COPY source/rebuild/pin-cache/model-20261107.v.xz source/rebuild/pin-cache/vvp-build.json /build/pin-cache/
COPY source/rebuild/batch/vvp-build.json /build/batch/
COPY source/rebuild/vvp_build.py /build/
RUN python3 -B -c "import lzma,shutil; shutil.copyfileobj(lzma.open('/build/pin-cache/model-20261107.v.xz'), open('/opt/oracle/model.v','wb'))" \
 && nice -n 19 python3 -B /build/vvp_build.py /build/batch/vvp-build.json \
 && nice -n 19 python3 -B /build/vvp_build.py /build/pin-cache/vvp-build.json

# --- final image: the native runtime and the reference role's own files with their final owner/mode
FROM system AS circuit-base
COPY --from=ppa /work/opt/ /opt/
RUN mkdir -p /run/oracle && chown 1001:1001 /run/oracle
RUN mkdir -p /opt/chip-reference /opt/oracle /run/oracle /scratch/pin-cache /scratch/reference \
 && chown 1001:1001 /opt/chip-reference /opt/oracle /run/oracle /scratch/pin-cache /scratch/reference \
 && chmod 700 /opt/chip-reference /opt/oracle \
 && chmod 755 /run/oracle /scratch/pin-cache /scratch/reference
COPY --from=compile --chown=1001:1001 --chmod=0644 /work/reference-compile/compiled/submitted.vvp /opt/oracle/batch.vvp
COPY --from=nangate --chown=1001:1001 --chmod=0400 /dl/NangateOpenCellLibrary.v /opt/oracle/cells.v
COPY --from=compile --chown=1001:1001 --chmod=0400 /scratch/native-reference-build/native.vvp /scratch/pin-cache/0399000cd3f99fe54d634fb55cf57289322dac0e9343cf58b764182cff6e8bd7.vvp
COPY --chown=1001:1001 --chmod=0400 source/chip-reference/batch_replay.py source/chip-reference/bundle_compile.py source/chip-reference/chipprobe.py source/chip-reference/interface.json source/chip-reference/native-interface.json source/chip-reference/native_backend-runtime.json source/chip-reference/native_backend_runtime.py source/chip-reference/native_pin_protocol.py source/chip-reference/native_sim.py source/chip-reference/oracle.py source/chip-reference/output-visibility.json source/chip-reference/output_visibility.py source/chip-reference/port-boundary.json source/chip-reference/port_boundary.py source/chip-reference/probe_stream.py source/chip-reference/reference_event.vpi source/chip-reference/rtl_paths.py source/chip-reference/sim.py source/chip-reference/single_instance.py /opt/chip-reference/
COPY --chown=1001:1001 --chmod=0500 source/chip-reference/named_settle.vpi source/chip-reference/probe.py /opt/chip-reference/
COPY --chown=1001:1001 --chmod=0400 source/oracle/model.v /opt/oracle/
USER 1001:1001
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/chip-reference/oracle.py"]

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV PROBE_MAX_INSTANCES="1"
ENV PROBE_MAX_SESSIONS="1"
ENV PROBE_MAX_RUNS="1"
ENV DEBIAN_FRONTEND="noninteractive"
ENV TMPDIR="/scratch"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip-reference/oracle.py"]
