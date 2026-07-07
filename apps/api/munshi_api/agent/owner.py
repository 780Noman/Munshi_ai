"""Owner-in-WhatsApp control plane (D4) — a restricted, deterministic command
agent. Runs ONLY for senders on the business_members allowlist, in the chat
with the business's own number. Destructive ops (cancel, broadcast) require a
confirm-button tap. Broadcasts: approved templates only, opted-in customers
only, chunked, with a cost preview (F5-safe).
"""

import logging
import re
from datetime import timedelta

from munshi_api import db
from munshi_api.booking import service as booking_service
from munshi_api.costguard import _rate  # shared rate lookup
from munshi_api.wa.client import buttons_payload, send_guarded, template_payload, text_payload
from munshi_shared.i18n import t
from munshi_shared.money import rupees
from munshi_shared.timeutil import KARACHI, fmt_local_time, utcnow

log = logging.getLogger(__name__)

_OFF_RX = re.compile(r"\bbot\s*(off|band)\b.*?(\d+)?\s*(h|hour|ghant|گھنٹ)?", re.I)
_CONFIRM_RX = re.compile(r"\b(confirm|verify)\s+([0-9a-f-]{4,36})", re.I)
_CANCEL_RX = re.compile(r"\bcancel\s+([0-9a-f-]{4,36})", re.I)
_BLOCK_RX = re.compile(
    r"\bblock\s+(mon|tue|wed|thu|fri|sat|sun|monday|tuesday|wednesday|thursday|"
    r"friday|saturday|sunday|aj|aaj|kal|today|tomorrow)\w*\s+(\d{1,2})(?::(\d{2}))?\s*[-–]\s*(\d{1,2})(?::(\d{2}))?",
    re.I)
_BROADCAST_RX = re.compile(r"\bbroadcast\s*:\s*(\S+)", re.I)


async def _owner_lang(business: dict) -> str:
    return business.get("default_lang", "ur_roman")


async def _send_owner(business: dict, conversation_id: str, to_phone: str, text: str,
                      buttons: list[tuple[str, str]] | None = None) -> None:
    payload = (buttons_payload(to_phone, text, buttons[:3]) if buttons
               else text_payload(to_phone, text))
    await send_guarded(business=business, conversation_id=conversation_id,
                       to_phone=to_phone, freeform=payload, body_for_log=text)


async def handle_owner_message(business: dict, owner_customer: dict,
                               conversation: dict, body: str, mtype: str) -> None:
    lang = await _owner_lang(business)
    conv_id = conversation["id"]
    phone = owner_customer["wa_phone"]
    text = (body or "").strip()
    tl = text.lower()
    state = dict(conversation.get("state") or {})

    # ── confirm-button taps ───────────────────────────────────────────────────
    if text.startswith("verify:"):
        booking_id = text.split(":", 1)[1]
        booking = await booking_service.finalize_after_deposit(business["id"], booking_id)
        await _notify_customer_deposit_verified(business, booking)
        await _send_owner(business, conv_id, phone, f"✅ Deposit verified — booking {booking_id[:8]} confirmed.")
        return
    if text.startswith("ownercancel:"):
        booking_id = text.split(":", 1)[1]
        await booking_service.cancel_booking(business["id"], booking_id, by="owner")
        await _send_owner(business, conv_id, phone, f"❌ Booking {booking_id[:8]} cancelled.")
        return
    if text == "bcast_go" and state.get("pending_broadcast"):
        await _run_broadcast(business, conv_id, phone, state, lang)
        return
    if text == "bcast_stop":
        state.pop("pending_broadcast", None)
        await db.execute("update conversations set state = $2 where id = $1", conv_id, state)
        await _send_owner(business, conv_id, phone, "Broadcast cancelled.")
        return

    # ── text commands ────────────────────────────────────────────────────────
    if "aj ki booking" in tl or "aaj ki booking" in tl or "today" in tl and "booking" in tl:
        await _send_schedule(business, conv_id, phone, days_ahead=0, lang=lang)
        return
    if "kal ka schedule" in tl or "kal ki booking" in tl or ("tomorrow" in tl and
                                                             ("schedule" in tl or "booking" in tl)):
        await _send_schedule(business, conv_id, phone, days_ahead=1, lang=lang)
        return

    m = _OFF_RX.search(tl)
    if m and ("off" in tl or "band" in tl):
        hours = int(m.group(2)) if m.group(2) else 1
        until = utcnow() + timedelta(hours=hours)
        await db.execute("update businesses set paused_until = $2 where id = $1",
                         business["id"], until)
        await _send_owner(business, conv_id, phone,
                          t("owner_bot_paused", lang, duration=f"{hours}h"))
        return
    if re.search(r"\bbot\s*(on|chalu|shuru)\b", tl):
        await db.execute("update businesses set paused_until = null where id = $1",
                         business["id"])
        await _send_owner(business, conv_id, phone, t("owner_bot_resumed", lang))
        return

    m = _CONFIRM_RX.search(tl)
    if m:
        booking = await _find_booking(business["id"], m.group(2))
        if booking:
            if booking["deposit_state"] == "claimed":
                await booking_service.finalize_after_deposit(business["id"], str(booking["id"]))
                await _notify_customer_deposit_verified(business, booking)
                await _send_owner(business, conv_id, phone, f"✅ {m.group(2)} confirmed (deposit verified).")
            else:
                await booking_service.confirm_booking(business, str(booking["id"]))
                await _send_owner(business, conv_id, phone, f"✅ {m.group(2)} confirmed.")
        else:
            await _send_owner(business, conv_id, phone, f"Booking '{m.group(2)}' nahi mili.")
        return

    m = _CANCEL_RX.search(tl)
    if m:
        booking = await _find_booking(business["id"], m.group(1))
        if booking:
            # destructive → confirm tap required (PLAN §6)
            await _send_owner(
                business, conv_id, phone,
                f"Cancel booking {m.group(1)} ({booking['starts_at']:%d %b %H:%M})?",
                buttons=[(f"ownercancel:{booking['id']}", "Yes, cancel"),
                         ("noop", "No")],
            )
        else:
            await _send_owner(business, conv_id, phone, f"Booking '{m.group(1)}' nahi mili.")
        return

    m = _BLOCK_RX.search(tl)
    if m:
        await _block_time(business, conv_id, phone, m)
        return

    m = _BROADCAST_RX.search(text)
    if m:
        await _preview_broadcast(business, conv_id, phone, m.group(1), state, lang)
        return

    if "digest" in tl:
        from munshi_api.agent.digest import send_daily_digest
        await send_daily_digest(business)
        return

    await _send_owner(business, conv_id, phone, t("owner_unknown_command", lang))


