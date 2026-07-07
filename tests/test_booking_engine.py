"""Booking lifecycle + the DB-level double-booking guarantee (Phase 2)."""

import asyncio
from datetime import timedelta

import pytest

from munshi_shared.timeutil import utcnow
from tests.conftest import requires_db

pytestmark = requires_db

SERVICE_HAIRCUT = "00000000-0000-0000-0000-00000000e001"
STAFF_SANA = "00000000-0000-0000-0000-000000000f01"


@pytest.fixture
async def customer(demo_business):
    from munshi_api import tenants

    return await tenants.get_or_create_customer(
        demo_business["id"], "+923005550202", "Booking Test")


async def test_hold_confirm_lifecycle(demo_business, customer) -> None:
    from munshi_api.booking import service as bs

    starts = utcnow() + timedelta(days=1)
    hold = await bs.create_hold(demo_business, customer["id"], SERVICE_HAIRCUT,
                                STAFF_SANA, starts)
    assert hold["status"] == "hold" and hold["hold_expires_at"] is not None

    booking = await bs.confirm_booking(demo_business, str(hold["id"]))
    # Haircut has a deposit → pending_deposit, not straight to confirmed
    assert booking["status"] == "pending_deposit"
    assert booking["deposit_state"] == "requested"

    final = await bs.finalize_after_deposit(demo_business["id"], str(hold["id"]))
    assert final["status"] == "confirmed" and final["deposit_state"] == "verified"


async def test_concurrent_holds_cannot_double_book(demo_business, customer) -> None:
    """The EXCLUDE constraint arbitrates the race: exactly one winner."""
    from munshi_api.booking import service as bs

    starts = utcnow() + timedelta(days=2)

    async def attempt():
        try:
            return await bs.create_hold(demo_business, customer["id"],
                                        SERVICE_HAIRCUT, STAFF_SANA, starts)
        except bs.SlotTakenError:
            return None

    results = await asyncio.gather(*[attempt() for _ in range(8)])
    winners = [r for r in results if r is not None]
    assert len(winners) == 1, f"expected exactly 1 winner, got {len(winners)}"


async def test_overlapping_slot_rejected_even_partially(demo_business, customer) -> None:
    from munshi_api.booking import service as bs

    starts = utcnow() + timedelta(days=3)
    await bs.create_hold(demo_business, customer["id"], SERVICE_HAIRCUT,
                         STAFF_SANA, starts)
    with pytest.raises(bs.SlotTakenError):
        # 15 min into the existing 45-min hold
        await bs.create_hold(demo_business, customer["id"], SERVICE_HAIRCUT,
                             STAFF_SANA, starts + timedelta(minutes=15))


async def test_cancelled_slot_is_free_again(demo_business, customer) -> None:
    from munshi_api.booking import service as bs

    starts = utcnow() + timedelta(days=4)
    hold = await bs.create_hold(demo_business, customer["id"], SERVICE_HAIRCUT,
                                STAFF_SANA, starts)
    await bs.cancel_booking(demo_business["id"], str(hold["id"]))
    again = await bs.create_hold(demo_business, customer["id"], SERVICE_HAIRCUT,
                                 STAFF_SANA, starts)
    assert again["status"] == "hold"


async def test_hold_expiry_worker_releases_slot(demo_business, customer) -> None:
    from munshi_api import db
    from munshi_api.booking import service as bs
    from munshi_worker.jobs.holds import expire_holds

    starts = utcnow() + timedelta(days=5)
    hold = await bs.create_hold(demo_business, customer["id"], SERVICE_HAIRCUT,
                                STAFF_SANA, starts)
    await db.execute("update bookings set hold_expires_at = now() - interval '1 minute' "
                     "where id = $1", hold["id"])
    released = await expire_holds({})
    assert released >= 1
    status = await db.fetchval("select status from bookings where id = $1", hold["id"])
    assert status == "cancelled"
