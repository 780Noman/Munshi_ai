"""Booking lifecycle: hold → confirm / pending_deposit → confirmed;
reschedule, cancel, complete, no-show. Bookings are created ONLY here —
the LLM never writes bookings directly (PLAN §6 hard rules).

Double-booking is prevented by the DB EXCLUDE constraint `no_double_book`;
a losing concurrent hold raises asyncpg.ExclusionViolationError which we map
to SlotTakenError.
"""

from datetime import date, datetime, timedelta

import asyncpg

from munshi_api import db
from munshi_api.booking.availability import get_availability
from munshi_shared import get_settings
from munshi_shared.timeutil import utcnow


class SlotTakenError(Exception):
    """The requested slot was taken between offer and hold (lost the race)."""


class BookingNotFoundError(Exception):
    pass


async def create_hold(
    business: dict, customer_id: str, service_id: str, staff_id: str,
    starts_at: datetime, *, source: str = "bot",
) -> dict:
    service = await db.fetchrow(
        "select * from services where id = $1 and business_id = $2 and active",
        service_id, business["id"],
    )
    if service is None:
        raise BookingNotFoundError("service not found")
    ends_at = starts_at + timedelta(minutes=service["duration_min"])
    hold_expires = utcnow() + timedelta(minutes=get_settings().hold_ttl_minutes)
    try:
        row = await db.fetchrow(
            """insert into bookings (business_id, customer_id, service_id, staff_id,
                                     starts_at, ends_at, status, hold_expires_at, source)
               values ($1,$2,$3,$4,$5,$6,'hold',$7,$8)
               returning *""",
            business["id"], customer_id, service_id, staff_id,
            starts_at, ends_at, hold_expires, source,
        )
    except asyncpg.ExclusionViolationError as exc:
        raise SlotTakenError(str(starts_at)) from exc
    await _audit(business["id"], "booking.hold", {"booking_id": str(row["id"])})
    return dict(row)


async def confirm_booking(business: dict, booking_id: str) -> dict:
    """Confirm a hold. If the service requires a deposit, move to pending_deposit
    instead; the payments flow verifies and finalizes."""
    booking = await db.fetchrow(
        """select b.*, s.deposit_paisa from bookings b
           join services s on s.id = b.service_id
           where b.id = $1 and b.business_id = $2""",
        booking_id, business["id"],
    )
    if booking is None:
        raise BookingNotFoundError(booking_id)
    if booking["status"] not in ("hold", "pending_deposit"):
        return dict(booking)

    needs_deposit = booking["deposit_paisa"] > 0 and booking["deposit_state"] != "verified"
    new_status = "pending_deposit" if needs_deposit else "confirmed"
    row = await db.fetchrow(
        """update bookings
           set status = $3::booking_status_t,
               hold_expires_at = case when $3 = 'confirmed' then null
                                      else greatest(hold_expires_at, now() + interval '30 minutes') end,
               deposit_state = case when $3 = 'pending_deposit' and deposit_state = 'none'
                                    then 'requested'::deposit_state_t else deposit_state end
           where id = $1 and business_id = $2
           returning *""",
        booking_id, business["id"], new_status,
    )
    await _audit(business["id"], f"booking.{new_status}", {"booking_id": booking_id})
    return dict(row)


async def finalize_after_deposit(business_id: str, booking_id: str) -> dict:
    row = await db.fetchrow(
        """update bookings
           set status = 'confirmed', hold_expires_at = null, deposit_state = 'verified'
           where id = $1 and business_id = $2 and status in ('pending_deposit','hold')
           returning *""",
        booking_id, business_id,
    )
    if row is None:
        raise BookingNotFoundError(booking_id)
    await _audit(business_id, "booking.confirmed_after_deposit", {"booking_id": booking_id})
    return dict(row)


async def reschedule_booking(business: dict, booking_id: str,
                             new_starts_at: datetime) -> dict:
    booking = await db.fetchrow(
        """select b.*, s.duration_min from bookings b
           join services s on s.id = b.service_id
           where b.id = $1 and b.business_id = $2
             and b.status in ('hold','pending_deposit','confirmed')""",
        booking_id, business["id"],
    )
    if booking is None:
        raise BookingNotFoundError(booking_id)
    new_ends = new_starts_at + timedelta(minutes=booking["duration_min"])
    try:
        row = await db.fetchrow(
            """update bookings
               set starts_at = $3, ends_at = $4, reminder_stage = 0,
                   confirmed_by_customer = false
               where id = $1 and business_id = $2
               returning *""",
            booking_id, business["id"], new_starts_at, new_ends,
        )
    except asyncpg.ExclusionViolationError as exc:
        raise SlotTakenError(str(new_starts_at)) from exc
    await _audit(business["id"], "booking.rescheduled", {"booking_id": booking_id})
    return dict(row)


async def cancel_booking(business_id: str, booking_id: str, *, by: str = "bot") -> dict:
    row = await db.fetchrow(
        """update bookings set status = 'cancelled'
           where id = $1 and business_id = $2
             and status in ('hold','pending_deposit','confirmed')
           returning *""",
        booking_id, business_id,
    )
    if row is None:
        raise BookingNotFoundError(booking_id)
    await _audit(business_id, "booking.cancelled", {"booking_id": booking_id, "by": by})
    return dict(row)


async def mark_customer_confirmed(business_id: str, booking_id: str) -> None:
    await db.execute(
        """update bookings set confirmed_by_customer = true
           where id = $1 and business_id = $2""",
        booking_id, business_id,
    )


async def upcoming_for_customer(business_id: str, customer_id: str) -> list[dict]:
    rows = await db.fetch(
        """select b.*, s.name_en as service_name, st.name as staff_name
           from bookings b
           join services s on s.id = b.service_id
           join staff st on st.id = b.staff_id
           where b.business_id = $1 and b.customer_id = $2
             and b.status in ('pending_deposit','confirmed','hold')
             and b.starts_at > now()
           order by b.starts_at""",
        business_id, customer_id,
    )
    return [dict(r) for r in rows]


async def bookings_for_day(business_id: str, day: date) -> list[dict]:
    rows = await db.fetch(
        """select b.*, s.name_en as service_name, st.name as staff_name,
                  c.name as customer_name, c.wa_phone as customer_phone
           from bookings b
           join services s on s.id = b.service_id
           join staff st on st.id = b.staff_id
           join customers c on c.id = b.customer_id
           where b.business_id = $1
             and (b.starts_at at time zone 'Asia/Karachi')::date = $2
             and b.status in ('pending_deposit','confirmed','hold','completed','no_show')
           order by b.starts_at""",
        business_id, day,
    )
    return [dict(r) for r in rows]


async def find_slot(business: dict, service_id: str, day: date,
                    starts_at: datetime, staff_id: str | None = None) -> dict | None:
    """Validate that a proposed start time is a genuinely offered slot (anti-
    invention guard: agent tool args are re-checked against availability)."""
    for slot in await get_availability(business, service_id, day, staff_id):
        if slot["start"] == starts_at:
            return slot
    return None


async def _audit(business_id: str, event_type: str, payload: dict) -> None:
    await db.execute(
        "insert into events (business_id, type, payload) values ($1,$2,$3)",
        business_id, event_type, payload,
    )
