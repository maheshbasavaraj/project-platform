# syntax=docker/dockerfile:1
# Hardened runtime image for the Learning Platform (item 94).
# Base is pinned to a real multi-arch index digest (python:3.12-slim).
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14

# Predictable, quiet Python in containers.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080 \
    PLATFORM_ENV=production \
    PLATFORM_DATA_DIR=/app/data

WORKDIR /app

# 1) Dependencies first so code edits do not invalidate the pip layer.
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# 2) Unprivileged runtime account + writable data volume.
RUN groupadd --system --gid 1001 app \
 && useradd --system --uid 1001 --gid app --home-dir /app --shell /usr/sbin/nologin app \
 && mkdir -p /app/data \
 && chown -R app:app /app

# 3) Application code last. NOTE: a root .dockerignore (item 86, core-owned)
#    must exclude .git, .venv, data/, .env*, __pycache__, *_backup_ui so no
#    secrets or local state are copied into the image.
COPY --chown=app:app . .

USER app

EXPOSE 8080

VOLUME ["/app/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT', '8080'), timeout=4).status == 200 else 1)" || exit 1

CMD ["sh", "-c", "exec uvicorn platform_app.app:app --host 0.0.0.0 --port ${PORT:-8080}"]