async def _find_booking(business_id: str, id_prefix: str) -> dict | None:
    row = await db.fetchrow(
        """select * from bookings
           where business_id = $1 and id::text like $2 || '%'
             and status in ('hold','pending_deposit','confirmed')
           order by created_at desc limit 1""",
        business_id, id_prefix.lower(),
    )
    return dict(row) if row else None


async def _send_schedule(business: dict, conv_id: str, phone: str,
                         days_ahead: int, lang: str) -> None:
    day = (utcnow().astimezone(KARACHI) + timedelta(days=days_ahead)).date()
    bookings = await booking_service.bookings_for_day(business["id"], day)
    live = [b for b in bookings if b["status"] in ("confirmed", "pending_deposit", "hold")]
    if not live:
        await _send_owner(business, conv_id, phone,
                          f"📅 {day:%a %d %b}: koi booking nahi.")
        return
    lines = [f"📅 {day:%a %d %b} — {len(live)} bookings:"]
    for b in live:
        flag = {"confirmed": "✅", "pending_deposit": "💰", "hold": "⏳"}[b["status"]]
        lines.append(f"{flag} {fmt_local_time(b['starts_at'])} {b['service_name']} — "
                     f"{b['customer_name'] or b['customer_phone']} ({b['staff_name']}) "
                     f"[{str(b['id'])[:8]}]")
    await _send_owner(business, conv_id, phone, "\n".join(lines))


async def _block_time(business: dict, conv_id: str, phone: str, m: re.Match) -> None:
    day_word = m.group(1).lower()
    weekdays = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
    today = utcnow().astimezone(KARACHI).date()
    if day_word in ("aj", "aaj", "today"):
        target = today
    elif day_word in ("kal", "tomorrow"):
        target = today + timedelta(days=1)
    else:
        wd = weekdays[day_word[:3]]
        target = today + timedelta(days=(wd - today.weekday()) % 7)
    h1, m1 = int(m.group(2)), int(m.group(3) or 0)
    h2, m2 = int(m.group(4)), int(m.group(5) or 0)
    if h1 < 9:   # "1-2" on a salon day means 13:00–14:00
        h1 += 12
    if h2 <= h1 - 12 + 12 and h2 < h1:
        h2 += 12
    from datetime import datetime as dt
    starts = dt(target.year, target.month, target.day, h1, m1, tzinfo=KARACHI)
    ends = dt(target.year, target.month, target.day, h2, m2, tzinfo=KARACHI)
    staff = await db.fetch("select id, name from staff where business_id = $1 and active",
                           business["id"])
    for st in staff:
        await db.execute(
            """insert into staff_time_off (staff_id, starts_at, ends_at, reason)
               values ($1,$2,$3,'owner block')""",
            st["id"], starts, ends,
        )
    await _send_owner(business, conv_id, phone,
                      f"🚫 Blocked {target:%a %d %b} {h1:02d}:{m1:02d}–{h2:02d}:{m2:02d} "
                      f"for {len(staff)} staff.")


