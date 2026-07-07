"""Customer-message entry point: language detection → graph turn → guarded send
→ state persistence. Called by the webhook after the takeover gate."""

import logging

from munshi_api import db
from munshi_api.agent import tools
from munshi_api.agent.flow import Reply
from munshi_api.agent.graph import TurnState, run_turn
from munshi_api.wa.client import buttons_payload, list_payload, send_guarded, text_payload
from munshi_shared.lang import detect_lang

log = logging.getLogger(__name__)


async def handle_customer_message(business: dict, customer: dict, conversation: dict,
                                  text: str, mtype: str) -> None:
    # per-message script detection (D1); pin a strong detection as preference
    lang = detect_lang(text) if mtype == "text" else (
        customer.get("lang_pref") or business.get("default_lang", "en"))
    if mtype == "text" and lang != customer.get("lang_pref"):
        await db.execute("update customers set lang_pref = $2 where id = $1",
                         customer["id"], lang)
    customer = {**customer, "lang_pref": lang}

    state: TurnState = {
        "business": business, "customer": customer, "conversation": conversation,
        "text": text, "mtype": mtype, "lang": lang,
    }
    try:
        state = await run_turn(state)
    except Exception:
        log.exception("agent turn failed — escalating")
        from munshi_shared.i18n import t
        state["reply"] = Reply(text=t("escalated", lang), escalate=True,
                               escalate_reason="agent_error")

    reply: Reply | None = state.get("reply")
    if reply is None:
        return

    # persist flow state + reset misunderstanding counter on any successful hop
    if reply.new_state is not None:
        await db.execute(
            """update conversations set state = $2, misunderstand_count = 0,
                                        updated_at = now()
               where id = $1""",
            conversation["id"], reply.new_state,
        )

    if reply.escalate:
        await tools.escalate_to_human(business, conversation["id"], reply.escalate_reason)

    to = customer["wa_phone"]
    if reply.list_rows:
        payload = list_payload(to, reply.text, reply.list_button or "Select",
                               reply.list_rows[:10])
    elif reply.buttons:
        payload = buttons_payload(to, reply.text, reply.buttons[:3])
    else:
        payload = text_payload(to, reply.text)

    await send_guarded(
        business=business, conversation_id=conversation["id"], to_phone=to,
        intent=reply.intent, freeform=payload, body_for_log=reply.text,
    )
