
FROM ubuntu@sha256:534baea6a22c03a63003dbc8dbe78fe34bc0d7e595d9a9dc9834884ff530eb55 AS nangate
ADD https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib /dl/cells.lib
COPY --chmod=0600 source/rebuild/nangate/NangateOpenCellLibrary.v /dl/NangateOpenCellLibrary.v
COPY --chmod=0600 source/rebuild/nangate/LICENSE /dl/LICENSE
RUN printf '%s  %s\n' \
      8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1 /dl/cells.lib \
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
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1
RUN printf 'APT::Snapshot "20261105T125600Z";\nAcquire::https::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/00snapshot \
 && apt-get update && nice -n 19 apt-get install -y --no-install-recommends python3 build-essential git make curl ca-certificates util-linux \
 && rm /etc/apt/apt.conf.d/00snapshot && rm -rf /var/lib/apt/lists/*
COPY --from=osc1101 /out/opt/ppa-cad/ /opt/ppa-cad/
ENV PATH=/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
LABEL org.ic-atlas.black-box.kind=shared-native-toolchain org.ic-atlas.black-box.carrier-sha256=48d7905e9f8f0466e9e43360b447493e2a1bf925f5e3d5050df79d1b32b09138
CMD ["/bin/bash"]
ENV PYTHONDONTWRITEBYTECODE=1 TMPDIR=/scratch TMP=/scratch TEMP=/scratch
RUN mkdir -p /scratch && chmod 1777 /scratch
RUN export SOURCE_DATE_EPOCH=1793923200 && usermod -l agent -d /home/agent -m ubuntu && groupmod -n agent ubuntu && useradd -m -u 1001 oracle && useradd -M -u 1002 evaluator
ENV PATH=/opt/ppa-cad/bin:/opt/chip/technology-power-v34/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN python3 -c "import pathlib,shutil; a=pathlib.Path('/opt/ppa-cad/lib/ivl'); b=a.with_name('ivl-probe'); shutil.copytree(a,b,symlinks=True); [(p.write_bytes(b''.join(l for l in p.read_bytes().splitlines(keepends=True) if b'nodangle' not in l))) for p in b.glob('*.conf')]"
ENV REFERENCE_DIAGNOSTICS=/scratch/reference/diagnostics.log

FROM system AS compile
COPY --from=nangate /dl/NangateOpenCellLibrary.v /cells.v
COPY source/hardware/oracle.v /ctx/hardware/oracle.v
COPY source/runtime/pin_replay.v source/runtime/pin_session.v /ctx/runtime/
COPY source/rebuild/vvp_build.py source/rebuild/vvp-build.json /build/
RUN nice -n 19 python3 -B /build/vvp_build.py /build/vvp-build.json

FROM system AS circuit-base
RUN mkdir -p /opt/chip /opt/chip/private /opt/chip/private/probe /opt/oracle /run/oracle /scratch/reference \
 && chown 0:0 /opt/chip \
 && chown 1001:1001 /opt/chip/private /opt/chip/private/probe /opt/oracle /run/oracle /scratch/reference \
 && chmod 700 /opt/chip/private /opt/chip/private/probe /opt/oracle \
 && chmod 755 /opt/chip /run/oracle /scratch/reference
COPY --from=compile --chown=0:0 --chmod=0755 /ctx/runtime/model.vvp /opt/chip/private/probe/model.vvp
COPY --from=compile --chown=0:0 --chmod=0755 /ctx/runtime/session.vvp /opt/chip/private/probe/session.vvp
COPY --from=nangate --chown=1001:1001 --chmod=0600 /dl/LICENSE /opt/oracle/LICENSE
COPY --from=nangate --chown=1001:1001 --chmod=0600 /dl/NangateOpenCellLibrary.v /opt/oracle/NangateOpenCellLibrary.v
COPY --from=nangate --chown=1001:1001 --chmod=0600 /dl/cells.lib /opt/oracle/cells.lib
COPY --from=nangate --chown=1001:1001 --chmod=0400 /dl/NangateOpenCellLibrary.v /opt/oracle/cells.v
COPY --chown=1001:1001 --chmod=0600 source/runtime/output-qualify.json source/runtime/output_qualify.py source/runtime/pin_replay.v source/runtime/pin_session.v source/runtime/ports.json source/runtime/ports.py source/runtime/probe.py source/runtime/replay_runtime.py source/runtime/replay_service.py /opt/chip/private/probe/
COPY --chown=0:0 --chmod=0644 source/runtime/service-config.json /opt/chip/private/probe/
COPY --chown=1001:1001 --chmod=0600 source/rebuild/files/opt/oracle/simulation.json /opt/oracle/
COPY --chown=0:0 --chmod=0644 source/hardware/oracle.v /opt/oracle/
USER 1001:1001
WORKDIR /scratch
ENTRYPOINT ["python3", "/opt/chip/private/probe/replay_service.py", "--config", "/opt/chip/private/probe/service-config.json"]

FROM circuit-base
USER root
RUN --mount=type=bind,source=update,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/ppa-cad/bin:/opt/chip/technology-power-v34/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV TMPDIR="/scratch"
ENV TMP="/scratch"
ENV TEMP="/scratch"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference/diagnostics.log"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip/private/probe/replay_service.py", "--config", "/opt/chip/private/probe/service-config.json"]
