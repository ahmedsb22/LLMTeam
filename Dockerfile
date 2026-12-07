# syntax=docker/dockerfile:1
#
# Build:
#   docker build -t llmteam:1.0.0 .
#   docker build -t llmteam:1.0.0 --build-arg WITH_BROWSER=true .   # includes Chromium
#
# Run:
#   docker run --rm -p 8000:8000 --env-file .env llmteam:1.0.0

FROM python:3.12-slim AS base

ARG WITH_BROWSER=false

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    LLMTEAM_BASE_DIR=/app \
    PLAYWRIGHT_BROWSERS_PATH=/app/.playwright-browsers

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Dependency layer: only reinstalls when packaging metadata changes.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --upgrade pip && pip install .

RUN if [ "$WITH_BROWSER" = "true" ]; then \
        pip install "playwright>=1.44,<2" \
        && playwright install --with-deps chromium; \
    fi

COPY documentation ./documentation
COPY knowledge ./knowledge

# Runtime directories, owned by an unprivileged user.
RUN useradd --create-home --uid 10001 llmteam \
    && mkdir -p /app/workspace /app/runs /app/artifacts /app/knowledge \
    && chown -R llmteam:llmteam /app

USER llmteam

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1

CMD ["llmteam", "serve", "--host", "0.0.0.0", "--port", "8000"]
