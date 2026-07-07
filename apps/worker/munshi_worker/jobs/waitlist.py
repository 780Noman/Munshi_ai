"""Waitlist auto-fill (D6): 'a 5pm slot just opened, want it?' — first-accept
wins via hold semantics: the offer IS a hold with a short TTL; accepting is
just hold_confirm, so the DB EXCLUDE constraint arbitrates races."""

import logging
from datetime import timedelta

from munshi_api import db
from munshi_api.booking import service as booking_service
from munshi_api.wa.client import buttons_payload, send_guarded
from munshi_shared.i18n import t
from munshi_shared.timeutil import fmt_local, fmt_local_time, utcnow

log = logging.getLogger(__name__)

OFFER_TTL_MINUTES = 15


async def offer_freed_slot(freed_booking: dict) -> bool:
    """A slot was freed (cancel / no-show / expired hold). Offer it to the first
    matching waitlist candidate."""
    candidate = await db.fetchrow(
        """select w.*, c.wa_phone, c.lang_pref from waitlist w
           join customers c on c.id = w.customer_id
           where w.business_id = $1 and w.service_id = $2 and w.status = 'waiting'
             and (w.staff_id is null or w.staff_id = $3)
             and w.window_start <= $4 and w.window_end >= $5
             and not c.opted_out
           order by w.created_at limit 1""",
        freed_booking["business_id"], freed_booking["service_id"],
        freed_booking["staff_id"], freed_booking["starts_at"], freed_booking["ends_at"],
    )
    if candidate is None:
        return False

    business = await db.fetchrow("select * from businesses where id = $1",
                                 freed_booking["business_id"])
    business = dict(business)
    try:
        hold = await booking_service.create_hold(
            business, str(candidate["customer_id"]), str(freed_booking["service_id"]),
            str(freed_booking["staff_id"]), freed_booking["starts_at"], source="bot",
        )
    except booking_service.SlotTakenError:
        return False

    offer_expires = utcnow() + timedelta(minutes=OFFER_TTL_MINUTES)
    await db.execute(
        """update waitlist set status = 'offered', offered_booking_id = $2,
                               offer_expires_at = $3
           where id = $1""",
        candidate["id"], hold["id"], offer_expires,
    )
    await db.execute(
        "update bookings set hold_expires_at = $2 where id = $1", hold["id"], offer_expires
    )

    conv = await db.fetchrow(
        "select id from conversations where business_id = $1 and customer_id = $2",
        business["id"], candidate["customer_id"],
    )
    if conv is None:
        return True
    service = await db.fetchrow("select * from services where id = $1",
                                freed_booking["service_id"])
    lang = candidate["lang_pref"] or business.get("default_lang", "en")
    body = t("waitlist_offer", lang,
             time=fmt_local_time(freed_booking["starts_at"]),
             service=service["name_en"],
             day=fmt_local(freed_booking["starts_at"]).split(",")[0],
             minutes=OFFER_TTL_MINUTES)
    await send_guarded(
        business=business, conversation_id=str(conv["id"]),
        to_phone=candidate["wa_phone"], intent="waitlist_offer",
        freeform=buttons_payload(candidate["wa_phone"], body, [
            (f"hold_confirm:{hold['id']}", "YES ✅"),
            (f"cancel:{hold['id']}", "No"),
        ]),
        body_for_log=body,
    )
    log.info("waitlist offer sent: booking %s -> customer %s", hold["id"],
             candidate["customer_id"])
    return True
