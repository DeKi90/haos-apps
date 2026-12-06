# syntax=docker/dockerfile:1
#
# One file, two images:
#
#   docker build --target standalone -t immich-collage .      plain Docker / compose
#   docker build -t immich-collage-ha .                       the Home Assistant app (default)
#
# Home Assistant builds the LAST stage, so `homeassistant` has to stay at the bottom.

ARG PYTHON_VERSION=3.13

FROM python:${PYTHON_VERSION}-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY pyproject.toml ./
COPY src ./src
RUN python -m venv /opt/venv && /opt/venv/bin/pip install .

FROM python:${PYTHON_VERSION}-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH=/opt/venv/bin:$PATH
COPY --from=builder /opt/venv /opt/venv
# The daily fetch time is in the local time zone (Home Assistant passes it in TZ).
RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

FROM base AS standalone
# Needs IMMICH_URL and IMMICH_API_KEY; mount a profiles.yaml at /config/profiles.yaml.
# Mount a folder at /cache to keep the photo cache across container restarts.
ENV HOST=0.0.0.0 PORT=8080 PROFILES_FILE=/config/profiles.yaml CACHE_DIR=/cache
RUN mkdir /cache && chown 1000:1000 /cache
EXPOSE 8080
USER 1000:1000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ['PORT'], timeout=4)"]
CMD ["immich-collage"]

FROM base AS homeassistant
ARG BUILD_ARCH
ARG BUILD_VERSION
EXPOSE 8099
CMD ["immich-collage-ha"]
