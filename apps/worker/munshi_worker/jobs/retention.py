"""Retention engine (D7): post-visit review flow (T+3h), rebooking nudges per
service cadence, opt-out honored globally, and the 180-day PII redaction job."""

import logging

from munshi_api import db
from munshi_api.wa.client import buttons_payload, send_guarded
from munshi_shared.i18n import t

log = logging.getLogger(__name__)


async def mark_completed_and_ask_reviews(ctx: dict) -> dict:
    """Confirmed bookings whose end time passed → completed; T+3h → review ask
    with rating buttons (D7). Rating replies are handled in the flow via the
    rate:<n>:<booking_id> button ids."""
    await db.execute(
        """update bookings set status = 'completed'
           where status = 'confirmed' and ends_at < now()""",
    )
    due = await db.fetch(
        """select b.id, b.business_id, b.customer_id, c.wa_phone, c.lang_pref, c.opted_out,
                  s.name_en as service_name, biz.name as business_name, biz.default_lang,
                  conv.id as conversation_id
           from bookings b
           join customers c on c.id = b.customer_id
           join services s on s.id = b.service_id
           join businesses biz on biz.id = b.business_id
           left join conversations conv on conv.business_id = b.business_id
                                       and conv.customer_id = b.customer_id
           where b.status = 'completed'
             and b.ends_at < now() - interval '3 hours'
             and b.ends_at > now() - interval '24 hours'
             and not exists (select 1 from events e
                             where e.type = 'review.asked'
                               and e.payload->>'booking_id' = b.id::text)""",
    )
    asked = 0
    for b in due:
        if b["opted_out"] or not b["conversation_id"]:
            continue
        business = dict(await db.fetchrow("select * from businesses where id = $1",
                                          b["business_id"]))
        lang = b["lang_pref"] or b["default_lang"] or "en"
        body = t("review_ask", lang, service=b["service_name"],
                 business=b["business_name"])
        await send_guarded(
            business=business, conversation_id=str(b["conversation_id"]),
            to_phone=b["wa_phone"], intent="review_ask",
            freeform=buttons_payload(b["wa_phone"], body, [
                (f"rate:5:{b['id']}", "⭐⭐⭐⭐⭐"),
                (f"rate:4:{b['id']}", "⭐⭐⭐⭐"),
                (f"rate:3:{b['id']}", "⭐⭐⭐ or less"),
            ]),
            body_for_log=body,
        )
        await db.execute(
            "insert into events (business_id, type, payload) values ($1,'review.asked',$2)",
            b["business_id"], {"booking_id": str(b["id"])},
        )
        asked += 1
    return {"review_asks": asked}


async def send_rebook_nudges(ctx: dict) -> int:
    """Per-service cadence (services.rebook_after_days): customers whose last
    completed visit is due — one nudge, opt-out honored, never repeated within
    the cadence window."""
    due = await db.fetch(
        """select distinct on (b.customer_id, b.service_id)
                  b.id, b.business_id, b.customer_id, b.service_id,
                  c.wa_phone, c.lang_pref, c.opted_out,
                  s.name_en as service_name, s.rebook_after_days,
                  biz.name as business_name, biz.default_lang,
                  conv.id as conversation_id
           from bookings b
           join customers c on c.id = b.customer_id
           join services s on s.id = b.service_id
           join businesses biz on biz.id = b.business_id
           left join conversations conv on conv.business_id = b.business_id
                                       and conv.customer_id = b.customer_id
           where b.status = 'completed'
             and s.rebook_after_days is not null
             and b.ends_at < now() - (s.rebook_after_days || ' days')::interval
             and b.ends_at > now() - (s.rebook_after_days * 2 || ' days')::interval
             and not c.opted_out
             and not exists (select 1 from bookings b2
                             where b2.customer_id = b.customer_id
                               and b2.service_id = b.service_id
                               and b2.starts_at > b.ends_at
                               and b2.status in ('confirmed','pending_deposit','completed','hold'))
             and not exists (select 1 from events e
                             where e.type = 'rebook.nudged'
                               and e.payload->>'booking_id' = b.id::text)
           order by b.customer_id, b.service_id, b.ends_at desc""",
    )
    sent = 0
    for b in due:
        if not b["conversation_id"]:
            continue
        business = dict(await db.fetchrow("select * from businesses where id = $1",
                                          b["business_id"]))
        lang = b["lang_pref"] or b["default_lang"] or "en"
        body = t("rebook_nudge", lang, service=b["service_name"],
                 business=b["business_name"])
        await send_guarded(
            business=business, conversation_id=str(b["conversation_id"]),
            to_phone=b["wa_phone"], intent="rebook_nudge",
            template_variables=[b["service_name"], b["business_name"]],
            body_for_log=body,
        )
        await db.execute(
            "insert into events (business_id, type, payload) values ($1,'rebook.nudged',$2)",
            b["business_id"], {"booking_id": str(b["id"])},
        )
        sent += 1
    return sent


async def redact_old_messages(ctx: dict) -> int:
    n = await db.fetchval("select redact_old_messages()")
    if n:
        log.info("redacted %d old message bodies", n)
    return int(n or 0)
