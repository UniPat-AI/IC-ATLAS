# syntax=docker/dockerfile:1.7.0@sha256:dbbd5e059e8a07ff7ea6233b213b36aa516b4c53c645f1817a4dd18b83cbea56
FROM ubuntu:22.04@sha256:0e0a0fc6d18feda9db1590da249ac93e8d5abfea8f4c3c0c849ce512b5ef8982 AS tools
ARG DEBIAN_FRONTEND=noninteractive
# Bootstrap HTTPS trust from a checksummed package, then use a fixed APT snapshot.
ADD --checksum=sha256:6e8cdcc8c86103acd4fc14649eac62ff2037108389074a7b167567af33c32245 https://snapshot.ubuntu.com/ubuntu/20260816T091207Z/pool/main/c/ca-certificates/ca-certificates_20260601~22.04.1_all.deb /tmp/bootstrap-ca.deb
RUN dpkg-deb -x /tmp/bootstrap-ca.deb /tmp/bootstrap-ca && \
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
# Build settings are declared after the pinned APT layer so it is shared with the other tasks' images.
ARG BUILD_JOBS=4
ENV SOURCE_DATE_EPOCH=1791504000
RUN cd /tmp && curl -fsSL https://codeload.github.com/RTimothyEdwards/magic/tar.gz/refs/tags/8.3.681 -o magic.tgz && \
    echo '554a0025d1d236ed715cb2e0b2e5d2292872bc0a3ff0465eb89b6aac3aedc050  magic.tgz' | sha256sum -c - && \
    tar xzf magic.tgz && cd magic-8.3.681 && \
    ./configure --prefix=/usr/local >/dev/null && make -j"$BUILD_JOBS" >/dev/null 2>&1 && \
    make install >/dev/null 2>&1 && cd / && rm -rf /tmp/magic*
# Build Xschem for headless schematic netlisting.
RUN cd /tmp && curl -fsSL https://codeload.github.com/StefanSchippers/xschem/tar.gz/refs/tags/3.4.6 -o xschem.tgz && \
    echo '25bd15ebc39798a513c1a788f656838463a8efbe2cbfe733a5f59608b3857195  xschem.tgz' | sha256sum -c - && \
    tar xzf xschem.tgz && cd xschem-3.4.6 && \
    ./configure --prefix=/usr/local >/dev/null && make -j"$BUILD_JOBS" >/dev/null 2>&1 && \
    make install >/dev/null 2>&1 && cd / && rm -rf /tmp/xschem*
# Build ngspice 42 with XSPICE and explicit FMA flags; x86-64 requires FMA support.
RUN cd /tmp && curl -fsSL https://codeload.github.com/imr/ngspice/tar.gz/refs/tags/ngspice-42 -o ngspice.tgz && \
    echo 'd6e566aa72bd289ca9a4f985ab0bcace4e5530fe9e970e18f2f9e99715f96174  ngspice.tgz' | sha256sum -c - && \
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
    make -j"$BUILD_JOBS" >/dev/null 2>&1 && make install >/dev/null 2>&1 && \
    cd / && rm -rf /tmp/ngspice*
RUN cd /tmp && curl -fsSL https://codeload.github.com/verilator/verilator/tar.gz/refs/tags/v5.034 -o verilator.tgz && \
    echo '002da98e316ca6eee40407f5deb7d7c43a0788847d39c90d4d31ddbbc03020e8  verilator.tgz' | sha256sum -c - && \
    tar xzf verilator.tgz && cd verilator-5.034 && \
    autoconf >/dev/null 2>&1 && ./configure --prefix=/usr/local >/dev/null 2>&1 && \
    make -j"$BUILD_JOBS" >/dev/null 2>&1 && make install >/dev/null 2>&1 && \
    cd / && rm -rf /tmp/verilator*
RUN python3 -m pip install --no-cache-dir --only-binary=:all: --no-deps \
        anyio==4.14.2 certifi==2026.7.22 click==8.4.2 exceptiongroup==1.3.1 h11==0.16.0 \
        httpcore==1.0.9 httpx==0.28.1 idna==3.19 iniconfig==2.3.0 klayout==0.30.10 \
        markdown-it-py==4.2.0 mdurl==0.1.2 packaging==26.3 pcpp==1.30 pluggy==1.6.0 \
        Pygments==2.21.0 pytest==8.3.4 PyYAML==6.0.3 rich==13.9.4 tomli==2.4.1 \
        typing_extensions==4.16.0 volare==0.20.6 zstandard==0.25.0 && \
    python3 -m pip check
