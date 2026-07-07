"""Munshi AI — FastAPI entrypoint."""

import logging
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import FastAPI

from munshi_api import db
from munshi_api.redis_client import close_redis, get_redis
from munshi_api.routers import admin
from munshi_api.webhooks import whatsapp
from munshi_shared import get_settings

settings = get_settings()
logging.basicConfig(level=settings.log_level)

if settings.sentry_dsn:
    sentry_sdk.init(dsn=settings.sentry_dsn, traces_sample_rate=0.1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.get_pool()
    yield
    await db.close_pool()
    await close_redis()


app = FastAPI(title=settings.brand_name, lifespan=lifespan)
app.include_router(whatsapp.router, tags=["webhooks"])
app.include_router(admin.router, prefix="/api/v1", tags=["admin"])


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True}


@app.get("/readyz")
async def readyz() -> dict:
    await db.fetchval("select 1")
    await get_redis().ping()
    return {"ok": True, "db": True, "redis": True}
