"""WhatsApp webhook: GET verify + POST receive (Phase 1).

Pipeline per PLAN §4: signature check → dedupe (Redis SETNX, DB unique as
backstop) → tenant routing by phone_number_id → persist → window tracking →
human-takeover gate → agent dispatch → guarded send.

Always returns 200 fast for valid-signature payloads — Meta retries on non-2xx
and we must not retry-storm ourselves; processing failures are logged/Sentry'd.
"""

import logging
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response

from munshi_api import db, tenants, windows
from munshi_api.redis_client import get_redis
from munshi_api.security import verify_meta_signature
from munshi_api.wa.client import SENT_BY_BOT_KEY, send_guarded, text_payload
from munshi_shared import get_settings
from munshi_shared.timeutil import utcnow

log = logging.getLogger(__name__)
router = APIRouter()

DEDUPE_TTL_SECONDS = 7 * 24 * 3600


@router.get("/webhooks/whatsapp")
async def verify_webhook(
    mode: str = Query(alias="hub.mode", default=""),
    token: str = Query(alias="hub.verify_token", default=""),
    challenge: str = Query(alias="hub.challenge", default=""),
) -> Response:
    if mode == "subscribe" and token == get_settings().meta_verify_token:
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="verification failed")


@router.post("/webhooks/whatsapp")
async def receive_webhook(request: Request, background: BackgroundTasks) -> dict:
    raw = await request.body()
    if not verify_meta_signature(raw, request.headers.get("X-Hub-Signature-256")):
        log.warning("sig_mismatch from %s", request.client.host if request.client else "?")
        raise HTTPException(status_code=403, detail="bad signature")

    payload = await request.json()
    # Process after responding 200 — Meta expects fast ACKs.
    background.add_task(process_payload, payload)
    return {"status": "received"}


async def process_payload(payload: dict[str, Any]) -> None:
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            phone_number_id = (value.get("metadata") or {}).get("phone_number_id", "")
            business = await tenants.business_by_phone_number_id(phone_number_id)
            if business is None:
                log.warning("webhook for unknown phone_number_id=%s", phone_number_id)
                continue
            for status in value.get("statuses", []):
                await _handle_status(business, status)
            contacts = {c.get("wa_id"): c for c in value.get("contacts", [])}
            for message in value.get("messages", []):
                await _handle_inbound(business, message, contacts)
            # smb/message echoes: the business side sent something (possibly a human)
            for echo in value.get("message_echoes", []):
                await _handle_echo(business, echo)


async def _dedupe(wa_message_id: str) -> bool:
    """True if this message id is new (we claimed it)."""
    if not wa_message_id:
        return True
    try:
        redis = get_redis()
        claimed = await redis.set(
            f"munshi:dedupe:{wa_message_id}", "1", nx=True, ex=DEDUPE_TTL_SECONDS
        )
        return bool(claimed)
    except Exception:  # Redis down: degrade — DB unique index is the backstop
        log.exception("redis dedupe unavailable, relying on DB unique index")
        return True


def _extract_text(message: dict[str, Any]) -> tuple[str, str]:
    """Return (type, text-ish body) for the message kinds we handle."""
    mtype = message.get("type", "text")
    if mtype == "text":
        return mtype, (message.get("text") or {}).get("body", "")
    if mtype == "interactive":
        inter = message.get("interactive") or {}
        reply = inter.get("button_reply") or inter.get("list_reply") or {}
        # Encode tap as "id" so the agent can act on structured ids
        return mtype, reply.get("id", "")
    if mtype == "button":
        return mtype, (message.get("button") or {}).get("payload", "")
    if mtype == "image":
        return mtype, "[image]"  # deposit screenshots: stored ref, owner verifies
    return mtype, f"[{mtype}]"


