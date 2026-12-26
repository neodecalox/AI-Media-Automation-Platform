FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin amap
WORKDIR /app
COPY services/common /app/services/common
COPY services/worker-cpu /app/services/worker-cpu
RUN chown -R amap:amap /app
USER amap
EXPOSE 8011
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8011/healthz', timeout=2)"
CMD ["python", "/app/services/worker-cpu/main.py"]
