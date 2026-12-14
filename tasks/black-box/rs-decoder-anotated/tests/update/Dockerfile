ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
RUN --mount=type=bind,source=.,target=/release-update python3 -I -B /release-update/apply_update.py
RUN mkdir -p /run && mv /tests /run/material && mkdir /tests
COPY score.py /usr/local/lib/score.py
COPY --chmod=0755 test.sh /tests/test.sh
ENV PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/opt/ppa-cad/bin"
ENV TMPDIR="/scratch"
ENV PYTHONDONTWRITEBYTECODE="1"
ENV DEBIAN_FRONTEND="noninteractive"
ENV PYTHONPATH="/F-inputs/runtime:/P-inputs"
WORKDIR /app
USER root
ENTRYPOINT []
CMD ["sleep", "infinity"]
