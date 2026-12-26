FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin amap
WORKDIR /app
COPY services/common /app/services/common
COPY agents/gateway/simulator /app/agents/gateway/simulator
RUN chown -R amap:amap /app
USER amap
EXPOSE 8012
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8012/healthz', timeout=2)"
CMD ["python", "/app/agents/gateway/simulator/main.py"]
