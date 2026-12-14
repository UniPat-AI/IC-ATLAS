ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN --mount=type=bind,source=.,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/opt/ppa-cad/bin"
ENV TMPDIR="/var/lib/chip-reference/spool"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PROBE_MAX_RUNS="1"
ENV REFERENCE_SPOOL="/var/lib/chip-reference/spool"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip-reference/service/oracle.py"]
