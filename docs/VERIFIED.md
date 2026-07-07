# VERIFIED.md — verify-first findings ledger

> Rule: any fact below with status **UNVERIFIED** must be confirmed against the linked
> live source **before** the dependent module is enabled in production. Code that
> depends on an UNVERIFIED fact ships behind a feature flag or with a safe fallback.
> When you verify a fact, record the date, the exact source URL, and what you found.

| ID | Fact (from PLAN) | Depends | Status | Verified on | Source / notes |
|----|------------------|---------|--------|-------------|----------------|
| V1 | Meta Cloud API current webhook payload shape + send endpoints + Graph API version | Phase 1 ingest/send | **UNVERIFIED** — code targets Graph `v21.0` payload shape as of plan date; `META_GRAPH_VERSION` is env-configurable | — | developers.facebook.com/docs/whatsapp/cloud-api — confirm `messages`, `statuses`, `message_echoes` field names before go-live |
| V2 | Pakistan (+92) per-message rates for marketing / utility / auth / service | Cost guard estimates, "fees saved" analytics | **UNVERIFIED** — `platform_rates` table seeded with placeholder rates flagged `is_placeholder=true`; worker job `sync_rate_card` exists to load real rates | — | Meta rate card CSV. Do NOT quote savings to customers until real rates are loaded |
| V3 | Meta AI-provider policy (eff. 2026-02-16, upd. 2026-05-12): business-specific customer-service & booking bots permitted | Launch / ToS | **UNVERIFIED** — architecture is per-business WABA, business-specific knowledge only, no general-purpose chat (compliant posture). Confirm current policy text + any registration requirement before first paid deployment | — | Meta business-messaging policy page |
| V4 | Template approval flow + current category rules (promotional intent ⇒ marketing) | templates manager, reminder ladder | **UNVERIFIED** — template library in `templates/library/` written utility-first; category set per Meta guidance at plan date | — | Meta template guidelines |
| V5 | JazzCash & Easypaisa payment-link / merchant API onboarding + sandbox | `JazzCashProvider`, `EasypaisaProvider` | **UNVERIFIED** — both providers implemented against publicly documented sandbox shapes, **disabled by feature flag**. `ManualProvider` (TRX-ID verify) is the day-1 default and fully functional | — | jazzcash.com.pk merchant docs; easypaisa easypay docs |
| F1 | Per-message pricing since 2025-07-01 (per delivered template) | cost guard | Baked into design; re-check with V2 | — | Meta pricing docs |
| F3 | 24h customer-service window resets on every inbound customer message | `windows.py` | Baked into design; covered by time-freeze tests | — | Meta docs |
| F4 | 72h Free Entry Point trigger rules | `windows.py` FEP tracking | **UNVERIFIED** — FEP window is tracked when webhook `referral` indicates click-to-WhatsApp ad; exact trigger nuances must be confirmed | — | Meta pricing docs |
| F5 | ≈2/day cross-business marketing cap, error 131049 | send layer error handling | Handled: 131049 marks message `blocked_marketing_cap`; design never depends on marketing delivery | — | Meta error codes |

## How to verify

1. Read the live source. 2. Update the row (status → VERIFIED, date, URL, finding).
3. If reality differs from the plan: **STOP, report the difference to the owner**,
   adjust code/flags in the same PR that flips the flag.
