ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN --mount=type=bind,source=.,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/ppa-cad/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV TMPDIR="/var/lib/reference-sessions"
ENV REFERENCE_DIAGNOSTICS="/var/lib/reference-sessions/diagnostics.log"
WORKDIR /var/lib/reference-sessions
USER 1001:1001
ENTRYPOINT ["python3", "-B", "/opt/chip/private/probe/native_service.py", "--config", "/opt/chip/private/probe/service-config.json"]
