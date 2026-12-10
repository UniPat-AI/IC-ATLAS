# cv32e40p reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/v2-cv32-opus-reference@sha256:b7654d53... (image ID sha256:d3a5142696ac...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub); Ubuntu packages and package lists from snapshot.ubuntu.com 20261105T145100Z;
# OSS CAD Suite 2026-11-01 (GitHub release asset); Nangate45 Verilog model (GitHub); the shipped files in this context
# (circuit_reference/, model-source/ = the task package's environment/reference files; rebuild/ = build helpers).
# circuit_reference/model.vvp is not shipped: it is recompiled with the receipt's argv (model-source/compile-receipt.json; the
# compile ran on the native-four-tools /opt/ppa-cad) and must hash to the receipt's sha256 (rebuild/vvp_build.py).
# Build: docker build -t cpb-rebuild/ref-cv32e40p:20261126 <this context>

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
COPY source/rebuild/osc20261101-files.txt /dl/
RUN mkdir -p /runtime/opt/ppa-cad \
 && for m in $(cat /dl/osc20261101-files.txt); do r=${m#oss-cad-suite/}; if [ -d /out/opt/ppa-cad/$r ]; then mkdir -p /runtime/opt/ppa-cad/$r; else cp -a /out/opt/ppa-cad/$r /runtime/opt/ppa-cad/$r; fi; done \
 && cp -p /out/opt/ppa-cad/lib/libvvp.so.1.14.0 /runtime/opt/ppa-cad/lib/libvvp.so.1 \
 && chmod -R a+rX /runtime/opt/ppa-cad && chmod -R a-w /runtime/opt/ppa-cad

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
ENV PROBE_MAX_INSTANCES=1 PROBE_MAX_SESSIONS=1 PROBE_MAX_RUNS=1
ENV DEBIAN_FRONTEND=noninteractive TMPDIR=/scratch PYTHONDONTWRITEBYTECODE=1 MAKEFLAGS=-j2
RUN mkdir -p /scratch && chmod 1777 /scratch
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261105T145100Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && cd /var/lib/apt/lists && rm -f archive.ubuntu.com_* security.ubuntu.com_* \
 && for f in snapshot.ubuntu.com_ubuntu_20261105T145100Z_dists_*; do s=${f#snapshot.ubuntu.com_ubuntu_20261105T145100Z_}; case $s in dists_noble-security_*) h=security;; *) h=archive;; esac; mv "$f" "$h.ubuntu.com_ubuntu_$s"; done
# SOURCE_DATE_EPOCH = 2026-11-05 keeps the original /etc/shadow change day (20762)
RUN SOURCE_DATE_EPOCH=1793836800 useradd -m -u 1001 oracle && mkdir -p /run/oracle && chown 1001:1001 /run/oracle

# --- helper: recompile model.vvp exactly as the receipt (native-four-tools Icarus at /opt/ppa-cad, official flags and cells)
FROM system AS compile
COPY --from=osc1101 /out/opt/ppa-cad/ /opt/ppa-cad/
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/chip/netlist_private/models/cells.v
COPY source/model-source/chip.v source/model-source/core.v source/model-source/tb_gen.v /src/
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: the vvp runtime (read-only) and the reference role's own files with their final owner/mode
FROM system AS circuit-base
COPY --from=osc1101 /runtime/opt/ /opt/
RUN mkdir -p /opt/circuit_reference /run/oracle \
 && chown 0:0 /opt/circuit_reference \
 && chown 1001:1001 /run/oracle \
 && chmod 755 /opt/circuit_reference /run/oracle
COPY --from=compile --chown=0:0 --chmod=0555 /out/model.vvp /opt/circuit_reference/model.vvp
COPY --chown=0:0 --chmod=0444 source/circuit_reference/binary_reference_service.py source/circuit_reference/chipprobe.py source/circuit_reference/interface.json source/circuit_reference/named_settle.vpi source/circuit_reference/netlist_sim.py source/circuit_reference/replay_worker.py source/circuit_reference/session_io.c source/circuit_reference/session_io.so source/circuit_reference/single_instance.py /opt/circuit_reference/
COPY --chown=0:0 --chmod=0644 source/circuit_reference/model-profile.json source/circuit_reference/reference.json /opt/circuit_reference/
USER 1001:1001
ENV REFERENCE_DIAGNOSTICS=/scratch/reference
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/circuit_reference/binary_reference_service.py"]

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
ENV MAKEFLAGS="-j2"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/circuit_reference/binary_reference_service.py"]
