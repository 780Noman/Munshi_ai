"""Deterministic conversation flow engine (the tool-calling core of the agent).

The LLM classifies ambiguous intent and answers KB questions; EVERYTHING that
touches bookings/prices/slots runs through here, deterministically, against the
Phase-2 booking engine. Interactive taps arrive as structured ids:

    svc:<service_id>            service picked from list
    day:<YYYY-MM-DD>            day picked
    slot:<staff_id>:<iso8601>   slot picked from list
    hold_confirm:<booking_id>   customer confirmed the held slot
    resched:<booking_id>        customer wants to move this booking
    cancel:<booking_id>         customer wants to cancel this booking
    wl:<service_id>:<YYYY-MM-DD> join waitlist for a full day

Conversation state (conversations.state jsonb):
    {"step": ..., "service_id": ..., "staff_id": ..., "day": ...,
     "offered": [...], "hold_id": ..., "resched_booking_id": ...}
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from munshi_api import db
from munshi_api.agent import kb, nlu, tools
from munshi_shared import get_settings
from munshi_shared.i18n import t
from munshi_shared.money import rupees
from munshi_shared.timeutil import KARACHI, fmt_local, fmt_local_time, utcnow


@dataclass
class Reply:
    text: str
    buttons: list[tuple[str, str]] = field(default_factory=list)   # (id, title) ≤3
    list_rows: list[tuple[str, str, str]] = field(default_factory=list)  # (id,title,desc) ≤10
    list_button: str = ""
    intent: str = "reply"          # cost-guard intent
    new_state: dict | None = None  # replaces conversations.state when set
    escalate: bool = False
    escalate_reason: str = ""


_DAY_WORDS = {
    "aj": 0, "aaj": 0, "today": 0, "آج": 0,
    "kal": 1, "tomorrow": 1, "کل": 1,
    "parso": 2, "پرسوں": 2,
}
_DATE_RX = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")


def parse_day(text: str, today: date) -> date | None:
    tl = (text or "").lower()
    for word, offset in _DAY_WORDS.items():
        if word in tl:
            return today + timedelta(days=offset)
    weekdays = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
                "friday": 4, "jumma": 4, "juma": 4, "saturday": 5, "hafta": 5,
                "sunday": 6, "itwar": 6, "peer": 0, "mangal": 1, "budh": 2,
                "jumerat": 3}
    for word, wd in weekdays.items():
        if word in tl:
            delta = (wd - today.weekday()) % 7
            return today + timedelta(days=delta or 7)
    m = _DATE_RX.search(tl)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        yr = int(m.group(3)) if m.group(3) else today.year
        if yr < 100:
            yr += 2000
        try:
            candidate = date(yr, mo, d)
            return candidate if candidate >= today else None
        except ValueError:
            return None
    return None


def _match_service(services: list[dict], text: str) -> dict | None:
    tl = (text or "").lower()
    for s in services:
        if s["name_en"].lower() in tl or (s["name_ur"] and s["name_ur"] in text):
            return s
        # loose: any word of the service name
        if any(w in tl.split() for w in s["name_en"].lower().split()):
            return s
    return None


async def _offer_days(business: dict, state: dict, lang: str) -> Reply:
    today = utcnow().astimezone(KARACHI).date()
    rows = [(f"day:{(today + timedelta(days=i)).isoformat()}",
             fmt_local(datetime.combine(today + timedelta(days=i), datetime.min.time(),
                                        tzinfo=KARACHI)).split(",")[0],
             "") for i in range(7)]
    return Reply(text=t("ask_day", lang), list_rows=rows[:10],
                 list_button=t("pick_a_slot", lang), new_state=state)


async def _offer_slots(business: dict, state: dict, lang: str) -> Reply:
    day = date.fromisoformat(state["day"])
    slots = await tools.get_availability_tool(
        business, state["service_id"], day, state.get("staff_id"))
    service = await db.fetchrow("select * from services where id = $1", state["service_id"])
    day_label = fmt_local(datetime.combine(day, datetime.min.time(), tzinfo=KARACHI)).split(",")[0]
    if not slots:
        state["step"] = "no_slots"
        return Reply(
            text=t("no_slots", lang, service=service["name_en"], day=day_label),
            buttons=[(f"wl:{state['service_id']}:{state['day']}", "Waitlist ⏳"),
                     ("pick_day", t("ask_day", lang)[:20])],
            new_state=state,
        )
    shown = slots[:10]
    state["offered"] = [
        {"staff_id": s["staff_id"], "start": s["start"].isoformat()} for s in shown
    ]
    state["step"] = "awaiting_slot"
    staff_names = sorted({s["staff_name"] for s in shown})
    rows = [
        (f"slot:{s['staff_id']}:{s['start'].isoformat()}",
         fmt_local_time(s["start"]), s["staff_name"])
        for s in shown
    ]
    return Reply(
        text=t("slots_header", lang, service=service["name_en"],
               staff=" / ".join(staff_names), day=day_label),
        list_rows=rows, list_button=t("pick_a_slot", lang),
        new_state=state,
    )


async def _hold_slot(business: dict, customer: dict, state: dict, lang: str,
                     staff_id: str, starts_at: datetime) -> Reply:
    # only slots we actually offered are accepted (anti-invention, PLAN §6)
    offered = state.get("offered", [])
    if not any(o["staff_id"] == staff_id and o["start"] == starts_at.isoformat()
               for o in offered):
        return Reply(text=t("misunderstood", lang), new_state=state)
    try:
        hold = await tools.create_hold(business, customer["id"], tools.HoldArgs(
            service_id=state["service_id"], staff_id=staff_id, starts_at=starts_at))
    except tools.ToolError:
        state.pop("offered", None)
        reply = await _offer_slots(business, state, lang)
        reply.text = t("hold_expired", lang, time=fmt_local_time(starts_at)) + "\n\n" + reply.text
        return reply

    staff = await db.fetchrow("select name from staff where id = $1", staff_id)
    service = await db.fetchrow("select * from services where id = $1", state["service_id"])
    state.update({"step": "awaiting_hold_confirm", "hold_id": str(hold["id"])})
    return Reply(
        text=t("slot_held", lang, time=fmt_local(starts_at), service=service["name_en"],
               staff=staff["name"], minutes=get_settings().hold_ttl_minutes),
        buttons=[(f"hold_confirm:{hold['id']}", t("btn_confirm", lang)),
                 (f"cancel:{hold['id']}", t("btn_cancel", lang))],
        new_state=state,
    )


async def _confirm_hold(business: dict, customer: dict, state: dict, lang: str,
                        booking_id: str) -> Reply:
    booking = await tools.confirm_booking(business, booking_id)
    service = await db.fetchrow("select * from services where id = $1", booking["service_id"])
    staff = await db.fetchrow("select name from staff where id = $1", booking["staff_id"])
    when = fmt_local(booking["starts_at"])
    if booking["status"] == "pending_deposit":
        instructions = await tools.request_deposit(business, booking)
        amount = rupees(service["deposit_paisa"])
        if instructions.get("payment_url"):
            detail = instructions["payment_url"]
        else:
            detail = t("deposit_manual_instructions", lang, amount=amount,
                       number=instructions.get("manual_account") or business["wa_display_number"])
        state.clear()
        state.update({"step": "awaiting_deposit", "pending_booking_id": str(booking["id"])})
        return Reply(
            text=t("booking_pending_deposit", lang, amount=amount, instructions=detail),
            intent="deposit_request", new_state=state,
        )
    state.clear()
    state["step"] = "idle"
    return Reply(
        text=t("booking_confirmed", lang, service=service["name_en"], staff=staff["name"],
               when=when, business=business["name"]),
        intent="confirmation", new_state=state,
    )


async def handle_turn(business: dict, customer: dict, conversation: dict,
                      text: str, mtype: str) -> Reply:
    """One customer turn → one Reply. Deterministic where it matters."""
    lang = customer.get("lang_pref") or business.get("default_lang", "en")
    state: dict = dict(conversation.get("state") or {})
    today = utcnow().astimezone(KARACHI).date()

    # ── structured taps (interactive ids) ────────────────────────────────────
    if text.startswith("svc:"):
        state.update({"step": "awaiting_day", "service_id": text.split(":", 1)[1]})
        return await _offer_days(business, state, lang)
    if text.startswith("day:"):
        state["day"] = text.split(":", 1)[1]
        if state.get("resched_booking_id"):
            return await _offer_resched_slots(business, state, lang)
        if state.get("service_id"):
            return await _offer_slots(business, state, lang)
        state["step"] = "awaiting_service"
        return await _offer_services(business, state, lang)
    if text.startswith("slot:"):
        _, staff_id, iso = text.split(":", 2)
        starts_at = datetime.fromisoformat(iso)
        if state.get("resched_booking_id"):
            return await _do_reschedule(business, state, lang, staff_id, starts_at)
        return await _hold_slot(business, customer, state, lang, staff_id, starts_at)
    if text.startswith("hold_confirm:"):
        return await _confirm_hold(business, customer, state, lang, text.split(":", 1)[1])
    if text.startswith("cancel:"):
        booking_id = text.split(":", 1)[1]
        booking = await tools.cancel_booking(business, booking_id)
        service = await db.fetchrow("select * from services where id = $1", booking["service_id"])
        state.clear()
        state["step"] = "idle"
        return Reply(text=t("booking_cancelled", lang, service=service["name_en"],
                            when=fmt_local(booking["starts_at"])), new_state=state)
    if text.startswith("resched:"):
        state.update({"step": "awaiting_day", "resched_booking_id": text.split(":", 1)[1]})
        return await _offer_days(business, state, lang)
    if text.startswith("wl:"):
        _, service_id, day_iso = text.split(":", 2)
        await tools.add_to_waitlist(business, customer["id"], service_id,
                                    date.fromisoformat(day_iso))
        service = await db.fetchrow("select * from services where id = $1", service_id)
        state.clear()
        state["step"] = "idle"
        return Reply(text=t("waitlist_added", lang, service=service["name_en"]),
                     new_state=state)
    if text == "pick_day":
        return await _offer_days(business, state, lang)
    if text.startswith("rate:"):
        _, score_s, booking_id = text.split(":", 2)
        score = int(score_s)
        await db.execute(
            "insert into events (business_id, type, payload) values ($1,'review.rated',$2)",
            business["id"], {"booking_id": booking_id, "score": score},
        )
        if score >= 4 and business.get("google_review_url"):
            return Reply(text=t("review_link", lang, url=business["google_review_url"]),
                         new_state=state)
        if score >= 4:
            return Reply(text=t("confirm_thanks", lang, time=""), new_state=state)
        from munshi_api.agent.owner import notify_owner
        await notify_owner(business, f"⭐ Low rating ({score}/5) — booking {booking_id[:8]}. "
                                     "Customer se khud raabta karein.")
        return Reply(text=t("review_sorry", lang), new_state=state)

    # ── free text ────────────────────────────────────────────────────────────
    intent, confident = await nlu.classify(business["id"], text)

    if intent == "stop":
        await db.execute("update customers set opted_out = true where id = $1", customer["id"])
        return Reply(text=t("opted_out", lang), new_state={"step": "idle"})
    if intent == "start":
        await db.execute("update customers set opted_out = false where id = $1", customer["id"])
        return Reply(text=t("greeting", lang, business=business["name"]),
                     new_state={"step": "idle"})
    if intent == "human":
        return Reply(text=t("handoff", lang), escalate=True, escalate_reason="customer_asked",
                     new_state=state)

    if intent == "deposit_proof" or (state.get("step") == "awaiting_deposit"
                                     and nlu.extract_trx(text)):
        trx = nlu.extract_trx(text)
        booking_id = state.get("pending_booking_id")
        if trx and booking_id:
            await tools.claim_deposit(business, booking_id, trx)
            from munshi_api.agent.owner import notify_owner_deposit
            await notify_owner_deposit(business, booking_id, trx)
            state["step"] = "idle"
            return Reply(text=t("deposit_claimed", lang, txn=trx), new_state=state)

    # mid-flow continuations
    step = state.get("step")
    if step == "awaiting_service":
        services = await tools.get_services(business)
        service = _match_service(services, text)
        if service:
            state.update({"step": "awaiting_day", "service_id": str(service["id"])})
            return await _offer_days(business, state, lang)
    if step in ("awaiting_day", "no_slots"):
        day = parse_day(text, today)
        if day:
            state["day"] = day.isoformat()
            if state.get("resched_booking_id"):
                return await _offer_resched_slots(business, state, lang)
            return await _offer_slots(business, state, lang)
    if step == "awaiting_hold_confirm" and intent == "confirm" and state.get("hold_id"):
        return await _confirm_hold(business, customer, state, lang, state["hold_id"])

    # reminder replies: 1 = confirm, 2 = reschedule (D6 ladder)
    if intent in ("confirm", "decline") and step not in ("awaiting_hold_confirm",):
        upcoming = await tools.get_my_bookings(business, customer["id"])
        if upcoming:
            nxt = upcoming[0]
            if intent == "confirm":
                from munshi_api.booking.service import mark_customer_confirmed
                await mark_customer_confirmed(business["id"], str(nxt["id"]))
                return Reply(text=t("confirm_thanks", lang,
                                    time=fmt_local_time(nxt["starts_at"])),
                             intent="confirmation", new_state=state)
            state.update({"step": "awaiting_day", "resched_booking_id": str(nxt["id"])})
            return await _offer_days(business, state, lang)

    if intent == "book":
        day = parse_day(text, today)
        services = await tools.get_services(business)
        service = _match_service(services, text)
        if service and day:
            state.update({"step": "awaiting_slot", "service_id": str(service["id"]),
                          "day": day.isoformat()})
            return await _offer_slots(business, state, lang)
        if service:
            state.update({"step": "awaiting_day", "service_id": str(service["id"])})
            return await _offer_days(business, state, lang)
        state["step"] = "awaiting_service"
        if day:
            state["day"] = day.isoformat()
        return await _offer_services(business, state, lang)

    if intent == "reschedule":
        upcoming = await tools.get_my_bookings(business, customer["id"])
        if not upcoming:
            return Reply(text=t("no_bookings", lang), new_state={"step": "idle"})
        state.update({"step": "awaiting_day", "resched_booking_id": str(upcoming[0]["id"])})
        return await _offer_days(business, state, lang)

    if intent == "cancel":
        upcoming = await tools.get_my_bookings(business, customer["id"])
        if not upcoming:
            return Reply(text=t("no_bookings", lang), new_state={"step": "idle"})
        nxt = upcoming[0]
        return Reply(
            text=t("your_bookings_header", lang) + "\n" +
                 f"• {nxt['service_name']} — {fmt_local(nxt['starts_at'])}",
            buttons=[(f"cancel:{nxt['id']}", t("btn_cancel", lang)),
                     (f"resched:{nxt['id']}", t("btn_reschedule", lang))],
            new_state=state,
        )

    if intent == "my_bookings":
        upcoming = await tools.get_my_bookings(business, customer["id"])
        if not upcoming:
            return Reply(text=t("no_bookings", lang), new_state=state)
        lines = [t("your_bookings_header", lang)] + [
            f"• {b['service_name']} — {fmt_local(b['starts_at'])} ({b['staff_name']})"
            for b in upcoming[:5]
        ]
        return Reply(text="\n".join(lines), new_state=state)

    if intent == "price_faq":
        services = await tools.get_services(business)
        service = _match_service(services, text)
        if service and any(w in text.lower() for w in
                           ("price", "rate", "kitna", "kitne", "kitni", "qeemat",
                            "cost", "fee", "قیمت", "کتنے", "کتنا")):
            return Reply(text=t("price_line", lang, service=service["name_en"],
                                price=rupees(service["price_paisa"]),
                                duration=service["duration_min"]), new_state=state)
        answer = await kb.answer_from_kb(business, text, lang)
        if answer:
            return Reply(text=answer, new_state=state)
        if service is None and services:
            lines = [t("price_line", lang, service=s["name_en"],
                       price=rupees(s["price_paisa"]), duration=s["duration_min"])
                     for s in services[:6]]
            return Reply(text="\n".join(lines), new_state=state)
        return Reply(text=t("escalated", lang), escalate=True,
                     escalate_reason="kb_miss", new_state=state)

    if intent == "smalltalk":
        return Reply(text=t("greeting", lang, business=business["name"]),
                     new_state={"step": "idle"})

    # unknown: KB attempt, then misunderstanding ladder → escalate after 2 (PLAN §6)
    answer = await kb.answer_from_kb(business, text, lang)
    if answer:
        return Reply(text=answer, new_state=state)
    misses = int(conversation.get("misunderstand_count") or 0) + 1
    await db.execute(
        "update conversations set misunderstand_count = $2 where id = $1",
        conversation["id"], misses,
    )
    if misses >= 2:
        return Reply(text=t("escalated", lang), escalate=True,
                     escalate_reason="two_misunderstandings", new_state=state)
    return Reply(text=t("misunderstood", lang), new_state=state)


async def _offer_services(business: dict, state: dict, lang: str) -> Reply:
    services = await tools.get_services(business)
    rows = [
        (f"svc:{s['id']}", s["name_en"][:24],
         f"{rupees(s['price_paisa'])} · {s['duration_min']} min")
        for s in services[:10]
    ]
    return Reply(text=t("ask_service", lang), list_rows=rows,
                 list_button=t("pick_a_slot", lang), new_state=state)


async def _offer_resched_slots(business: dict, state: dict, lang: str) -> Reply:
    booking = await db.fetchrow(
        "select * from bookings where id = $1 and business_id = $2",
        state["resched_booking_id"], business["id"],
    )
    if booking is None:
        return Reply(text=t("no_bookings", lang), new_state={"step": "idle"})
    state["service_id"] = str(booking["service_id"])
    state["staff_id"] = str(booking["staff_id"])
    return await _offer_slots(business, state, lang)


async def _do_reschedule(business: dict, state: dict, lang: str,
                         staff_id: str, starts_at: datetime) -> Reply:
    offered = state.get("offered", [])
    if not any(o["staff_id"] == staff_id and o["start"] == starts_at.isoformat()
               for o in offered):
        return Reply(text=t("misunderstood", lang), new_state=state)
    try:
        booking = await tools.reschedule_booking(
            business, state["resched_booking_id"], starts_at)
    except tools.ToolError:
        state.pop("offered", None)
        return await _offer_slots(business, state, lang)
    service = await db.fetchrow("select * from services where id = $1", booking["service_id"])
    return Reply(
        text=t("booking_rescheduled", lang, service=service["name_en"],
               when=fmt_local(booking["starts_at"])),
        intent="reschedule_notice", new_state={"step": "idle"},
    )
