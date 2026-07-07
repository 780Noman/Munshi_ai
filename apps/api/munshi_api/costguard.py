"""Message-cost guard (D3) — the hard rule in the send layer (PLAN §4).

1. CSW open (or FEP open) → free-form Service message (FREE).
2. Else, if an approved UTILITY template fits the intent → send utility.
3. Else → queue/suppress. NEVER auto-fallback to marketing.
   Marketing sends are explicit, owner-approved, rate-limited (F5).

Every decision is returned with {category, in_window, est_cost_paisa} so the
send layer can log it — this ledger powers the "WhatsApp fees saved" analytics.
"""

from dataclasses import dataclass
from datetime import datetime

from munshi_api import db, windows

# Intents the reminder/notification system may express as utility templates.
UTILITY_INTENTS = {
    "reminder": ["appt_reminder_48h", "appt_reminder"],
    "confirmation": ["appt_confirmed"],
    "reschedule_notice": ["appt_rescheduled"],
    "deposit_request": ["deposit_request"],
    "waitlist_offer": ["waitlist_offer"],
    "review_ask": ["review_ask"],
    "rebook_nudge": ["rebook_nudge"],
}


@dataclass
class SendDecision:
    allowed: bool
    mode: str                     # 'freeform' | 'template' | 'blocked'
    category: str                 # service | utility | marketing | auth
    in_window: bool
    est_cost_paisa: int
    template: dict | None = None  # templates row (as dict) when mode == 'template'
    reason: str = ""


async def _rate(category: str, country: str = "PK") -> int:
    row = await db.fetchrow(
        """select rate_paisa from platform_rates
           where country = $1 and category = $2 and effective_from <= current_date
           order by effective_from desc limit 1""",
        country, category,
    )
    return int(row["rate_paisa"]) if row else 0


async def _approved_utility_template(business_id: str, intent: str) -> dict | None:
    names = UTILITY_INTENTS.get(intent, [])
    if not names:
        return None
    row = await db.fetchrow(
        """select * from templates
           where business_id = $1 and name = any($2::text[])
             and category = 'utility' and meta_status = 'approved'
           order by array_position($2::text[], name) limit 1""",
        business_id, names,
    )
    return dict(row) if row else None


async def decide(
    business_id: str,
    conversation_id: str,
    *,
    intent: str = "reply",
    explicit_marketing: bool = False,
    now: datetime | None = None,
) -> SendDecision:
    conv = await db.fetchrow(
        "select window_expires_at, fep_expires_at from conversations where id = $1",
        conversation_id,
    )
    in_csw = windows.csw_open(conv["window_expires_at"], now) if conv else False
    in_fep = windows.fep_open(conv["fep_expires_at"], now) if conv else False
    in_window = in_csw or in_fep

    # Explicit, owner-approved marketing (broadcast flow only). Marketing is
    # ALWAYS charged, even inside a window (F2).
    if explicit_marketing:
        cost = await _rate("marketing")
        return SendDecision(True, "template", "marketing", in_window, cost,
                            reason="owner_approved_marketing")

    # Rule 1 — inside a window: free-form service message, FREE.
    if in_window:
        return SendDecision(True, "freeform", "service", True, 0, reason="in_window")

    # Rule 2 — outside window: approved utility template only.
    tpl = await _approved_utility_template(business_id, intent)
    if tpl is not None:
        cost = await _rate("utility")
        return SendDecision(True, "template", "utility", False, cost,
                            template=tpl, reason="utility_out_of_window")

    # Rule 3 — nothing fits: block. Never fall back to marketing.
    return SendDecision(False, "blocked", "service", False, 0,
                        reason=f"no_window_no_utility_template_for:{intent}")


async def fees_saved_paisa(business_id: str) -> int:
    """'Fees saved' = messages we sent free in-window that a naive competitor
    would have sent as marketing templates (their common misclassification)."""
    free_count = await db.fetchval(
        """select count(*) from messages
           where business_id = $1 and direction = 'outbound'
             and category = 'service' and in_window and est_cost_paisa = 0""",
        business_id,
    )
    marketing_rate = await _rate("marketing")
    return int(free_count or 0) * marketing_rate
