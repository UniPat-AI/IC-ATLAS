# fft reference (black-box) image, rebuilt from public sources (WP-B, 2026-11-26).
# Replaces (local registry) chiprogrambench/v3-rgt1-reviewed-fft-reference@sha256:d59ba3b8... (image ID sha256:ec6bbe71c9dd...).
# Inputs: ubuntu@sha256:534baea6 (Docker Hub), Ubuntu packages from snapshot.ubuntu.com 20261103T185000Z,
# OSS CAD Suite 2026-09-28 (GitHub release asset, sha256 pinned), and the shipped files in this context.
# functional.vvp is not shipped: it is recompiled from model/ + rebuild/cells.v with the same Icarus build and argv
# (compile-receipt.json) and must hash to the receipt's sha256 (see rebuild/vvp_build.py).
# Build: docker build -t cpb-rebuild/ref-fft:20261126 <this context>

# --- helper: OSS CAD Suite 2026-09-28 (Icarus Verilog s20260301-500-g2e81fcccb): runtime subset + compile kit
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc0928
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-09-28/oss-cad-suite-linux-x64-20260928.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20260928-cad-files.txt source/rebuild/osc20260928-kit-files.txt /dl/
RUN echo "6d04cf3e36c45d4eacbe2fa07f3860b9a86f503c2b725bdee4d02e54defbf80d  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /runtime/opt/cad /kit/opt/cad \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /runtime/opt/cad --strip-components=1 --no-recursion -T /dl/osc20260928-cad-files.txt \
      oss-cad-suite/lib/libvvp.so.1.14.0 oss-cad-suite/bin/yosys-abc \
 && mv /runtime/opt/cad/lib/libvvp.so.1.14.0 /runtime/opt/cad/lib/libvvp.so.1 \
 && mv /runtime/opt/cad/bin/yosys-abc /runtime/opt/cad/lib/yosys-abc \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /kit/opt/cad --strip-components=1 --no-recursion -T /dl/osc20260928-kit-files.txt \
 && rm /dl/oss-cad-suite.tgz

# --- system layers, replayed in the original order
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
ENV TMPDIR=/scratch PYTHONDONTWRITEBYTECODE=1
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV DEBIAN_FRONTEND=noninteractive
# snapshot.ubuntu.com is HTTPS-only and the base image has no CA bundle; apt checks the archive signatures (InRelease) and the
# index/package hashes, so TLS peer checks are not needed. The settings live in a temporary apt.conf.d file, so the apt
# command line (and its history.log entry) is the original one.
RUN printf 'APT::Snapshot "20261103T170000Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && apt-get install -y --no-install-recommends python3 ca-certificates \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && python3 -c "import shutil; shutil.rmtree('/var/lib/apt/lists',ignore_errors=True)"
# SOURCE_DATE_EPOCH = 2026-11-03 keeps the original /etc/shadow last-change day (20760)
RUN SOURCE_DATE_EPOCH=1793664000 useradd -m -u 1001 oracle && mkdir -p /scratch /run/oracle  && chmod 1777 /scratch && chown 1001:1001 /run/oracle && chmod 755 /run/oracle

# --- helper: recompile the reference model (official flags; fixed no-nodangle target profile, as in the receipt)
FROM system AS compile
COPY --from=osc0928 /kit/opt/cad/ /opt/cad/
COPY source/rebuild/icarus-target-profile/vvp.conf /runtime/icarus-target-profile/vvp.conf
COPY source/model/dut.v source/model/chip.v source/model/sram_dp.v source/model/chip_replay.sv /opt/oracle/model/
COPY source/rebuild/cells.v /opt/oracle/model/cells.v
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

# --- final image
FROM system AS circuit-base
COPY --from=osc0928 /runtime/opt/cad/ /opt/cad/
RUN mkdir -p /opt/oracle/model /opt/oracle/runtime && chown -R 1001:1001 /opt/oracle && chmod -R 0700 /opt/oracle
COPY --chown=1001:1001 --chmod=0600 source/model/chip.v source/model/sram_dp.v source/model/chip_replay.sv source/rebuild/cells.v /opt/oracle/model/
COPY --chown=1001:1001 --chmod=0600 source/rebuild/image/opt/oracle/runtime/ /opt/oracle/runtime/
COPY --chown=1001:1001 --chmod=0444 source/model/dut.v /opt/oracle/model/dut.v
COPY --chown=1001:1001 --chmod=0644 source/model/runtime-binding.json /opt/oracle/model/runtime-binding.json
COPY --from=compile --chown=1001:1001 --chmod=0755 /opt/oracle/model/functional.vvp /opt/oracle/model/functional.vvp
ENV REFERENCE_DIAGNOSTICS=/scratch/reference-diagnostics
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
USER 1001:1001
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/oracle/runtime/server.py"]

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
ENTRYPOINT ["python3", "/opt/oracle/runtime/server.py"]
