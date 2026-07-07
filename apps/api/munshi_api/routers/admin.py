"""Admin/ops REST API (Phase 2 CRUD + Phase 6 analytics).

The dashboard's normal data path is Supabase PostgREST under user JWTs (RLS
enforced). This API is the service surface: onboarding automation, booking
engine access for the agent/dashboard, analytics aggregates, deposit verify.

Auth: X-API-Key must equal the service role key (server-to-server only) —
never expose this API directly to browsers.
"""

from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from munshi_api import costguard, db
from munshi_api.booking import service as booking_service
from munshi_api.booking.availability import get_availability
from munshi_api.payments.base import DepositRequest
from munshi_api.payments.registry import get_provider
from munshi_shared import get_settings

router = APIRouter()


async def _auth(x_api_key: str = Header(default="")) -> None:
    expected = get_settings().supabase_service_role_key
    if not expected or x_api_key != expected:
        raise HTTPException(status_code=401, detail="invalid api key")


async def _business(business_id: UUID) -> dict:
    row = await db.fetchrow("select * from businesses where id = $1", business_id)
    if row is None:
        raise HTTPException(status_code=404, detail="business not found")
    return dict(row)


# ── services ─────────────────────────────────────────────────────────────────
class ServiceIn(BaseModel):
    name_en: str
    name_ur: str | None = None
    duration_min: int = Field(gt=0, le=600)
    price_paisa: int = Field(ge=0)
    deposit_paisa: int = Field(default=0, ge=0)
    buffer_min: int = Field(default=0, ge=0, le=120)
    rebook_after_days: int | None = Field(default=None, ge=1, le=365)


@router.get("/businesses/{business_id}/services", dependencies=[Depends(_auth)])
async def list_services(business_id: UUID) -> list[dict]:
    rows = await db.fetch(
        "select * from services where business_id = $1 order by name_en", business_id
    )
    return [dict(r) for r in rows]


@router.post("/businesses/{business_id}/services", dependencies=[Depends(_auth)])
async def create_service(business_id: UUID, body: ServiceIn) -> dict:
    row = await db.fetchrow(
        """insert into services (business_id, name_en, name_ur, duration_min, price_paisa,
                                 deposit_paisa, buffer_min, rebook_after_days)
           values ($1,$2,$3,$4,$5,$6,$7,$8) returning *""",
        business_id, body.name_en, body.name_ur, body.duration_min, body.price_paisa,
        body.deposit_paisa, body.buffer_min, body.rebook_after_days,
    )
    return dict(row)


@router.patch("/businesses/{business_id}/services/{service_id}", dependencies=[Depends(_auth)])
async def update_service(business_id: UUID, service_id: UUID, body: ServiceIn) -> dict:
    row = await db.fetchrow(
        """update services set name_en=$3, name_ur=$4, duration_min=$5, price_paisa=$6,
                               deposit_paisa=$7, buffer_min=$8, rebook_after_days=$9
           where id=$2 and business_id=$1 returning *""",
        business_id, service_id, body.name_en, body.name_ur, body.duration_min,
        body.price_paisa, body.deposit_paisa, body.buffer_min, body.rebook_after_days,
    )
    if row is None:
        raise HTTPException(status_code=404)
    return dict(row)


# ── staff ────────────────────────────────────────────────────────────────────
class StaffIn(BaseModel):
    name: str
    title: str | None = None
    services: list[UUID] = []


class HoursIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_min: int = Field(ge=0, le=1439)
    end_min: int = Field(ge=1, le=1440)


@router.get("/businesses/{business_id}/staff", dependencies=[Depends(_auth)])
async def list_staff(business_id: UUID) -> list[dict]:
    rows = await db.fetch(
        "select * from staff where business_id = $1 order by name", business_id
    )
    return [dict(r) for r in rows]


@router.post("/businesses/{business_id}/staff", dependencies=[Depends(_auth)])
async def create_staff(business_id: UUID, body: StaffIn) -> dict:
    row = await db.fetchrow(
        """insert into staff (business_id, name, title, services)
           values ($1,$2,$3,$4::uuid[]) returning *""",
        business_id, body.name, body.title, body.services,
    )
    return dict(row)