async def _handle_inbound(business: dict, message: dict[str, Any],
                          contacts: dict[str, Any]) -> None:
    wa_message_id = message.get("id", "")
    if not await _dedupe(wa_message_id):
        return

    from_phone = message.get("from", "")
    contact = contacts.get(from_phone) or {}
    profile_name = (contact.get("profile") or {}).get("name")

    customer = await tenants.get_or_create_customer(business["id"], from_phone, profile_name)
    conversation = await tenants.get_or_create_conversation(business["id"], customer["id"])

    mtype, body = _extract_text(message)
    inserted = await db.fetchrow(
        """insert into messages (business_id, conversation_id, direction, wa_message_id,
                                 type, body, in_window)
           values ($1,$2,'inbound',$3,$4,$5,true)
           on conflict (wa_message_id) do nothing
           returning id""",
        business["id"], conversation["id"], wa_message_id, mtype, body,
    )
    if inserted is None:  # DB-level dedupe hit (Redis was down)
        return

    has_ad_referral = bool(message.get("referral"))  # click-to-WhatsApp ad (F4) [VERIFY]
    await windows.open_windows_on_inbound(conversation["id"], has_ad_referral=has_ad_referral)

    # Owner control plane (D4): allowlisted phone talking to its own business number.
    if await tenants.is_owner_phone(business["id"], from_phone):
        from munshi_api.agent.owner import handle_owner_message
        await handle_owner_message(business, customer, conversation, body, mtype)
        return

    # Phase-1 echo bot behind a flag (no LLM).
    if get_settings().echo_mode:
        await send_guarded(
            business=business, conversation_id=conversation["id"],
            to_phone=customer["wa_phone"],
            freeform=text_payload(customer["wa_phone"], f"echo: {body}"),
            body_for_log=f"echo: {body}",
        )
        return

    # Human-takeover gate (D5): if paused, store silently (already stored) + skip bot.
    conv = await db.fetchrow("select * from conversations where id = $1", conversation["id"])
    if conv["paused_until"] and conv["paused_until"] > utcnow():
        return
    if business.get("paused_until") and business["paused_until"] > utcnow():
        return

    from munshi_api.agent.dispatch import handle_customer_message
    await handle_customer_message(business, customer, dict(conv), body, mtype)


async def _handle_status(business: dict, status: dict[str, Any]) -> None:
    wa_id = status.get("id")
    new_status = status.get("status")  # sent | delivered | read | failed
    if not wa_id or not new_status:
        return
    error_code = None
    for err in status.get("errors", []) or []:
        error_code = str(err.get("code"))
    if error_code == "131049":
        new_status = "blocked_marketing_cap"  # F5: never fatal, never retried
    await db.execute(
        """update messages set status = $2::msg_status_t,
                               error_code = coalesce($3, error_code)
           where wa_message_id = $1""",
        wa_id, new_status, error_code,
    )


async def _handle_echo(business: dict, echo: dict[str, Any]) -> None:
    """Business-side outbound seen in webhook. If WE didn't send it, a human at
    the business typed it → pause the bot for that customer (D5)."""
    wa_id = echo.get("id", "")
    to_phone = echo.get("to", "")
    if not wa_id or not to_phone:
        return
    try:
        redis = get_redis()
        sent_by_bot = await redis.sismember(SENT_BY_BOT_KEY, wa_id)
    except Exception:
        sent_by_bot = await db.fetchval(
            "select 1 from messages where wa_message_id = $1 and direction = 'outbound'",
            wa_id,
        )
    if sent_by_bot:
        return

    customer = await db.fetchrow(
        "select * from customers where business_id = $1 and wa_phone like '%' || $2",
        business["id"], to_phone[-10:],
    )
    if customer is None:
        return
    pause_until = utcnow() + timedelta(minutes=get_settings().takeover_pause_minutes)
    await db.execute(
        """update conversations set paused_until = $3, updated_at = now()
           where business_id = $1 and customer_id = $2""",
        business["id"], customer["id"], pause_until,
    )
    await db.execute(
        "insert into events (business_id, type, payload) values ($1,'takeover.paused',$2)",
        business["id"], {"customer_id": str(customer["id"]), "until": pause_until.isoformat()},
    )
