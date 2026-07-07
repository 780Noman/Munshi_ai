"""Cost guard (D3) integration tests — the hard rules of the send layer."""

from datetime import timedelta

import pytest

from munshi_shared.timeutil import utcnow
from tests.conftest import requires_db

pytestmark = requires_db


@pytest.fixture
async def conversation(demo_business):
    from munshi_api import db, tenants

    customer = await tenants.get_or_create_customer(
        demo_business["id"], "+923005550101", "CostGuard Test")
    conv = await tenants.get_or_create_conversation(demo_business["id"], customer["id"])
    yield conv
    await db.execute("delete from conversations where id = $1", conv["id"])
    await db.execute("delete from customers where id = $1", customer["id"])


async def test_in_window_is_free_service_message(demo_business, conversation) -> None:
    from munshi_api import costguard, db

    await db.execute(
        "update conversations set window_expires_at = $2 where id = $1",
        conversation["id"], utcnow() + timedelta(hours=23),
    )
    d = await costguard.decide(demo_business["id"], conversation["id"], intent="reply")
    assert d.allowed and d.mode == "freeform"
    assert d.category == "service" and d.in_window and d.est_cost_paisa == 0


async def test_out_of_window_reminder_uses_utility_template(demo_business, conversation) -> None:
    from munshi_api import costguard, db

    await db.execute(
        "update conversations set window_expires_at = $2, fep_expires_at = null where id = $1",
        conversation["id"], utcnow() - timedelta(hours=1),
    )
    d = await costguard.decide(demo_business["id"], conversation["id"], intent="reminder")
    assert d.allowed and d.mode == "template" and d.category == "utility"
    assert d.template is not None and d.template["name"] == "appt_reminder_48h"
    assert d.est_cost_paisa > 0  # placeholder PK utility rate


async def test_never_falls_back_to_marketing(demo_business, conversation) -> None:
    from munshi_api import costguard, db

    await db.execute(
        "update conversations set window_expires_at = $2 where id = $1",
        conversation["id"], utcnow() - timedelta(hours=1),
    )
    # generic reply with no utility template match → BLOCKED, not marketing
    d = await costguard.decide(demo_business["id"], conversation["id"], intent="reply")
    assert not d.allowed and d.mode == "blocked"


async def test_explicit_marketing_is_always_charged(demo_business, conversation) -> None:
    from munshi_api import costguard, db

    await db.execute(
        "update conversations set window_expires_at = $2 where id = $1",
        conversation["id"], utcnow() + timedelta(hours=23),
    )
    d = await costguard.decide(demo_business["id"], conversation["id"],
                               explicit_marketing=True)
    assert d.allowed and d.category == "marketing"
    assert d.est_cost_paisa > 0, "marketing is charged even inside a window (F2)"


async def test_fep_window_counts_as_open(demo_business, conversation) -> None:
    from munshi_api import costguard, db

    await db.execute(
        """update conversations set window_expires_at = $2, fep_expires_at = $3
           where id = $1""",
        conversation["id"], utcnow() - timedelta(hours=1), utcnow() + timedelta(hours=48),
    )
    d = await costguard.decide(demo_business["id"], conversation["id"], intent="reply")
    assert d.allowed and d.mode == "freeform" and d.in_window
