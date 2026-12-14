ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN --mount=type=bind,source=.,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV PROBE_MAX_INSTANCES="1"
ENV PROBE_MAX_SESSIONS="1"
ENV PROBE_MAX_RUNS="1"
ENV TMPDIR="/scratch"
ENV TMP="/scratch"
ENV TEMP="/scratch"
ENV DEBIAN_FRONTEND="noninteractive"
ENV REFERENCE_DIAGNOSTICS="/scratch/reference-diagnostics"
WORKDIR /tmp
USER 1001:1001
ENTRYPOINT ["python3", "/opt/chip_reference/oracle.py"]
