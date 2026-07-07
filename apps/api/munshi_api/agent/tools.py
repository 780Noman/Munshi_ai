"""Agent tools (PLAN §4/§6). The ONLY paths by which the agent touches reality.

Every arg is validated; slots are re-checked against availability before any
hold (anti-invention guard); phones/ids come from the session, never parsed
out of customer text.
"""

from datetime import date, datetime, timedelta

from pydantic import BaseModel, field_validator

from munshi_api import db
from munshi_api.booking import service as booking_service
from munshi_api.booking.availability import get_availability
from munshi_api.payments.base import DepositRequest
from munshi_api.payments.registry import get_provider, manual_provider
from munshi_shared.timeutil import KARACHI, utcnow


class ToolError(Exception):
    pass


async def get_services(business: dict) -> list[dict]:
    rows = await db.fetch(
        """select id, name_en, name_ur, duration_min, price_paisa, deposit_paisa
           from services where business_id = $1 and active order by name_en""",
        business["id"],
    )
    return [dict(r) for r in rows]


async def get_staff(business: dict, service_id: str | None = None) -> list[dict]:
    rows = await db.fetch(
        """select id, name, title from staff
           where business_id = $1 and active
             and ($2::uuid is null or $2 = any(services))
           order by name""",
        business["id"], service_id,
    )
    return [dict(r) for r in rows]


async def get_availability_tool(business: dict, service_id: str, day: date,
                                staff_id: str | None = None) -> list[dict]:
    return await get_availability(business, service_id, day, staff_id)


class HoldArgs(BaseModel):
    service_id: str
    staff_id: str
    starts_at: datetime

    @field_validator("starts_at")
    @classmethod
    def must_be_future(cls, v: datetime) -> datetime:
        if v <= utcnow():
            raise ValueError("slot in the past")
        return v


async def create_hold(business: dict, customer_id: str, args: HoldArgs) -> dict:
    # Anti-invention: the slot must exist in availability RIGHT NOW.
    day = args.starts_at.astimezone(KARACHI).date()
    slot = await booking_service.find_slot(
        business, args.service_id, day, args.starts_at, args.staff_id
    )
    if slot is None:
        raise ToolError("slot_not_available")
    try:
        return await booking_service.create_hold(
            business, customer_id, args.service_id, args.staff_id, args.starts_at
        )
    except booking_service.SlotTakenError:
        raise ToolError("slot_taken") from None


async def confirm_booking(business: dict, booking_id: str) -> dict:
    return await booking_service.confirm_booking(business, booking_id)


async def cancel_booking(business: dict, booking_id: str) -> dict:
    return await booking_service.cancel_booking(business["id"], booking_id)


async def reschedule_booking(business: dict, booking_id: str, starts_at: datetime) -> dict:
    booking = await db.fetchrow(
        "select service_id, staff_id from bookings where id = $1 and business_id = $2",
        booking_id, business["id"],
    )
    if booking is None:
        raise ToolError("booking_not_found")
    day = starts_at.astimezone(KARACHI).date()
    slot = await booking_service.find_slot(
        business, str(booking["service_id"]), day, starts_at, str(booking["staff_id"])
    )
    if slot is None:
        raise ToolError("slot_not_available")
    try:
        return await booking_service.reschedule_booking(business, booking_id, starts_at)
    except booking_service.SlotTakenError:
        raise ToolError("slot_taken") from None


async def get_my_bookings(business: dict, customer_id: str) -> list[dict]:
    return await booking_service.upcoming_for_customer(business["id"], customer_id)


async def request_deposit(business: dict, booking: dict) -> dict:
    service = await db.fetchrow("select * from services where id = $1", booking["service_id"])
    customer = await db.fetchrow("select * from customers where id = $1", booking["customer_id"])
    provider = get_provider()
    instructions = await provider.request_deposit(DepositRequest(
        booking_id=str(booking["id"]), business_id=business["id"],
        customer_phone=customer["wa_phone"], amount_paisa=service["deposit_paisa"],
    ))
    return instructions.__dict__


async def claim_deposit(business: dict, booking_id: str, txn_ref: str) -> None:
    await manual_provider().claim(business["id"], booking_id, txn_ref)


async def add_to_waitlist(business: dict, customer_id: str, service_id: str,
                          day: date) -> dict:
    from datetime import time

    window_start = datetime.combine(day, time(0, 0), tzinfo=KARACHI)
    window_end = window_start + timedelta(days=1)
    row = await db.fetchrow(
        """insert into waitlist (business_id, customer_id, service_id, window_start, window_end)
           values ($1,$2,$3,$4,$5) returning *""",
        business["id"], customer_id, service_id, window_start, window_end,
    )
    return dict(row)


async def escalate_to_human(business: dict, conversation_id: str, reason: str) -> None:
    await db.execute(
        "update conversations set needs_human = true, updated_at = now() where id = $1",
        conversation_id,
    )
    await db.execute(
        "insert into events (business_id, type, payload) values ($1,'agent.escalated',$2)",
        business["id"], {"conversation_id": conversation_id, "reason": reason},
    )
    # Owner notification rides the owner's own thread via the worker digest and
    # an immediate ping if the owner has an open window.
    from munshi_api.agent.owner import notify_owner
    await notify_owner(business, f"🙋 Customer needs a human ({reason}). "
                                 f"Check conversation in dashboard or reply to them directly.")
