ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN --mount=type=bind,source=.,target=/release-update python3 -I -B /release-update/apply_update.py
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
