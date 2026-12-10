# redmule reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/cpb-v2opt-redmule-reference@sha256:940bce25... (image ID sha256:d2d11a0f25df...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub); Ubuntu packages and package lists from snapshot.ubuntu.com 20261105T145400Z;
# OSS CAD Suite 2026-09-28 (GitHub release asset); Nangate45 files (GitHub); the shipped files in this context (runtime/,
# model-source/ = the task package's environment/reference files; rebuild/ = build helpers and the c3 reference core netlist,
# xz-compressed). runtime/model.vvp (320 MB) is not shipped: it is recompiled with the recorded argv
# (model-source/probe-model-compile-receipt.json) and must hash to the recorded sha256 (rebuild/vvp_build.py).
# Build: docker build -t cpb-rebuild/ref-redmule:20261126 <this context>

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

# --- helper: OSS CAD Suite 2026-09-28 (Icarus s20260301-500-g2e81fcccb): the vvp runtime of /opt/native_tools + compile kit
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc0928
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-09-28/oss-cad-suite-linux-x64-20260928.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20260928-files.txt source/rebuild/osc20260928-kit-files.txt /dl/
RUN echo "6d04cf3e36c45d4eacbe2fa07f3860b9a86f503c2b725bdee4d02e54defbf80d  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /out/opt/native_tools /kit/opt/native_tools \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /out/opt/native_tools --strip-components=1 --no-recursion -T /dl/osc20260928-files.txt oss-cad-suite/lib/libvvp.so.1.14.0 \
 && mv /out/opt/native_tools/lib/libvvp.so.1.14.0 /out/opt/native_tools/lib/libvvp.so.1 \
 && chmod -R a+rX /out/opt/native_tools && chmod -R a-w /out/opt/native_tools \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /kit/opt/native_tools --strip-components=1 --no-recursion -T /dl/osc20260928-kit-files.txt \
 && rm /dl/oss-cad-suite.tgz

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
ENV TMPDIR=/scratch PYTHONDONTWRITEBYTECODE=1 DEBIAN_FRONTEND=noninteractive
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV REFERENCE_DIAGNOSTICS=/scratch/reference-diagnostics
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261105T145400Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && cd /var/lib/apt/lists && rm -f archive.ubuntu.com_* security.ubuntu.com_* \
 && for f in snapshot.ubuntu.com_ubuntu_20261105T145400Z_dists_*; do s=${f#snapshot.ubuntu.com_ubuntu_20261105T145400Z_}; case $s in dists_noble-security_*) h=security;; *) h=archive;; esac; mv "$f" "$h.ubuntu.com_ubuntu_$s"; done
# SOURCE_DATE_EPOCH = 2026-11-05 keeps the original /etc/shadow change day (20762)
RUN SOURCE_DATE_EPOCH=1793836800 useradd -m -u 1001 oracle
RUN mkdir -p /run/oracle && chown 1001:1001 /run/oracle && chmod 755 /run/oracle

# --- helper: recompile model.vvp exactly as the c3 probe build (same Icarus build, official flags and cell model)
FROM system AS compile
COPY --from=osc0928 /kit/opt/ /opt/
COPY --from=nangate /dl/NangateOpenCellLibrary.v /src/cells.v
COPY source/model-source/chip.v source/model-source/tb_stream.sv /src/
COPY source/rebuild/core.v.xz source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN python3 -B -c "import lzma,shutil; shutil.copyfileobj(lzma.open('/build/core.v.xz'), open('/src/oracle.v','wb'))" \
 && nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image: native vvp runtime and the reference role's own files with their final owner/mode
FROM system AS circuit-base
COPY --from=osc0928 /out/opt/ /opt/
RUN mkdir -p /opt/chip /opt/chip/reference /opt/chip/reference/library /run/oracle \
 && chown 0:0 /opt/chip /opt/chip/reference /opt/chip/reference/library \
 && chown 1001:1001 /run/oracle \
 && chmod 555 /opt/chip/reference /opt/chip/reference/library \
 && chmod 755 /opt/chip /run/oracle
COPY --from=nangate --chown=0:0 --chmod=0444 /dl/LICENSE /opt/chip/reference/library/LICENSE
COPY --from=nangate --chown=0:0 --chmod=0444 /dl/NangateOpenCellLibrary.v /opt/chip/reference/library/NangateOpenCellLibrary.v
COPY --from=compile --chown=0:0 --chmod=0444 /out/model.vvp /opt/chip/reference/model.vvp
COPY --chown=0:0 --chmod=0444 source/runtime/binary_reference_service.py source/runtime/chipprobe.py source/runtime/interface.json source/runtime/model-profile.json source/runtime/netlist_event_sim.py /opt/chip/reference/
COPY --chown=0:0 --chmod=0555 source/runtime/named_settle.vpi /opt/chip/reference/
COPY --chown=0:0 --chmod=0444 source/runtime/library/simulation.json /opt/chip/reference/library/
RUN python3 -B -c "import sys;sys.path.insert(0,'/opt/chip/reference');from netlist_event_sim import qualified_model;qualified_model('/opt/chip/reference')"
USER 1001:1001
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/chip/reference/binary_reference_service.py"]

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV TMPDIR="/scratch"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV DEBIAN_FRONTEND="noninteractive"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference-diagnostics"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip/reference/binary_reference_service.py"]
