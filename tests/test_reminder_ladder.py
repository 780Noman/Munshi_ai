"""No-show killer ladder (Phase 4 acceptance): 48h → 3h → auto-release, and the
cost log shows the expected free/utility mix."""

from datetime import timedelta

import pytest

from munshi_shared.timeutil import utcnow
from tests.conftest import requires_db

pytestmark = requires_db

SERVICE_HAIRCUT = "00000000-0000-0000-0000-00000000e001"
STAFF_SANA = "00000000-0000-0000-0000-000000000f01"


@pytest.fixture
async def booked(demo_business, monkeypatch):
    async def fake_post(phone_number_id, payload):
        return {"messages": [{"id": f"wamid.LADDER{utcnow().timestamp()}"}]}

    from munshi_api.wa import client as wa_client
    monkeypatch.setattr(wa_client, "_post_message", fake_post)

    from munshi_api import db, tenants

    customer = await tenants.get_or_create_customer(
        demo_business["id"], "+923005550501", "Ladder Test")
    conversation = await tenants.get_or_create_conversation(
        demo_business["id"], customer["id"])
    row = await db.fetchrow(
        """insert into bookings (business_id, customer_id, service_id, staff_id,
                                 starts_at, ends_at, status)
           values ($1,$2,$3,$4,$5,$6,'confirmed') returning *""",
        demo_business["id"], customer["id"], SERVICE_HAIRCUT, STAFF_SANA,
        utcnow() + timedelta(hours=47), utcnow() + timedelta(hours=47, minutes=45),
    )
    return {"booking": dict(row), "customer": customer, "conversation": conversation}


async def test_stage1_fires_at_48h_and_uses_utility_when_out_of_window(booked, demo_business) -> None:
    from munshi_api import db
    from munshi_worker.jobs.reminders import run_reminder_ladder

    # window closed → the reminder must ride a utility template, never marketing
    await db.execute(
        "update conversations set window_expires_at = now() - interval '1 hour' where id = $1",
        booked["conversation"]["id"])

    sent = await run_reminder_ladder({})
    assert sent["stage1"] >= 1

    stage = await db.fetchval("select reminder_stage from bookings where id = $1",
                              booked["booking"]["id"])
    assert stage == 1

    msg = await db.fetchrow(
        """select * from messages where conversation_id = $1 and direction = 'outbound'
           order by created_at desc limit 1""",
        booked["conversation"]["id"])
    assert msg["category"] == "utility" and not msg["in_window"]
    assert msg["est_cost_paisa"] > 0


async def test_stage2_nudge_is_free_when_window_open(booked, demo_business) -> None:
    from munshi_api import db
    from munshi_worker.jobs.reminders import run_reminder_ladder

    await db.execute(
        """update bookings set reminder_stage = 1,
             starts_at = now() + interval '2 hours 30 minutes',
             ends_at = now() + interval '3 hours 15 minutes'
           where id = $1""",
        booked["booking"]["id"])
    await db.execute(
        "update conversations set window_expires_at = now() + interval '20 hours' where id = $1",
        booked["conversation"]["id"])

    sent = await run_reminder_ladder({})
    assert sent["stage2"] >= 1
    msg = await db.fetchrow(
        """select * from messages where conversation_id = $1 and direction = 'outbound'
           order by created_at desc limit 1""",
        booked["conversation"]["id"])
    assert msg["category"] == "service" and msg["in_window"] and msg["est_cost_paisa"] == 0, \
        "in-window nudge must be FREE (D3)"


async def test_unconfirmed_auto_release_frees_slot(booked, demo_business) -> None:
    from munshi_api import db
    from munshi_worker.jobs.reminders import run_reminder_ladder

    await db.execute(
        """update bookings set reminder_stage = 2, confirmed_by_customer = false,
             starts_at = now() + interval '90 minutes',
             ends_at = now() + interval '135 minutes'
           where id = $1""",
        booked["booking"]["id"])

    sent = await run_reminder_ladder({})
    assert sent["released"] >= 1
    status = await db.fetchval("select status from bookings where id = $1",
                               booked["booking"]["id"])
    assert status == "cancelled"


async def test_confirmed_booking_is_not_released(booked, demo_business) -> None:
    from munshi_api import db
    from munshi_worker.jobs.reminders import run_reminder_ladder

    await db.execute(
        """update bookings set reminder_stage = 2, confirmed_by_customer = true,
             starts_at = now() + interval '90 minutes',
             ends_at = now() + interval '135 minutes'
           where id = $1""",
        booked["booking"]["id"])

    await run_reminder_ladder({})
    status = await db.fetchval("select status from bookings where id = $1",
                               booked["booking"]["id"])
    assert status == "confirmed"
