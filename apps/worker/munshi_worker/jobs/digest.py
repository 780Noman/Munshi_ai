"""Owner daily digest (D4) — fires when local (Asia/Karachi) hour matches
DIGEST_HOUR_LOCAL. The cron gate runs hourly; this checks the local hour."""

from munshi_api import db
from munshi_api.agent.digest import send_daily_digest
from munshi_shared import get_settings
from munshi_shared.timeutil import KARACHI, utcnow


async def send_digests(ctx: dict) -> int:
    now_local = utcnow().astimezone(KARACHI)
    if now_local.hour != get_settings().digest_hour_local:
        return 0
    businesses = await db.fetch(
        "select * from businesses where status = 'active'"
    )
    count = 0
    for biz in businesses:
        await send_daily_digest(dict(biz))
        count += 1
    return count
