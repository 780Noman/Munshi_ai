"""Meta Cloud API send client. ALL outbound goes through send_guarded() —
never call _post_message directly from feature code (cost guard, D3).

Graph API version is env-configurable; payload shapes target v21.0 [VERIFY V1].
"""

import logging
from typing import Any

import httpx

from munshi_api import costguard, db
from munshi_api.redis_client import get_redis
from munshi_shared import get_settings

log = logging.getLogger(__name__)

# Redis set of wa_message_ids WE sent — used by the takeover gate to tell
# bot echoes apart from a human typing in the business's WhatsApp app (D5).
SENT_BY_BOT_KEY = "munshi:sent_by_bot"


async def _post_message(phone_number_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    s = get_settings()
    url = f"{s.wa_api_base}/{s.meta_graph_version}/{phone_number_id}/messages"
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {s.meta_access_token}"},
        )
    data: dict[str, Any] = {}
    try:
        data = resp.json()
    except ValueError:
        pass
    if resp.status_code >= 400:
        log.error("wa send failed %s: %s", resp.status_code, data)
        data.setdefault("error", {"message": resp.text, "code": resp.status_code})
    return data


def text_payload(to: str, body: str) -> dict[str, Any]:
    return {"messaging_product": "whatsapp", "to": to,
            "type": "text", "text": {"preview_url": False, "body": body[:4096]}}


def buttons_payload(to: str, body: str, buttons: list[tuple[str, str]]) -> dict[str, Any]:
    """Max 3 buttons — enforced (PLAN §6)."""
    assert len(buttons) <= 3, "WhatsApp allows max 3 reply buttons"
    return {
        "messaging_product": "whatsapp", "to": to, "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body[:1024]},
            "action": {"buttons": [
                {"type": "reply", "reply": {"id": bid, "title": title[:20]}}
                for bid, title in buttons
            ]},
        },
    }


def list_payload(to: str, body: str, button_label: str,
                 rows: list[tuple[str, str, str]]) -> dict[str, Any]:
    """Max 10 list rows — enforced (PLAN §6). rows = [(id, title, description)]."""
    assert len(rows) <= 10, "WhatsApp allows max 10 list rows"
    return {
        "messaging_product": "whatsapp", "to": to, "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": body[:1024]},
            "action": {
                "button": button_label[:20],
                "sections": [{"title": button_label[:24], "rows": [
                    {"id": rid, "title": title[:24], "description": desc[:72]}
                    for rid, title, desc in rows
                ]}],
            },
        },
    }


def template_payload(to: str, meta_template_name: str, lang: str,
                     variables: list[str]) -> dict[str, Any]:
    lang_code = {"en": "en", "ur": "ur", "ur_roman": "en"}.get(lang, "en")
    components = []
    if variables:
        components.append({
            "type": "body",
            "parameters": [{"type": "text", "text": v} for v in variables],
        })
    return {
        "messaging_product": "whatsapp", "to": to, "type": "template",
        "template": {"name": meta_template_name,
                     "language": {"code": lang_code},
                     "components": components},
    }


async def send_guarded(
    *,
    business: dict,
    conversation_id: str,
    to_phone: str,
    intent: str = "reply",
    freeform: dict[str, Any] | None = None,     # payload builder output for in-window
    template_variables: list[str] | None = None,
    explicit_marketing: bool = False,
    body_for_log: str = "",
) -> str | None:
    """Decide via cost guard, send, and log to `messages`. Returns wa_message_id."""
    decision = await costguard.decide(
        business["id"], conversation_id,
        intent=intent, explicit_marketing=explicit_marketing,
    )

    if not decision.allowed:
        await _log_message(business["id"], conversation_id, None, "blocked",
                           body_for_log, None, decision, status="suppressed")
        log.info("send blocked: %s", decision.reason)
        return None

    if decision.mode == "freeform":
        payload = freeform or text_payload(to_phone, body_for_log)
        template_name = None
        msg_type = payload.get("type", "text")
    else:
        tpl = decision.template
        if tpl is None:
            # explicit marketing path passes its own template via `freeform`
            payload = freeform or text_payload(to_phone, body_for_log)
            template_name = payload.get("template", {}).get("name")
            msg_type = "template"
        else:
            payload = template_payload(
                to_phone, tpl["meta_template_name"] or tpl["name"],
                tpl["lang"], template_variables or [],
            )
            template_name = tpl["name"]
            msg_type = "template"

    result = await _post_message(business["phone_number_id"], payload)
    wa_id = (result.get("messages") or [{}])[0].get("id")
    error = result.get("error")
    status = "failed" if error else "sent"
    error_code = str(error.get("code")) if error else None
    if error_code == "131049":  # marketing cap (F5) — expected, by design non-fatal
        status = "blocked_marketing_cap"

    if wa_id:
        try:
            redis = get_redis()
            await redis.sadd(SENT_BY_BOT_KEY, wa_id)
            await redis.expire(SENT_BY_BOT_KEY, 7 * 24 * 3600)
        except Exception:  # Redis down: takeover gate falls back to the DB check
            log.warning("redis unavailable — sent-by-bot marker skipped for %s", wa_id)

    await _log_message(business["id"], conversation_id, wa_id, msg_type,
                       body_for_log, template_name, decision,
                       status=status, error_code=error_code)
    return wa_id


async def _log_message(business_id: str, conversation_id: str, wa_id: str | None,
                       msg_type: str, body: str, template_name: str | None,
                       decision: costguard.SendDecision, *,
                       status: str, error_code: str | None = None) -> None:
    await db.execute(
        """insert into messages (business_id, conversation_id, direction, wa_message_id,
                                 type, body, template_name, category, in_window,
                                 est_cost_paisa, status, error_code)
           values ($1,$2,'outbound',$3,$4,$5,$6,$7,$8,$9,$10,$11)
           on conflict (wa_message_id) do nothing""",
        business_id, conversation_id, wa_id, msg_type, body, template_name,
        decision.category, decision.in_window, decision.est_cost_paisa,
        status, error_code,
    )
