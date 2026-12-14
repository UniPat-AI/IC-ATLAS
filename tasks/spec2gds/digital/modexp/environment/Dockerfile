FROM --platform=linux/amd64 openroad/orfs@sha256:05eec13a76cd648c255b369b7886cdf9b6a71e0afda8f48d4dab3b5e8b104045

COPY dependencies/ /tmp/ic_atlas_dependencies/
RUN echo 'ea6d179d317d55a6b3ce50c14affd9ca7d8e0f984f612a56b1c85f42914e7e3c  /tmp/ic_atlas_dependencies/SHA256SUMS' | sha256sum --check --strict && \
    cd /tmp/ic_atlas_dependencies && \
    sha256sum --check --strict SHA256SUMS && \
    tar -xzf runtime_additions.tar.gz -C / && \
    sha256sum --check --strict runtime_files.sha256 && \
    install -d /opt/pdk/sky130hd/verilog /usr/share/licenses/ic_atlas && \
    install -m 0444 sky130_fd_sc_hd_glsim.v /opt/pdk/sky130hd/verilog/sky130_fd_sc_hd_glsim.v && \
    cp LICENSES/* /usr/share/licenses/ic_atlas/ && \
    python3 -c 'import tomli, yaml; assert tomli.__version__ == "2.4.1"; assert yaml.__version__ == "6.0.3"' && \
    rm -rf /tmp/ic_atlas_dependencies
ENV IC_ATLAS_GLSIM_LIB=/opt/pdk/sky130hd/verilog/sky130_fd_sc_hd_glsim.v

RUN mkdir -p /opt/ic_atlas/gds && \
    cp /OpenROAD-flow-scripts/flow/util/def2stream.py /OpenROAD-flow-scripts/flow/util/generate_klayout_tech.py /opt/ic_atlas/gds/ && \
    chmod 0444 /opt/ic_atlas/gds/*.py && \
    chmod 0555 /opt/ic_atlas/gds && \
    rm -rf /OpenROAD-flow-scripts/flow/Makefile /OpenROAD-flow-scripts/flow/scripts /OpenROAD-flow-scripts/flow/designs \
           /OpenROAD-flow-scripts/flow/test /OpenROAD-flow-scripts/flow/docs /OpenROAD-flow-scripts/flow/tutorials \
           /OpenROAD-flow-scripts/flow/util /OpenROAD-flow-scripts/flow/settings.mk /OpenROAD-flow-scripts/flow/BUILD \
           /OpenROAD-flow-scripts/flow/README.md /OpenROAD-flow-scripts/tools/AutoTuner && \
    test ! -e /OpenROAD-flow-scripts/flow/Makefile

LABEL ic-atlas.image-role="agent" ic-atlas.bootstrap-policy="authored-flow-no-bootstrap-v1"
RUN rm -rf /opt/ic_atlas/orfs_boot /OpenROAD-flow-scripts/tools/AutoTuner && \
    test ! -e /opt/ic_atlas/orfs_boot && \
    test ! -e /OpenROAD-flow-scripts/flow/Makefile

RUN mkdir -p /etc/ic_atlas && install -d -o root -g root -m 0700 /tests
COPY --chmod=0444 measure.sdc /etc/ic_atlas/measure.sdc
COPY --chmod=0444 archive_flow_artifacts.sh /etc/ic_atlas/archive_flow_artifacts.sh
COPY --chmod=0444 session_clock.py /etc/ic_atlas/session_clock.py
COPY --chmod=0444 bootstrap_policy.json /etc/ic_atlas/bootstrap_policy.json
COPY --chmod=0444 check_agent_environment.py /etc/ic_atlas/check_agent_environment.py
COPY --chmod=0444 ic_atlas_stamp.c /etc/ic_atlas/ic_atlas_stamp.c
RUN chmod 0555 /etc/ic_atlas
COPY --chmod=0755 ic_atlas_checkpoint.sh /usr/local/bin/ic_atlas_checkpoint

RUN gcc -O2 -static -Wall -o /usr/local/bin/ic_atlas_stamp /etc/ic_atlas/ic_atlas_stamp.c && \
    chown root:root /usr/local/bin/ic_atlas_stamp && \
    chmod 4755 /usr/local/bin/ic_atlas_stamp && \
    test -u /usr/local/bin/ic_atlas_stamp && \
    mkdir -p /var/lib/ic_atlas && \
    chown root:root /var/lib/ic_atlas && \
    chmod 0755 /var/lib/ic_atlas

RUN mkdir -p /app/pdk /app/out /app/flow /app/src && \
    cp -rs /OpenROAD-flow-scripts/flow/platforms/sky130hd/. /app/pdk/
COPY --chmod=0444 scaffold/setup.tcl /app/pdk/setup.tcl

RUN mkdir -p /app/docs && \
    PATH=/OpenROAD-flow-scripts/tools/install/yosys/bin:$PATH \
      yosys -p 'help -all' > /app/docs/yosys_reference.txt 2>&1 && \
    PATH=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:$PATH \
      sh -c 'echo help | openroad -no_init > /app/docs/openroad_reference.txt 2>&1' && \
    printf '%s\n' \
      '# /app/docs provenance' \
      '' \
      '- yosys_reference.txt    = `yosys -p "help -all"` output of the in-image yosys (ISC).' \
      '- openroad_reference.txt = `help` output of the in-image OpenROAD (BSD-3).' \
      '' \
      'Generated at image build from the pinned binaries: version-exact,' \
      'reference facts only (command syntax/semantics). PDK data lives in' \
      '/app/pdk (lef/lib/config.mk/drc deck). No tuning guidance is provided.' \
      > /app/docs/PROVENANCE.md && \
    chmod -R a-w /app/docs

COPY --chmod=0644 flow_stub/synth.tcl /app/flow/synth.tcl
COPY --chmod=0644 flow_stub/flow.tcl  /app/flow/flow.tcl

RUN mkdir -p /app/src
COPY --chmod=0644 spec/ /app/spec/
COPY --chmod=0644 constraint.sdc /app/constraint.sdc
COPY --chmod=0644 README.md /app/README.md

RUN mkdir -p /app/tb

RUN groupadd -g 2000 ic_atlas && \
    useradd -u 2000 -g 2000 -m -s /bin/bash ic_atlas && \
    chown -R ic_atlas:ic_atlas /app/src /app/flow /app/out /app/tb /app/constraint.sdc && \
    chown ic_atlas:ic_atlas /app

WORKDIR /app
RUN test "$(stat -c '%u:%g:%a' /tests)" = '0:0:700' && \
    test -z "$(find /tests -mindepth 1 -print -quit)"
USER ic_atlas

RUN python3 -I /etc/ic_atlas/check_agent_environment.py
