"""Messaging-window tracking (F3/F4).

- 24h customer-service window (CSW): opens on any inbound customer message and
  RESETS on every inbound (F3). Tracked as conversations.window_expires_at.
- 72h Free Entry Point (FEP): opens when the inbound carries a click-to-WhatsApp
  ad referral (F4 — exact trigger rules are [VERIFY] in docs/VERIFIED.md).
  Tracked as conversations.fep_expires_at.
"""

from datetime import datetime, timedelta

from munshi_api import db
from munshi_shared.timeutil import utcnow

CSW_HOURS = 24
FEP_HOURS = 72


async def open_windows_on_inbound(conversation_id: str, *, has_ad_referral: bool) -> None:
    now = utcnow()
    if has_ad_referral:
        await db.execute(
            """update conversations
               set window_expires_at = $2, fep_expires_at = $3, updated_at = now()
               where id = $1""",
            conversation_id, now + timedelta(hours=CSW_HOURS), now + timedelta(hours=FEP_HOURS),
        )
    else:
        await db.execute(
            """update conversations
               set window_expires_at = $2, updated_at = now()
               where id = $1""",
            conversation_id, now + timedelta(hours=CSW_HOURS),
        )


def csw_open(window_expires_at: datetime | None, now: datetime | None = None) -> bool:
    now = now or utcnow()
    return window_expires_at is not None and window_expires_at > now


def fep_open(fep_expires_at: datetime | None, now: datetime | None = None) -> bool:
    now = now or utcnow()
    return fep_expires_at is not None and fep_expires_at > now
