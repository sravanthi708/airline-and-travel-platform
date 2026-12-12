# Golden image for every SkyLink service. One Dockerfile, one SERVICE build argument.
#   docker build --build-arg SERVICE=flight_search -t skylink/flight-search:dev services
#
# What makes it "golden" (see the Blueprint, section 9.6):
#   - base image pinned by digest, not by tag: the same bytes on every build. Dependabot
#     (.github/dependabot.yml) proposes a new digest when Python or Debian is patched.
#   - dependencies installed only from requirements.lock, with --require-hashes: pip refuses
#     any package whose hash differs from the one reviewed in Git.
#   - OS security updates applied at build time, so the image ships patched.
#   - two stages: build tools and pip stay in the builder; the runtime has no pip, setuptools
#     or wheel, and runs as a non-root user with a read-only-friendly layout.
#   - OCI labels (source, revision, created) tie the image to the commit that built it.
# CI (.github/workflows/images.yml) then scans it, signs it and publishes it to GHCR.

# python:3.12-slim (Debian 13), multi-arch index digest
ARG BASE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM ${BASE} AS builder
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
COPY requirements.lock /tmp/requirements.lock
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --require-hashes --only-binary=:all: -r /tmp/requirements.lock \
 && /opt/venv/bin/pip uninstall -y pip

FROM ${BASE}
ARG SERVICE
ARG REVISION=unknown
ARG CREATED=unknown
LABEL org.opencontainers.image.source="https://github.com/sravanthi708/airline-and-travel-platform" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.created="${CREATED}" \
      org.opencontainers.image.title="skylink-${SERVICE}" \
      org.opencontainers.image.description="SkyLink Air POC service ${SERVICE} (golden image)" \
      org.opencontainers.image.licenses="NOASSERTION"

ENV SERVICE=${SERVICE} \
    PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Patch the OS: Debian security fixes released after the base image (the CI scan fails on any
# fixable HIGH or CRITICAL finding). Then remove pip, setuptools and wheel from the system
# Python (the runtime installs nothing) and add the unprivileged user.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get clean && rm -rf /var/lib/apt/lists/* \
 && (python -m pip uninstall -y pip setuptools wheel 2>/dev/null || true) \
 && rm -rf /usr/local/lib/python3.12/ensurepip \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser

COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY --chown=root:root shared ./shared
COPY --chown=root:root ${SERVICE} ./${SERVICE}

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["sh", "-c", "exec uvicorn ${SERVICE}.main:app --host 0.0.0.0 --port 8000"]
