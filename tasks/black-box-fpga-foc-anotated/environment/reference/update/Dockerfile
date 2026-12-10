ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN --mount=type=bind,source=.,target=/release-update python3 -I -B /release-update/apply_update.py
ENV PATH="/opt/ppa-cad/bin:/opt/hdl-tools/bin:/opt/chip/technology-power-v34/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV TMPDIR="/var/lib/reference/tmp"
ENV TMP="/scratch"
ENV TEMP="/scratch"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV JAVA_HOME="/opt/hdl-tools/jdk"
ENV COURSIER_CACHE="/opt/hdl-tools/coursier"
ENV REFERENCE_DIAGNOSTICS="/var/lib/reference/diagnostics"
WORKDIR /scratch
USER 1001:1001
ENTRYPOINT []
CMD ["python3", "/opt/reference/binary_reference_service.py"]
