"""LiteLLM router: gpt-4o-mini default, gpt-4o for low-confidence escalation,
env-swappable to Claude (PLAN §3). Per-business monthly token budget alarms
(PLAN §10) tracked in Redis.

The agent is tool-first: most turns never reach the LLM at all (deterministic
NLU + flow engine). The LLM is used for: ambiguous intent, KB answers, and
free-form smalltalk — always as data-in/data-out, never as an authority on
slots, prices, or bookings.
"""

import logging

from munshi_api.redis_client import get_redis
from munshi_shared import get_settings
from munshi_shared.timeutil import utcnow

log = logging.getLogger(__name__)


async def _budget_ok(business_id: str) -> bool:
    s = get_settings()
    key = f"munshi:tokens:{business_id}:{utcnow():%Y%m}"
    try:
        used = int(await get_redis().get(key) or 0)
    except Exception:
        return True
    if used >= s.llm_monthly_token_budget_per_business:
        log.warning("LLM budget exhausted for business %s (%d tokens)", business_id, used)
        return False
    return True


async def _track(business_id: str, tokens: int) -> None:
    key = f"munshi:tokens:{business_id}:{utcnow():%Y%m}"
    try:
        redis = get_redis()
        await redis.incrby(key, tokens)
        await redis.expire(key, 40 * 24 * 3600)
    except Exception:
        pass


async def complete(business_id: str, system: str, user: str,
                   *, escalate: bool = False, max_tokens: int = 400) -> str | None:
    """One short completion. Returns None when the LLM is unavailable or the
    budget is exhausted — callers MUST have a deterministic fallback."""
    if not await _budget_ok(business_id):
        return None
    s = get_settings()
    model = s.llm_escalation_model if escalate else s.llm_default_model
    try:
        import litellm

        resp = await litellm.acompletion(
            model=model,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            max_tokens=max_tokens,
            temperature=0.2,
        )
        usage = getattr(resp, "usage", None)
        if usage:
            await _track(business_id, usage.total_tokens)
        return resp.choices[0].message.content
    except Exception:
        log.exception("LLM call failed (model=%s) — falling back deterministic", model)
        return None