@router.put("/businesses/{business_id}/staff/{staff_id}/hours", dependencies=[Depends(_auth)])
async def set_staff_hours(business_id: UUID, staff_id: UUID, hours: list[HoursIn]) -> dict:
    owner = await db.fetchval(
        "select 1 from staff where id = $1 and business_id = $2", staff_id, business_id
    )
    if not owner:
        raise HTTPException(status_code=404)
    await db.execute("delete from staff_hours where staff_id = $1", staff_id)
    for h in hours:
        if h.end_min <= h.start_min:
            raise HTTPException(status_code=422, detail="end before start")
        await db.execute(
            "insert into staff_hours (staff_id, weekday, start_min, end_min) values ($1,$2,$3,$4)",
            staff_id, h.weekday, h.start_min, h.end_min,
        )
    return {"ok": True, "count": len(hours)}


# ── availability & bookings ──────────────────────────────────────────────────
@router.get("/businesses/{business_id}/availability", dependencies=[Depends(_auth)])
async def availability(business_id: UUID, service_id: UUID, day: date,
                       staff_id: UUID | None = None) -> list[dict]:
    business = await _business(business_id)
    return await get_availability(business, str(service_id), day,
                                  str(staff_id) if staff_id else None)


class HoldIn(BaseModel):
    customer_id: UUID
    service_id: UUID
    staff_id: UUID
    starts_at: datetime
    source: str = "dashboard"


@router.post("/businesses/{business_id}/bookings/hold", dependencies=[Depends(_auth)])
async def create_hold(business_id: UUID, body: HoldIn) -> dict:
    business = await _business(business_id)
    try:
        return await booking_service.create_hold(
            business, str(body.customer_id), str(body.service_id), str(body.staff_id),
            body.starts_at, source=body.source,
        )
    except booking_service.SlotTakenError:
        raise HTTPException(status_code=409, detail="slot taken") from None


@router.post("/businesses/{business_id}/bookings/{booking_id}/confirm",
             dependencies=[Depends(_auth)])
async def confirm(business_id: UUID, booking_id: UUID) -> dict:
    business = await _business(business_id)
    try:
        return await booking_service.confirm_booking(business, str(booking_id))
    except booking_service.BookingNotFoundError:
        raise HTTPException(status_code=404) from None


class RescheduleIn(BaseModel):
    starts_at: datetime


@router.post("/businesses/{business_id}/bookings/{booking_id}/reschedule",
             dependencies=[Depends(_auth)])
async def reschedule(business_id: UUID, booking_id: UUID, body: RescheduleIn) -> dict:
    business = await _business(business_id)
    try:
        return await booking_service.reschedule_booking(business, str(booking_id), body.starts_at)
    except booking_service.SlotTakenError:
        raise HTTPException(status_code=409, detail="slot taken") from None
    except booking_service.BookingNotFoundError:
        raise HTTPException(status_code=404) from None


@router.post("/businesses/{business_id}/bookings/{booking_id}/cancel",
             dependencies=[Depends(_auth)])
async def cancel(business_id: UUID, booking_id: UUID) -> dict:
    try:
        return await booking_service.cancel_booking(str(business_id), str(booking_id),
                                                    by="dashboard")
    except booking_service.BookingNotFoundError:
        raise HTTPException(status_code=404) from None


@router.get("/businesses/{business_id}/bookings", dependencies=[Depends(_auth)])
async def day_bookings(business_id: UUID, day: date) -> list[dict]:
    return await booking_service.bookings_for_day(str(business_id), day)


# ── deposits ─────────────────────────────────────────────────────────────────
@router.post("/businesses/{business_id}/bookings/{booking_id}/deposit/request",
             dependencies=[Depends(_auth)])
async def request_deposit(business_id: UUID, booking_id: UUID) -> dict:
    row = await db.fetchrow(
        """select b.*, s.deposit_paisa, c.wa_phone from bookings b
           join services s on s.id = b.service_id
           join customers c on c.id = b.customer_id
           where b.id = $1 and b.business_id = $2""",
        booking_id, business_id,
    )
    if row is None:
        raise HTTPException(status_code=404)
    provider = get_provider()
    instructions = await provider.request_deposit(DepositRequest(
        booking_id=str(booking_id), business_id=str(business_id),
        customer_phone=row["wa_phone"], amount_paisa=row["deposit_paisa"],
    ))
    return instructions.__dict__


