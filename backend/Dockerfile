# Tropa backend: FastAPI API + the web app (PWA) it serves.
#
# Two stages: the first downloads/builds Python packages as wheels, the second
# only installs those wheels. Build tools and pip caches stay out of the final image.

# ---- Stage 1: build wheels ----------------------------------------------
FROM python:3.12-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

# ---- Stage 2: runtime ----------------------------------------------------
FROM python:3.12-slim

# No .pyc files in the image; logs go out immediately (no buffering in containers)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    CACHE_DIR=/app/cache

WORKDIR /app

# Never run as root inside the container
RUN useradd --create-home --uid 10001 tropa

COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels

# Code last: changing a .py file does not invalidate the dependency layers above
COPY app ./app
COPY web ./web
COPY seed ./seed

# File cache folder (used only when Redis is not configured) must be writable
RUN mkdir -p /app/cache && chown tropa:tropa /app/cache
USER tropa

EXPOSE 8000

# Docker marks the container "unhealthy" if /health stops answering.
# Python instead of curl: the slim image has no curl, and adding it costs ~10 MB.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/health', timeout=4)"

# sh -c so that ${PORT} is expanded (Render and Kubernetes may set another port);
# exec so that uvicorn becomes PID 1 and receives stop signals directly.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
