ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN --mount=type=bind,source=.,target=/release-update python3 -I -B /release-update/apply_update.py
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