@router.post("/businesses/{business_id}/bookings/{booking_id}/deposit/verify",
             dependencies=[Depends(_auth)])
async def verify_deposit(business_id: UUID, booking_id: UUID) -> dict:
    """Owner tapped ✅ (manual mode) or provider webhook confirmed."""
    return await booking_service.finalize_after_deposit(str(business_id), str(booking_id))


# ── analytics (Phase 6, incl. fees saved D3) ────────────────────────────────
@router.get("/businesses/{business_id}/analytics", dependencies=[Depends(_auth)])
async def analytics(business_id: UUID) -> dict:
    biz = str(business_id)
    totals = await db.fetchrow(
        """select
             count(*) filter (where status = 'confirmed' and starts_at > now()) as upcoming,
             count(*) filter (where status = 'completed') as completed,
             count(*) filter (where status = 'no_show') as no_shows,
             count(*) filter (where status in ('completed','no_show')) as finished
           from bookings where business_id = $1""",
        biz,
    )
    revenue_secured = await db.fetchval(
        """select coalesce(sum(s.deposit_paisa), 0) from bookings b
           join services s on s.id = b.service_id
           where b.business_id = $1 and b.deposit_state = 'verified'""",
        biz,
    )
    msg_costs = await db.fetchrow(
        """select coalesce(sum(est_cost_paisa),0) as spent,
                  count(*) filter (where in_window and est_cost_paisa = 0
                                   and direction = 'outbound') as free_sends
           from messages where business_id = $1""",
        biz,
    )
    finished = totals["finished"] or 0
    return {
        "upcoming_bookings": totals["upcoming"],
        "completed_bookings": totals["completed"],
        "no_show_rate": (totals["no_shows"] / finished) if finished else 0.0,
        "revenue_secured_paisa": int(revenue_secured or 0),
        "wa_fees_spent_paisa": int(msg_costs["spent"]),
        "wa_free_sends": int(msg_costs["free_sends"]),
        "wa_fees_saved_paisa": await costguard.fees_saved_paisa(biz),
    }


# ── conversations (viewer + manual reply triggers takeover) ─────────────────
@router.get("/businesses/{business_id}/conversations", dependencies=[Depends(_auth)])
async def list_conversations(business_id: UUID, limit: int = 50) -> list[dict]:
    rows = await db.fetch(
        """select conv.id, conv.updated_at, conv.needs_human, conv.paused_until,
                  c.name, c.wa_phone,
                  (select body from messages m where m.conversation_id = conv.id
                   order by m.created_at desc limit 1) as last_message
           from conversations conv join customers c on c.id = conv.customer_id
           where conv.business_id = $1
           order by conv.updated_at desc limit $2""",
        business_id, min(limit, 200),
    )
    return [dict(r) for r in rows]


class ManualReplyIn(BaseModel):
    body: str = Field(min_length=1, max_length=4096)


@router.post("/businesses/{business_id}/conversations/{conversation_id}/reply",
             dependencies=[Depends(_auth)])
async def manual_reply(business_id: UUID, conversation_id: UUID, body: ManualReplyIn) -> dict:
    """Dashboard manual reply — pauses the bot for this customer (D5)."""
    from datetime import timedelta

    from munshi_api.wa.client import send_guarded, text_payload
    from munshi_shared.timeutil import utcnow

    business = await _business(business_id)
    conv = await db.fetchrow(
        """select conv.*, c.wa_phone from conversations conv
           join customers c on c.id = conv.customer_id
           where conv.id = $1 and conv.business_id = $2""",
        conversation_id, business_id,
    )
    if conv is None:
        raise HTTPException(status_code=404)
    pause_until = utcnow() + timedelta(minutes=get_settings().takeover_pause_minutes)
    await db.execute(
        "update conversations set paused_until = $2, needs_human = false where id = $1",
        conversation_id, pause_until,
    )
    wa_id = await send_guarded(
        business=business, conversation_id=str(conversation_id),
        to_phone=conv["wa_phone"],
        freeform=text_payload(conv["wa_phone"], body.body),
        body_for_log=body.body,
    )
    return {"ok": wa_id is not None, "paused_until": pause_until.isoformat()}
