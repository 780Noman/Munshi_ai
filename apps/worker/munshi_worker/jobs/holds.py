"""Hold expiry (Phase 2) + waitlist offer expiry. Freed slots trigger
waitlist auto-fill (D6)."""

import logging

from munshi_api import db
from munshi_worker.jobs.waitlist import offer_freed_slot

log = logging.getLogger(__name__)


async def expire_holds(ctx: dict) -> int:
    rows = await db.fetch(
        """update bookings set status = 'cancelled'
           where status = 'hold' and hold_expires_at < now()
           returning id, business_id, service_id, staff_id, starts_at, ends_at""",
    )
    for r in rows:
        await db.execute(
            "insert into events (business_id, type, payload) values ($1,'hold.expired',$2)",
            r["business_id"], {"booking_id": str(r["id"])},
        )
        await offer_freed_slot(dict(r))
    if rows:
        log.info("expired %d holds", len(rows))
    return len(rows)


async def expire_waitlist_offers(ctx: dict) -> int:
    rows = await db.fetch(
        """update waitlist set status = 'expired'
           where status = 'offered' and offer_expires_at < now()
           returning id, offered_booking_id""",
    )
    for r in rows:
        if r["offered_booking_id"]:
            # release the offer-hold so the next candidate (or walk-in) can take it
            freed = await db.fetchrow(
                """update bookings set status = 'cancelled'
                   where id = $1 and status = 'hold'
                   returning id, business_id, service_id, staff_id, starts_at, ends_at""",
                r["offered_booking_id"],
            )
            if freed:
                await offer_freed_slot(dict(freed))
    return len(rows)
