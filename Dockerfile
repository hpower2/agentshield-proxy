FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AGENTSHIELD_HOST=0.0.0.0 \
    AGENTSHIELD_PORT=8787 \
    AGENTSHIELD_DB_PATH=/data/agentshield.db

WORKDIR /app

COPY agentshield ./agentshield
COPY run.py ./run.py

RUN mkdir -p /data && useradd -m -u 10001 agentshield && chown -R agentshield:agentshield /app /data
USER agentshield

EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/healthz', timeout=3)" || exit 1

CMD ["python3", "-u", "run.py"]