RUN python3 - <<'PDK_INSTALL'
"""Install the original sky130A retained files using pinned public release assets."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile

import zstandard

VERSION = 'c6d73a35f524070e85faff4a6a9eef49553ebc2b'
ROOT = Path('/root/.volare')
DEST = ROOT / 'volare/sky130/versions' / VERSION
ASSETS = {
    'common': '8a7f06212c6d9fa5a1da6145f559f48a903434a5c5b6cd5352363700b6cadb94',
    'sky130_fd_pr': 'dcb49c7450dfb55c91ce315d258563895df1ed75d4a9090064aade8290030a87',
    'sky130_fd_sc_hd': 'd99597664379c9b73176858b19c47cb5dc217d478124ae0d64c9bf1145cb3e4a',
    'sky130_fd_sc_hvl': 'f32ef88df30e0de61d67a2e5f76eaa80160f09fb5528aba4d8e7291384cde993',
}


def safe_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts:
        raise RuntimeError('Unsafe PDK member path: ' + name)
    return path


def keep(path):
    parts = path.parts
    if not parts or parts[0] != 'sky130A':
        return False
    if 'libs.ref' not in parts:
        return True
    index = parts.index('libs.ref')
    if len(parts) <= index + 1:
        return True
    library = parts[index + 1]
    if library == 'sky130_fd_pr':
        return True
    if library not in ('sky130_fd_sc_hd', 'sky130_fd_sc_hvl'):
        return False
    return len(parts) <= index + 2 or parts[index + 2] == 'spice'


DEST.mkdir(parents=True, exist_ok=True)
manifest = {}
links = []
directories = []
for name, expected in ASSETS.items():
    url = 'https://github.com/chipfoundry/volare/releases/download/sky130-' + VERSION + '/' + name + '.tar.zst'
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / (name + '.tar.zst')
        subprocess.run(['curl', '-fsSL', '--connect-timeout', '30', '--max-time', '600',
                        '--retry', '1', '--retry-delay', '2', url, '-o', str(archive)], check=True)
        digest = hashlib.sha256()
        with archive.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise RuntimeError('Public PDK archive checksum mismatch: ' + name)
        selected = 0
        with archive.open('rb') as stream, zstandard.ZstdDecompressor().stream_reader(stream) as raw:
            with tarfile.open(fileobj=raw, mode='r|') as tar:
                for member in tar:
                    path = safe_path(member.name)
                    if not keep(path):
                        continue
                    selected += 1
                    target = DEST / str(path)
                    if member.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                        directories.append((target, member.mode & 0o777, member.mtime))
                    elif member.isfile():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with tar.extractfile(member) as source, target.open('wb') as output:
                            shutil.copyfileobj(source, output, length=1024 * 1024)
                        target.chmod(member.mode & 0o777)
                        os.utime(target, (member.mtime, member.mtime))
                    elif member.issym() or member.islnk():
                        links.append((target, member.linkname, member.issym()))
                    else:
                        raise RuntimeError('Unsupported PDK archive member: ' + member.name)
        manifest[name] = {'public_url': url, 'sha256': expected,
                          'archive_bytes': archive.stat().st_size, 'retained_members': selected}
        print('PDK archive verified and retained:', name, selected, flush=True)
for target, linkname, symbolic in links:
    target.parent.mkdir(parents=True, exist_ok=True)
    source = target.parent / linkname if symbolic else DEST / str(safe_path(linkname))
    if not source.resolve().is_relative_to(DEST.resolve()):
        raise RuntimeError('PDK link escapes the pinned version')
    if symbolic:
        target.symlink_to(linkname)
    else:
        os.link(source, target)
for directory, mode, mtime in reversed(directories):
    directory.chmod(mode)
    os.utime(directory, (mtime, mtime))
(ROOT / 'sky130A').symlink_to(DEST / 'sky130A')
record = Path('/usr/local/share/ams-pdk/install-manifest.json')
record.parent.mkdir(parents=True, exist_ok=True)
record.write_text(json.dumps({'version': VERSION, 'archives': manifest,
                              'retention': 'sky130A common and primitives; HD/HVL spice only'}, indent=2) + '\n')
PDK_INSTALL
RUN printf 'open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b\n' > /root/.volare/sky130A/SOURCES && \
    echo 'f43f39b709c467067fca070a3f725fc75b883986c613ecf7fed9e3b58ebcc58d  /root/.volare/sky130A/SOURCES' | sha256sum -c - && \
    echo 'path search +/root/.volare/sky130A/libs.ref/sky130_fd_pr/mag' \
        >> /root/.volare/sky130A/libs.tech/magic/sky130A.magicrc
ENV PDK_ROOT=/root/.volare
ENV PDKPATH=/root/.volare/sky130A
# Build the pinned Netgen version and expose it as netgen-lvs.
RUN cd /tmp && curl -fsSL https://codeload.github.com/RTimothyEdwards/netgen/tar.gz/refs/tags/1.5.323 -o netgen.tgz && \
    echo '828143182bab5b3242c28a4faecc1f82e1e83221cee84e509bb5c5fba0567a53  netgen.tgz' | sha256sum -c - && \
    tar xzf netgen.tgz && cd netgen-1.5.323 && \
    mkdir /tmp/netgen-build-metadata && \
    printf '%s\n' '#!/bin/sh' 'exec /bin/date -u --date="@${SOURCE_DATE_EPOCH}" "$@"' > /tmp/netgen-build-metadata/date && \
    chmod 755 /tmp/netgen-build-metadata/date && \
    PATH="/tmp/netgen-build-metadata:$PATH" ./configure --prefix=/usr/local >/dev/null && \
    PATH="/tmp/netgen-build-metadata:$PATH" make -j"$BUILD_JOBS" >/dev/null 2>&1 && \
    PATH="/tmp/netgen-build-metadata:$PATH" make install >/dev/null 2>&1 && \
    rm -f /usr/bin/netgen-lvs && ln -sf /usr/local/bin/netgen /usr/local/bin/netgen-lvs && \
    cd / && rm -rf /tmp/netgen*


FROM tools AS runtime
WORKDIR /app
# Public test specification only; task-specific executable tests remain verifier-side.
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
    chmod -R a-w /etc/ic_atlas /etc/ic_atlas
WORKDIR /app
CMD ["sleep", "infinity"]
