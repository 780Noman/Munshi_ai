# Munshi AI — WhatsApp AI Receptionist for Pakistani Service Businesses

> Multi-tenant SaaS: a Pakistani service business (clinic, salon, academy) connects its
> WhatsApp number and gets an AI receptionist that answers in Urdu / Roman-Urdu / English,
> books appointments against a real calendar, collects deposits via local payment rails
> (JazzCash / Easypaisa / manual TRX-ID), kills no-shows with a smart reminder ladder,
> and hands off to a human the moment one is needed — all manageable by the owner from
> WhatsApp itself.

Brand name is configurable via `BRAND_NAME` env (defaults to `Munshi AI`).

## Monorepo layout

```
munshi_ai/
├── apps/
│   ├── api/         FastAPI service — WhatsApp webhooks, REST API, LangGraph agent
│   ├── worker/      arq worker — reminder ladder, hold expiry, waitlist, digests, retention
│   └── dashboard/   Next.js 14 dashboard (optional for daily use — owner lives in WhatsApp)
├── packages/
│   └── shared/      munshi_shared — config, i18n (en/ur/ur_roman), language detection,
│                    money (paisa), +92 phone normalization, Asia/Karachi time helpers
├── supabase/
│   ├── migrations/  0001_init.sql — full schema, RLS on every tenant table,
│   │                EXCLUDE constraint against double-booking
│   └── seed.sql     demo tenant seed
├── templates/
│   └── library/     pre-approved-style WhatsApp template library per vertical (D9)
├── scripts/         simulate_webhook.py, seed_demo.py
├── tests/           pytest suites (signature, dedupe, windows, cost guard,
│                    availability property tests, concurrency, golden conversations)
├── docs/            VERIFIED.md (verify-first findings), OPS.md (runbook)
├── docker-compose.yml, Caddyfile, Makefile, .env.example
```

## Quick start (dev)

```bash
cp .env.example .env          # fill in secrets
make install                  # python venv + node deps
make db-migrate               # apply supabase/migrations to $DATABASE_URL
make seed                     # seed demo salon tenant
docker compose up -d redis
make api                      # uvicorn on :8000
make worker                   # arq worker
make dashboard                # next dev on :3000
make test                     # pytest
```

Production: `docker compose up -d` (api, worker, redis, caddy). See `docs/OPS.md`.

## Core design rules (do not violate)

1. **Cost guard (D3)** — every outbound message goes through `costguard.decide()`:
   free-form inside the 24h customer-service window; approved **utility** template
   outside it; **never** auto-fallback to marketing. Every send is logged with
   `{category, in_window, est_cost_paisa}` → powers the "fees saved" analytics.
2. **The LLM never invents facts** — slots only from `get_availability`, prices only
   from `services` rows, bookings only via `create_hold → confirm_booking`.
3. **RLS on every tenant table**, `business_id` on every row, webhook routing keyed
   by `phone_number_id`.
4. **Human takeover (D5)** — owner/staff manual reply pauses the bot for that
   customer for `TAKEOVER_PAUSE_MINUTES`; "talk to human" always works.
5. Store UTC, render Asia/Karachi. Money is integer paisa, PKR.

## Verify-first

Facts marked `[VERIFY]` in the product plan are tracked in `docs/VERIFIED.md`.
Anything not yet verified against live Meta/JazzCash/Easypaisa docs is flagged there
and gated behind feature flags. Do not launch dependent modules until verified.
