# swapback proxy image. Config and known-values are mounted at runtime, never baked in.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml README.md LICENSE THIRD_PARTY_NOTICES.md MANIFEST.in ./
COPY swapback ./swapback
RUN pip install --no-cache-dir . \
 && useradd --create-home --uid 10001 swapback \
 && mkdir -p /data /config \
 && chown -R swapback:swapback /data /config

USER swapback
VOLUME ["/data", "/config"]
# Inside a container the proxy must listen on all interfaces to be reachable;
# publish it on loopback only (see docker-compose.yml). allow_remote is
# required by swapback for any non-loopback listen address.
ENV SWAPBACK_CONFIG=/config/swapback.yaml
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8787/scrubber/health', timeout=4).status == 200 else 1)"
ENTRYPOINT ["swapback-proxy"]
