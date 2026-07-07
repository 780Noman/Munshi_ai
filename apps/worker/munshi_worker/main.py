"""arq worker (PLAN §4): reminder ladder ▪ hold expiry ▪ waitlist auto-fill ▪
post-visit review/rebook ▪ owner daily digest ▪ template-status sync ▪
rate-card sync ▪ nightly backup ▪ PII redaction. No cron-in-webserver hacks."""

import logging

import sentry_sdk
from arq import cron
from arq.connections import RedisSettings

from munshi_api import db
from munshi_api.redis_client import get_redis
from munshi_shared import get_settings
from munshi_worker.jobs.backup import backup_database
from munshi_worker.jobs.digest import send_digests
from munshi_worker.jobs.holds import expire_holds, expire_waitlist_offers
from munshi_worker.jobs.rates import sync_rate_card, sync_template_statuses
from munshi_worker.jobs.reminders import run_reminder_ladder
from munshi_worker.jobs.retention import (
    mark_completed_and_ask_reviews,
    redact_old_messages,
    send_rebook_nudges,
)

settings = get_settings()
logging.basicConfig(level=settings.log_level)
if settings.sentry_dsn:
    sentry_sdk.init(dsn=settings.sentry_dsn)


async def heartbeat(ctx: dict) -> None:
    await get_redis().set("munshi:worker:heartbeat", "ok", ex=300)


async def startup(ctx: dict) -> None:
    await db.get_pool()


async def shutdown(ctx: dict) -> None:
    await db.close_pool()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    on_startup = startup
    on_shutdown = shutdown
    functions = [
        expire_holds, expire_waitlist_offers, run_reminder_ladder,
        send_digests, mark_completed_and_ask_reviews, send_rebook_nudges,
        sync_rate_card, sync_template_statuses, backup_database,
        redact_old_messages, heartbeat,
    ]
    cron_jobs = [
        cron(heartbeat, minute=set(range(0, 60, 2))),
        cron(expire_holds, minute=set(range(60))),               # every minute
        cron(expire_waitlist_offers, minute=set(range(60))),
        cron(run_reminder_ladder, minute=set(range(0, 60, 5))),  # every 5 min
        cron(mark_completed_and_ask_reviews, minute=set(range(0, 60, 15))),
        cron(send_digests, minute={0}),                          # hourly gate; sends at local 8pm
        cron(send_rebook_nudges, hour={6}, minute={0}),          # 11:00 PKT
        cron(sync_template_statuses, hour={3}, minute={0}),
        cron(sync_rate_card, hour={2}, minute={30}),
        cron(backup_database, hour={22}, minute={0}),            # 03:00 PKT nightly
        cron(redact_old_messages, hour={1}, minute={0}),
    ]
