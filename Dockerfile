# Container image for the discordmt relay (server.py).
# Debian slim instead of Alpine: aiohttp and its dependencies ship prebuilt
# glibc wheels for amd64 and arm64, so nothing has to be compiled.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    RELAY_HOST=0.0.0.0 \
    RELAY_IN_CONTAINER=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin relay

COPY server.py .

USER relay

EXPOSE 8080

# No curl in the image: check /healthz with Python's standard library
# (an HTTP error such as 503 raises an exception, i.e. exit code 1)
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('RELAY_PORT', '8080'), timeout=4)"]

ENTRYPOINT ["python", "/app/server.py"]
