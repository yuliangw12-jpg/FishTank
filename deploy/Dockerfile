# CyberPond Cloud Relay Server Dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CYBERPOND_HOST=0.0.0.0 \
    CYBERPOND_PORT=8765 \
    CYBERPOND_DB_PATH=/app/data/cyberpond.db

WORKDIR /app

# Install uv for fast reproducible dependency installation from pyproject.toml
RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md ./

# Install runtime dependencies defined in pyproject.toml into system environment
RUN uv pip install --system --no-cache -r pyproject.toml

COPY server ./server

RUN mkdir -p /app/data

EXPOSE 8765

VOLUME ["/app/data"]

CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8765"]
