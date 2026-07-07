"""No-show killer reminder ladder (D6), riding the cost guard (D3):

  stage 0 → T-48h: utility template reminder ('reply 1 to confirm / 2 to reschedule')
  stage 1 → T-3h:  nudge — free-form if the customer's window is open, else utility
  stage 2 → T-2h:  still unconfirmed → owner alert + auto-release + waitlist fill
"""

import logging
from datetime import timedelta

from munshi_api import db
from munshi_api.agent.owner import notify_owner
from munshi_api.booking import service as booking_service
from munshi_api.wa.client import buttons_payload, send_guarded
from munshi_shared import get_settings
from munshi_shared.i18n import t
from munshi_shared.timeutil import fmt_local, fmt_local_time, utcnow
from munshi_worker.jobs.waitlist import offer_freed_slot

log = logging.getLogger(__name__)


async def _due(stage: int, hours_before: float) -> list[dict]:
    rows = await db.fetch(
        """select b.*, c.wa_phone, c.lang_pref, c.opted_out,
                  s.name_en as service_name, biz.name as business_name,
                  biz.default_lang, conv.id as conversation_id
           from bookings b
           join customers c on c.id = b.customer_id
           join services s on s.id = b.service_id
           join businesses biz on biz.id = b.business_id
           left join conversations conv on conv.business_id = b.business_id
                                       and conv.customer_id = b.customer_id
           where b.status in ('confirmed','pending_deposit')
             and b.reminder_stage = $1
             and b.starts_at > now()
             and b.starts_at <= now() + ($2 || ' hours')::interval""",
        stage, str(hours_before),
    )
    return [dict(r) for r in rows]


async def _send_reminder(b: dict, key: str) -> None:
    if b["opted_out"] or not b["conversation_id"]:
        return
    business = dict(await db.fetchrow("select * from businesses where id = $1",
                                      b["business_id"]))
    lang = b["lang_pref"] or b["default_lang"] or "en"
    body = t(key, lang, service=b["service_name"], business=b["business_name"],
             when=fmt_local(b["starts_at"]), time=fmt_local_time(b["starts_at"]))
    await send_guarded(
        business=business, conversation_id=str(b["conversation_id"]),
        to_phone=b["wa_phone"], intent="reminder",
        freeform=buttons_payload(b["wa_phone"], body, [
            ("1", t("btn_confirm", lang)),
            ("2", t("btn_reschedule", lang)),
        ]),
        template_variables=[b["service_name"], b["business_name"],
                            fmt_local(b["starts_at"])],
        body_for_log=body,
    )


async def run_reminder_ladder(ctx: dict) -> dict:
    s = get_settings()
    ladder = s.ladder_hours  # default [48, 3]
    sent = {"stage1": 0, "stage2": 0, "released": 0}

    # stage 0 → 1: the 48h utility reminder
    for b in await _due(stage=0, hours_before=ladder[0]):
        await _send_reminder(b, "reminder_48h")
        await db.execute("update bookings set reminder_stage = 1 where id = $1", b["id"])
        sent["stage1"] += 1

    # stage 1 → 2: the 3h nudge (cost guard makes it free when in-window)
    for b in await _due(stage=1, hours_before=ladder[1]):
        await _send_reminder(b, "reminder_3h")
        await db.execute("update bookings set reminder_stage = 2 where id = $1", b["id"])
        sent["stage2"] += 1

    # stage 2 → 3: T-2h unconfirmed → owner alert + auto-release + waitlist
    release_h = s.auto_release_unconfirmed_hours
    for b in await _due(stage=2, hours_before=release_h):
        if b["confirmed_by_customer"]:
            await db.execute("update bookings set reminder_stage = 3 where id = $1", b["id"])
            continue
        business = dict(await db.fetchrow("select * from businesses where id = $1",
                                          b["business_id"]))
        await notify_owner(
            business,
            f"⚠️ Unconfirmed: {fmt_local_time(b['starts_at'])} {b['service_name']} "
            f"({b['wa_phone']}). Auto-release in progress — slot waitlist par offer hoga.",
        )
        try:
            await booking_service.cancel_booking(str(b["business_id"]), str(b["id"]),
                                                 by="auto_release")
            sent["released"] += 1
            await offer_freed_slot({
                "business_id": b["business_id"], "service_id": b["service_id"],
                "staff_id": b["staff_id"], "starts_at": b["starts_at"],
                "ends_at": b["ends_at"],
            })
        except booking_service.BookingNotFoundError:
            pass
        await db.execute("update bookings set reminder_stage = 3 where id = $1", b["id"])

    if any(sent.values()):
        log.info("reminder ladder: %s", sent)
    return sent
