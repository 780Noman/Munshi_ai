# CLAUDE.md — Munshi AI

**Discipline: VERIFY-FIRST. No guessing, no blind patching.**

- Every phase ends with acceptance checks; do not start a phase until the previous
  phase's checks pass.
- If a fact is marked [VERIFY] in the plan or `docs/VERIFIED.md`, confirm it against
  live docs before writing code that depends on it. If reality differs from the plan,
  STOP and report the difference — do not silently improvise.
- Never let the LLM free-write bookings, prices, or slots — tools only, validated
  with Pydantic.
- All outbound WhatsApp messages go through the cost guard (`munshi_api/costguard.py`).
  Marketing sends are explicit, owner-approved, rate-limited. No exceptions.
- RLS on every tenant table. Any new table gets `business_id` + RLS policy in the
  same migration.
- Money: integer paisa. Time: store UTC, render Asia/Karachi. Phones: normalized +92.
- Fixed user-facing strings live in `packages/shared/munshi_shared/i18n/` — never
  scatter literals.
- Tests: `make test` must be green before commit. Booking/availability changes need
  property tests; agent changes need golden-conversation runs.

## Commands

- `make api` / `make worker` / `make dashboard` — run services
- `make test` — pytest (apps/api, apps/worker, packages/shared)
- `make lint` — ruff + mypy
- `make db-migrate` — apply migrations to $DATABASE_URL
- `python scripts/simulate_webhook.py --help` — replay recorded webhook payloads
