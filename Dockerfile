# syntax=docker/dockerfile:1.4
# Bookworm ships the PostgreSQL 15 client, which must match the server in
# docker-compose.yml: change both together, or `stk backup restore` fails.
FROM python:3.12-slim-bookworm AS builder

WORKDIR /app

# Install build deps + uv in one layer (git, for dependencies pinned to a commit)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential python3-dev git \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

# Install dependencies
COPY pyproject.toml uv.lock ./
RUN uv sync --extra full --frozen --no-dev --no-install-project

# Runtime
FROM python:3.12-slim-bookworm

WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install runtime deps and create user
RUN apt-get update && apt-get install -y --no-install-recommends curl libexpat1 fonts-dejavu-core postgresql-client \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 stk

# Copy venv and app
COPY --from=builder --chown=stk:stk /app/.venv ./.venv
COPY --chown=stk:stk . .

# Create the dirs that hold archived invoice PDFs and uploaded logos, owned by the
# app user so named volumes mounted there inherit the ownership
RUN mkdir -p /app/instance /app/ziglag/static/uploads \
    && chown stk:stk /app/instance /app/ziglag/static/uploads

USER stk

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:5000/health || exit 1

CMD ["uvicorn", "ziglag.app:app", "--host", "0.0.0.0", "--port", "5000"]