async def _preview_broadcast(business: dict, conv_id: str, phone: str,
                             template_name: str, state: dict, lang: str) -> None:
    tpl = await db.fetchrow(
        """select * from templates where business_id = $1 and name = $2
           and meta_status = 'approved'""",
        business["id"], template_name,
    )
    if tpl is None:
        await _send_owner(business, conv_id, phone,
                          f"Template '{template_name}' approved nahi hai. Broadcast sirf "
                          "approved templates se ho sakta hai.")
        return
    recipients = await db.fetch(
        """select c.id, c.wa_phone from customers c
           where c.business_id = $1 and not c.opted_out
             and exists (select 1 from bookings b where b.customer_id = c.id
                         and (b.starts_at at time zone 'Asia/Karachi')::date = current_date)""",
        business["id"],
    )
    count = len(recipients)
    if count == 0:
        await _send_owner(business, conv_id, phone, "Aj ke customers mein koi eligible recipient nahi.")
        return
    rate = await _rate("marketing" if tpl["category"] == "marketing" else "utility")
    cost = rupees(rate * count)
    state["pending_broadcast"] = {"template_id": str(tpl["id"]),
                                  "customer_ids": [str(r["id"]) for r in recipients]}
    await db.execute("update conversations set state = $2 where id = $1", conv_id, state)
    await _send_owner(
        business, conv_id, phone,
        t("owner_broadcast_preview", lang, count=count, template=template_name, cost=cost),
        buttons=[("bcast_go", "Send 📤"), ("bcast_stop", "Cancel")],
    )


async def _run_broadcast(business: dict, conv_id: str, phone: str,
                         state: dict, lang: str) -> None:
    pending = state.pop("pending_broadcast")
    await db.execute("update conversations set state = $2 where id = $1", conv_id, state)
    tpl = await db.fetchrow("select * from templates where id = $1", pending["template_id"])
    sent = 0
    for cid in pending["customer_ids"]:
        customer = await db.fetchrow("select * from customers where id = $1", cid)
        if customer is None or customer["opted_out"]:
            continue
        cust_conv = await db.fetchrow(
            "select id from conversations where business_id = $1 and customer_id = $2",
            business["id"], cid,
        )
        if cust_conv is None:
            continue
        await send_guarded(
            business=business, conversation_id=str(cust_conv["id"]),
            to_phone=customer["wa_phone"],
            explicit_marketing=(tpl["category"] == "marketing"),
            freeform=template_payload(customer["wa_phone"],
                                      tpl["meta_template_name"] or tpl["name"],
                                      tpl["lang"], []),
            body_for_log=f"[broadcast:{tpl['name']}]",
        )
        sent += 1
    await _send_owner(business, conv_id, phone, t("owner_broadcast_sent", lang, count=sent))
    await db.execute(
        "insert into events (business_id, type, payload) values ($1,'broadcast.sent',$2)",
        business["id"], {"template": tpl["name"], "count": sent},
    )


# ── notifications used elsewhere ─────────────────────────────────────────────
async def _owner_thread(business: dict) -> tuple[dict, dict] | None:
    member = await db.fetchrow(
        "select wa_phone from business_members where business_id = $1 and role = 'owner' limit 1",
        business["id"],
    )
    if member is None or not member["wa_phone"]:
        return None
    from munshi_api import tenants
    customer = await tenants.get_or_create_customer(business["id"], member["wa_phone"])
    conversation = await tenants.get_or_create_conversation(business["id"], customer["id"])
    return customer, conversation


async def notify_owner(business: dict, text: str,
                       buttons: list[tuple[str, str]] | None = None) -> None:
    thread = await _owner_thread(business)
    if thread is None:
        log.warning("no owner phone for business %s", business["id"])
        return
    customer, conversation = thread
    await _send_owner(business, str(conversation["id"]), customer["wa_phone"], text,
                      buttons=buttons)


async def notify_owner_deposit(business: dict, booking_id: str, trx: str) -> None:
    booking = await db.fetchrow(
        """select b.*, c.name, c.wa_phone, s.name_en, s.deposit_paisa from bookings b
           join customers c on c.id = b.customer_id
           join services s on s.id = b.service_id
           where b.id = $1""", booking_id)
    if booking is None:
        return
    await notify_owner(
        business,
        f"💰 Deposit claim: {booking['name'] or booking['wa_phone']} — "
        f"{booking['name_en']} {booking['starts_at']:%d %b %H:%M}\n"
        f"TRX: {trx} · {rupees(booking['deposit_paisa'])}\n"
        f"Apni JazzCash/Easypaisa app mein check karke verify karein.",
        buttons=[(f"verify:{booking_id}", "✅ Received"),
                 (f"ownercancel:{booking_id}", "❌ Cancel booking")],
    )


async def _notify_customer_deposit_verified(business: dict, booking: dict) -> None:
    customer = await db.fetchrow("select * from customers where id = $1",
                                 booking["customer_id"])
    service = await db.fetchrow("select * from services where id = $1",
                                booking["service_id"])
    conv = await db.fetchrow(
        "select id from conversations where business_id = $1 and customer_id = $2",
        business["id"], booking["customer_id"],
    )
    if customer is None or conv is None:
        return
    from munshi_shared.timeutil import fmt_local
    lang = customer["lang_pref"] or business.get("default_lang", "en")
    body = t("deposit_verified", lang, service=service["name_en"],
             when=fmt_local(booking["starts_at"]))
    await send_guarded(
        business=business, conversation_id=str(conv["id"]),
        to_phone=customer["wa_phone"], intent="confirmation",
        freeform=text_payload(customer["wa_phone"], body), body_for_log=body,
    )
