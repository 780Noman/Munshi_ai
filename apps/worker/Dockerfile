# Build from monorepo root: docker build -f apps/worker/Dockerfile .
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

COPY packages/shared /app/packages/shared
COPY apps/api /app/apps/api
COPY apps/worker /app/apps/worker
RUN pip install /app/packages/shared /app/apps/api /app/apps/worker

CMD ["arq", "munshi_worker.main.WorkerSettings"]
