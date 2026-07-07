"""Rate-card sync (F6) + template status sync (F7).

Rates: Meta publishes per-country rate cards; PK rates must be read from the
live card, never hardcoded [VERIFY V2]. Until a machine-readable source is
confirmed, this job alerts ops if only placeholder rates exist — it does NOT
invent numbers.
"""

import logging

import httpx

from munshi_api import db
from munshi_shared import get_settings

log = logging.getLogger(__name__)


async def sync_rate_card(ctx: dict) -> dict:
    placeholder_count = await db.fetchval(
        "select count(*) from platform_rates where country = 'PK' and is_placeholder"
    )
    real_count = await db.fetchval(
        "select count(*) from platform_rates where country = 'PK' and not is_placeholder"
    )
    if real_count == 0:
        log.warning(
            "platform_rates for PK are ALL placeholders (%d rows). Load the live Meta "
            "rate card (docs/VERIFIED.md V2) before quoting 'fees saved' to customers.",
            placeholder_count,
        )
    return {"placeholders": int(placeholder_count), "real": int(real_count)}


async def sync_template_statuses(ctx: dict) -> int:
    """Pull template approval statuses from Meta for every WABA (F7)."""
    s = get_settings()
    businesses = await db.fetch(
        "select id, waba_id from businesses where waba_id is not null"
    )
    updated = 0
    async with httpx.AsyncClient(timeout=20) as client:
        for biz in businesses:
            url = (f"{s.wa_api_base}/{s.meta_graph_version}/{biz['waba_id']}"
                   f"/message_templates?fields=name,status,category&limit=100")
            try:
                resp = await client.get(
                    url, headers={"Authorization": f"Bearer {s.meta_access_token}"}
                )
                data = resp.json()
            except Exception:
                log.exception("template sync failed for waba %s", biz["waba_id"])
                continue
            for tpl in data.get("data", []):
                status_map = {"APPROVED": "approved", "PENDING": "pending",
                              "REJECTED": "rejected"}
                meta_status = status_map.get(tpl.get("status", ""), "pending")
                result = await db.execute(
                    """update templates set meta_status = $3::template_status_t,
                                            synced_at = now()
                       where business_id = $1 and meta_template_name = $2""",
                    biz["id"], tpl.get("name"), meta_status,
                )
                if result.endswith("1"):
                    updated += 1
    return updated
