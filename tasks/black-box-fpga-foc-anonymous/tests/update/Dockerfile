ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN --mount=type=bind,source=.,target=/release-update python3 -I -B /release-update/apply_update.py
RUN mkdir -p /run && mv /tests /run/material && mkdir /tests
COPY score.py /usr/local/lib/score.py
COPY --chmod=0755 test.sh /tests/test.sh
ENV PATH="/opt/ppa-cad/bin:/opt/chip/technology-power-v34/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV DEBIAN_FRONTEND="noninteractive"
ENV TMPDIR="/logs/verifier/tmp"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV MAKEFLAGS="-j2"
ENV YOSYS_MAX_THREADS="1"
ENV OMP_NUM_THREADS="1"
ENV OPENBLAS_NUM_THREADS="1"
ENV GOMAXPROCS="1"
ENV TMP="/logs/verifier/tmp"
ENV TEMP="/logs/verifier/tmp"
ENV HOME="/logs/verifier/home"
ENV XDG_CACHE_HOME="/logs/verifier/cache"
WORKDIR /scratch
USER root
ENTRYPOINT []
CMD ["sleep", "infinity"]
