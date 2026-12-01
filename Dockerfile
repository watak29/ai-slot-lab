FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    AI_SLOT_LAB_DB=/data/ai_slot_lab.sqlite3

RUN apt-get update \
    && apt-get install -y --no-install-recommends bash \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-mcp.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt -r requirements-mcp.txt

COPY . .
RUN chmod 0755 /app/start.sh && mkdir -p /data

EXPOSE 8000 8501

CMD ["/app/start.sh"]
