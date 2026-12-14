# syntax=docker/dockerfile:1.7.0@sha256:dbbd5e059e8a07ff7ea6233b213b36aa516b4c53c645f1817a4dd18b83cbea56
FROM ubuntu:22.04@sha256:0e0a0fc6d18feda9db1590da249ac93e8d5abfea8f4c3c0c849ce512b5ef8982
ARG DEBIAN_FRONTEND=noninteractive
# Bootstrap HTTPS trust from a checksummed package, then use a fixed APT snapshot.
COPY dependencies/ca-certificates_20260601~22.04.1_all.deb /tmp/bootstrap-ca.deb
RUN echo '6e8cdcc8c86103acd4fc14649eac62ff2037108389074a7b167567af33c32245  /tmp/bootstrap-ca.deb' | sha256sum --check --strict && \
    dpkg-deb -x /tmp/bootstrap-ca.deb /tmp/bootstrap-ca && \
    cat /tmp/bootstrap-ca/usr/share/ca-certificates/mozilla/*.crt > /tmp/bootstrap-ca.pem && \
    printf '%s\n' \
        'deb [check-valid-until=no] https://snapshot.ubuntu.com/ubuntu/20260816T091207Z jammy main restricted universe multiverse' \
        'deb [check-valid-until=no] https://snapshot.ubuntu.com/ubuntu/20260816T091207Z jammy-updates main restricted universe multiverse' \
        'deb [check-valid-until=no] https://snapshot.ubuntu.com/ubuntu/20260816T091207Z jammy-security main restricted universe multiverse' \
        'deb [check-valid-until=no] https://snapshot.ubuntu.com/ubuntu/20260816T091207Z jammy-backports main restricted universe multiverse' > /etc/apt/sources.list && \
    apt-get -o Acquire::https::CaInfo=/tmp/bootstrap-ca.pem update -qq && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::https::CaInfo=/tmp/bootstrap-ca.pem \
        install -y -qq --no-install-recommends \
        build-essential=12.9ubuntu3 tcl-dev=8.6.11+1build2 tk-dev=8.6.11+1build2 m4=1.4.18-5ubuntu2 \
        csh=20110502-7 libx11-dev=2:1.7.5-1ubuntu0.3 libcairo2-dev=1.16.0-5ubuntu2.1 \
        libxpm-dev=1:3.5.12-1ubuntu0.22.04.3 flex=2.6.4-8build2 bison=2:3.8.2+dfsg-1build1 \
        autoconf=2.71-2 automake=1:1.16.5-1.3 libtool=2.4.6-15build2 libfftw3-dev=3.3.8-2ubuntu8 \
        perl=5.34.0-3ubuntu1.7 help2man=1.49.1 libfl-dev=2.6.4-8build2 \
        zlib1g-dev=1:1.2.11.dfsg-2ubuntu9.2 netgen-lvs=1.5.133-1.1 python3=3.10.6-1~22.04.1 \
        python3-pip=22.0.2+dfsg-1ubuntu0.7 curl=7.81.0-1ubuntu1.25 ca-certificates=20260601~22.04.1 \
        git=1:2.34.1-1ubuntu1.17 procps=2:3.3.17-6ubuntu2.1 && \
    apt-get clean && rm -rf /var/lib/apt/lists/* /tmp/bootstrap-ca /tmp/bootstrap-ca.deb /tmp/bootstrap-ca.pem
RUN cd /tmp && curl -sL https://codeload.github.com/RTimothyEdwards/magic/tar.gz/refs/tags/8.3.483 -o magic.tgz && \
    echo 'af3d1de355a8c7ac1bb5765c6013e2f2c211257eae88d6638c56b4ec2586d0ee  magic.tgz' | sha256sum -c - && \
    tar xzf magic.tgz && cd magic-8.3.483 && \
    ./configure --prefix=/usr/local >/dev/null && make -j"$(nproc)" >/dev/null 2>&1 && \
    make install >/dev/null 2>&1 && cd / && rm -rf /tmp/magic*
# Build Xschem for headless schematic netlisting.
RUN cd /tmp && curl -sL https://codeload.github.com/StefanSchippers/xschem/tar.gz/refs/tags/3.4.6 -o xschem.tgz && \
    tar xzf xschem.tgz && cd xschem-3.4.6 && \
    ./configure --prefix=/usr/local >/dev/null && make -j"$(nproc)" >/dev/null 2>&1 && \
    make install >/dev/null 2>&1 && cd / && rm -rf /tmp/xschem*
# Build ngspice 42 with XSPICE and explicit FMA flags; x86-64 requires FMA support.
RUN cd /tmp && curl -fsSL https://codeload.github.com/imr/ngspice/tar.gz/refs/tags/ngspice-42 -o ngspice.tgz && \
    tar xzf ngspice.tgz && cd ngspice-ngspice-42 && \
    ./autogen.sh >/dev/null 2>&1 && \
    ngspice_cflags="-O2 -s -Wall -Wextra -Wmissing-prototypes -Wstrict-prototypes -Wnested-externs -Wold-style-definition -Wredundant-decls -Wconversion -Wno-unused-but-set-variable -ffp-contract=fast" && \
    case "$(gcc -dumpmachine)" in \
        x86_64-*) ngspice_cflags="$ngspice_cflags -mfma" ;; \
        aarch64-*) ;; \
        *) echo "Unsupported ngspice FMA target: $(gcc -dumpmachine)" >&2; exit 1 ;; \
    esac && \
    CFLAGS="$ngspice_cflags" ./configure --prefix=/usr/local --disable-debug --enable-xspice \
        --with-readline=no --without-x >/dev/null 2>&1 && \
    make -j"$(nproc)" >/dev/null 2>&1 && make install >/dev/null 2>&1 && \
    cd / && rm -rf /tmp/ngspice*
RUN cd /tmp && curl -fsSL https://codeload.github.com/verilator/verilator/tar.gz/refs/tags/v5.034 -o verilator.tgz && \
    tar xzf verilator.tgz && cd verilator-5.034 && \
    autoconf >/dev/null 2>&1 && ./configure --prefix=/usr/local >/dev/null 2>&1 && \
    make -j"$(nproc)" >/dev/null 2>&1 && make install >/dev/null 2>&1 && \
    cd / && rm -rf /tmp/verilator*
# Install the pinned sky130A PDK and KLayout for extraction and inspection.
COPY install_pdk.py /tmp/install_pdk.py
RUN python3 -m pip install --no-cache-dir --only-binary=:all: --no-deps \
        anyio==4.14.2 certifi==2026.7.22 click==8.4.2 exceptiongroup==1.3.1 h11==0.16.0 \
        httpcore==1.0.9 httpx==0.28.1 idna==3.18 klayout==0.30.10 markdown-it-py==4.2.0 \
        mdurl==0.1.2 pcpp==1.30 Pygments==2.20.0 PyYAML==6.0.3 rich==13.9.4 \
        typing_extensions==4.16.0 volare==0.20.6 zstandard==0.25.0 && \
    python3 -m pip check && \
    python3 /tmp/install_pdk.py && rm /tmp/install_pdk.py && \
    V=/root/.volare/volare/sky130/versions/c6d73a35f524070e85faff4a6a9eef49553ebc2b && \
    rm -rf "$V/sky130B" && \
    find "$V/sky130A/libs.ref" -maxdepth 1 -mindepth 1 \
        -not -name sky130_fd_pr -not -name sky130_fd_sc_hd -not -name sky130_fd_sc_hvl \
        -exec rm -rf {} + && \
    for d in sky130_fd_sc_hd sky130_fd_sc_hvl; do \
        find "$V/sky130A/libs.ref/$d" -maxdepth 1 -mindepth 1 -not -name spice \
            -exec rm -rf {} + ; done && \
    echo 'path search +/root/.volare/sky130A/libs.ref/sky130_fd_pr/mag' \
        >> /root/.volare/sky130A/libs.tech/magic/sky130A.magicrc
ENV PDK_ROOT=/root/.volare PDKPATH=/root/.volare/sky130A
# Build the pinned Netgen version and expose it as netgen-lvs.
RUN cd /tmp && curl -sL https://codeload.github.com/RTimothyEdwards/netgen/tar.gz/refs/tags/1.5.323 -o netgen.tgz && \
    tar xzf netgen.tgz && cd netgen-1.5.323 && \
    ./configure --prefix=/usr/local >/dev/null && make -j"$(nproc)" >/dev/null 2>&1 && \
    make install >/dev/null 2>&1 && \
    rm -f /usr/bin/netgen-lvs && ln -sf /usr/local/bin/netgen /usr/local/bin/netgen-lvs && \
    cd / && rm -rf /tmp/netgen*
WORKDIR /app
# Standard pinned tools/PDK and a standalone testing description only.
# Python libraries for the agent's own analysis (pinned, wheels only).
RUN python3 -m pip install --no-cache-dir --only-binary=:all: --no-deps \
        contourpy==1.3.2 cycler==0.12.1 fonttools==4.65.0 kiwisolver==1.5.1 matplotlib==3.10.9 \
        numpy==2.2.6 packaging==26.3 pillow==12.3.0 pyparsing==3.3.3 python-dateutil==3.0.0 \
        scipy==1.15.3 six==1.17.0 tzdata==2026.6
COPY TESTING.md /app/TESTING.md
COPY canonical_flat_pex.py /opt/ams/canonical_flat_pex.py

# IC Atlas CPU-end policy. Official tests are uploaded only after agent exit.
RUN --network=none mkdir -p /etc/ic_atlas /etc/ic_atlas /opt/pdk /var/lib/ic_atlas /logs/agent && \
    chmod o+x /root && chmod -R a+rX /root/.volare && \
    groupadd -g 2000 ic_atlas && useradd -m -u 2000 -g 2000 -s /bin/bash ic_atlas && \
    chown ic_atlas:ic_atlas /app /logs/agent && \
    touch /var/lib/ic_atlas/stamps.jsonl && chmod 0755 /var/lib/ic_atlas && \
    chmod 0644 /var/lib/ic_atlas/stamps.jsonl
ENV PDK_ROOT=/root/.volare PDKPATH=/root/.volare/sky130A PYTHONDONTWRITEBYTECODE=1
COPY --chmod=0444 agent_limits.json /etc/ic_atlas/agent_limits.json
COPY --chmod=0444 session_clock.py /etc/ic_atlas/session_clock.py
COPY --chmod=0444 ic_atlas_stamp.c /etc/ic_atlas/ic_atlas_stamp.c
COPY --chmod=0755 ic_atlas_checkpoint /usr/local/bin/ic_atlas_checkpoint
RUN --network=none gcc -O2 -static -Wall -o /usr/local/bin/ic_atlas_stamp /etc/ic_atlas/ic_atlas_stamp.c && \
    chown root:root /usr/local/bin/ic_atlas_stamp && chmod 4755 /usr/local/bin/ic_atlas_stamp && \
    chown root:root /usr/local/bin/ic_atlas_checkpoint && chmod 0755 /usr/local/bin/ic_atlas_checkpoint && \
    python3 -I -c "import os; os.setgroups([]); os.setgid(2000); os.setuid(2000); p='/usr/local/bin/ic_atlas_checkpoint'; assert os.access(p, os.R_OK | os.X_OK) and not os.access(p, os.W_OK)" && \
    chmod -R a-w /etc/ic_atlas /etc/ic_atlas
WORKDIR /app
CMD ["sleep", "infinity"]
