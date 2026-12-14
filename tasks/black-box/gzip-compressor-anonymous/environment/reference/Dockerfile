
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

FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS osc1101
ADD https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-11-01/oss-cad-suite-linux-x64-20261101.tgz /dl/oss-cad-suite.tgz
COPY source/rebuild/osc20261101-native-four-tools-files.txt source/rebuild/native-runtime-manifest.json /dl/
RUN echo "c61fb5b91c72ecb1f2a61b166d65fd387d5ad51b12476078e96ef8db1c6f37a3  /dl/oss-cad-suite.tgz" | sha256sum -c - \
 && mkdir -p /out/opt/ppa-cad \
 && nice -n 19 tar -xzf /dl/oss-cad-suite.tgz -C /out/opt/ppa-cad --strip-components=1 --no-recursion -T /dl/osc20261101-native-four-tools-files.txt \
 && install -m 644 /dl/native-runtime-manifest.json /out/opt/ppa-cad/native-runtime-manifest.json \
 && rm /dl/oss-cad-suite.tgz

FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS system
RUN mkdir -p /scratch && chmod 1777 /scratch
ENV TMPDIR=/scratch
ENV PYTHONDONTWRITEBYTECODE=1
ENV REFERENCE_DIAGNOSTICS=/scratch/reference/diagnostics.log
ENV DEBIAN_FRONTEND=noninteractive
RUN printf 'APT::Snapshot "20261103T221500Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 bash coreutils ca-certificates \
 && rm /etc/apt/apt.conf.d/00snapshot \
 && cd /var/lib/apt/lists && rm -f archive.ubuntu.com_* security.ubuntu.com_* \
 && for f in snapshot.ubuntu.com_ubuntu_20261103T221500Z_dists_*; do s=${f#snapshot.ubuntu.com_ubuntu_20261103T221500Z_}; case $s in dists_noble-security_*) h=security;; *) h=archive;; esac; mv "$f" "$h.ubuntu.com_ubuntu_$s"; done
RUN SOURCE_DATE_EPOCH=1793664000 useradd -m -u 1001 oracle
ENV PATH=/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
COPY --from=osc1101 /out/opt/ppa-cad/ /opt/ppa-cad/

FROM system AS compile
COPY --from=nangate /dl/NangateOpenCellLibrary.v /opt/oracle/NangateOpenCellLibrary.v
COPY source/hardware/reference.v /opt/oracle/reference.v
COPY source/runtime/pin_replay.v source/runtime/pin_session.v /opt/chip/private/probe/
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

FROM system AS circuit-base
RUN mkdir -p /opt/chip /opt/chip/private /opt/chip/private/probe /opt/oracle /run/oracle /scratch/reference \
 && chown 0:0 /opt/chip \
 && chown 1001:1001 /opt/chip/private /opt/chip/private/probe /opt/oracle /run/oracle /scratch/reference \
 && chmod 700 /opt/chip/private /opt/chip/private/probe /opt/oracle \
 && chmod 755 /opt/chip /run/oracle /scratch/reference
COPY --from=compile --chown=1001:1001 --chmod=0700 /opt/chip/private/probe/model.vvp /opt/chip/private/probe/model.vvp
COPY --from=compile --chown=1001:1001 --chmod=0700 /opt/chip/private/probe/session.vvp /opt/chip/private/probe/session.vvp
COPY --from=nangate --chown=1001:1001 --chmod=0600 /dl/NangateOpenCellLibrary.v /opt/oracle/NangateOpenCellLibrary.v
COPY --chown=1001:1001 --chmod=0600 source/runtime/output-qualify.json source/runtime/output_qualify.py source/runtime/pin_replay.v source/runtime/pin_session.v source/runtime/ports.json source/runtime/ports.py source/runtime/probe.py source/runtime/replay_runtime.py source/runtime/replay_service.py source/runtime/service-config.json /opt/chip/private/probe/
COPY --chown=1001:1001 --chmod=0600 source/hardware/reference.v source/hardware/simulation.json /opt/oracle/
USER 1001:1001
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/chip/private/probe/replay_service.py", "--config", "/opt/chip/private/probe/service-config.json"]

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV TMPDIR="/scratch"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference/diagnostics.log"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PATH="/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip/private/probe/replay_service.py", "--config", "/opt/chip/private/probe/service-config.json"]
