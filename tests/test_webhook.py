"""Phase-1 acceptance: signature gate, dedupe, window tracking, echo mode."""

import hashlib
import hmac
import json

import httpx
import pytest

from tests.conftest import DEMO_PHONE_NUMBER_ID, requires_db

pytestmark = requires_db

SECRET = "test-secret"


def _payload(text: str, from_phone: str, msg_id: str) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "WABA", "changes": [{"field": "messages", "value": {
            "messaging_product": "whatsapp",
            "metadata": {"phone_number_id": DEMO_PHONE_NUMBER_ID},
            "contacts": [{"profile": {"name": "Hook Test"}, "wa_id": from_phone}],
            "messages": [{"from": from_phone, "id": msg_id, "timestamp": "0",
                          "type": "text", "text": {"body": text}}],
        }}]}],
    }


def _sign(raw: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()


@pytest.fixture
async def client(demo_business, monkeypatch):
    # never hit Meta in tests
    async def fake_post(phone_number_id, payload):
        return {"messages": [{"id": f"wamid.FAKE{hash(json.dumps(payload)) & 0xffff}"}]}

    from munshi_api.wa import client as wa_client
    monkeypatch.setattr(wa_client, "_post_message", fake_post)

    from munshi_shared import get_settings
    get_settings().echo_mode = True

    from munshi_api.main import app
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    get_settings().echo_mode = False


async def test_get_verification_challenge(client) -> None:
    r = await client.get("/webhooks/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "test-verify",
        "hub.challenge": "12345"})
    assert r.status_code == 200 and r.text == "12345"
    r = await client.get("/webhooks/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "x"})
    assert r.status_code == 403


async def test_bad_signature_rejected(client) -> None:
    raw = json.dumps(_payload("hi", "923005550301", "wamid.SIG1")).encode()
    r = await client.post("/webhooks/whatsapp", content=raw, headers={
        "Content-Type": "application/json", "X-Hub-Signature-256": "sha256=bad"})
    assert r.status_code == 403


async def test_inbound_persisted_window_opened_and_deduped(client, demo_business) -> None:
    from munshi_api import db

    raw = json.dumps(_payload("salam", "923005550302", "wamid.DEDUP1")).encode()
    headers = {"Content-Type": "application/json", "X-Hub-Signature-256": _sign(raw)}

    r1 = await client.post("/webhooks/whatsapp", content=raw, headers=headers)
    assert r1.status_code == 200
    r2 = await client.post("/webhooks/whatsapp", content=raw, headers=headers)  # duplicate
    assert r2.status_code == 200

    count = await db.fetchval(
        "select count(*) from messages where wa_message_id = 'wamid.DEDUP1'")
    assert count == 1, "duplicate delivery must be ignored"

    conv = await db.fetchrow(
        """select conv.window_expires_at from conversations conv
           join customers c on c.id = conv.customer_id
           where c.wa_phone = '+923005550302' and conv.business_id = $1""",
        demo_business["id"],
    )
    assert conv is not None and conv["window_expires_at"] is not None, \
        "24h CSW must open on inbound (F3)"

    # echo bot replied (outbound logged as free in-window service message)
    echo = await db.fetchrow(
        """select m.* from messages m
           join conversations conv on conv.id = m.conversation_id
           join customers c on c.id = conv.customer_id
           where c.wa_phone = '+923005550302' and m.direction = 'outbound'""",
    )
    assert echo is not None and echo["category"] == "service" and echo["in_window"]
    assert echo["est_cost_paisa"] == 0
