# Build from monorepo root: docker build -f apps/api/Dockerfile .
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

COPY packages/shared /app/packages/shared
COPY apps/api /app/apps/api
RUN pip install /app/packages/shared /app/apps/api

EXPOSE 8000
CMD ["uvicorn", "munshi_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
