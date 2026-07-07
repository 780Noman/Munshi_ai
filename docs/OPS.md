# OPS.md — Munshi AI runbook

## Topology

DigitalOcean droplet → Docker Compose: `caddy` (TLS) → `api` (FastAPI) ; `worker` (arq) ;
`redis` (queue + dedupe + hold TTLs). Postgres/Auth/Storage = Supabase (managed).

## Deploy

```bash
git pull
docker compose build api worker
docker compose up -d
docker compose ps            # all healthy
curl -fsS https://<domain>/healthz
```

Migrations are applied manually (deliberate): `make db-migrate` with production
`DATABASE_URL`. Migrations are append-only files in `supabase/migrations/`.

## Monitoring

- Sentry: set `SENTRY_DSN`; api + worker both report.
- `/healthz` — liveness (process up), `/readyz` — checks DB + Redis round-trip.
- Worker heartbeat: `munshi:worker:heartbeat` Redis key, refreshed every tick;
  alert if older than 5 min.

## Backups & restore drill

- Nightly job `backup_database` runs `pg_dump -Fc` → uploads to object storage
  (Supabase Storage bucket `backups/`), keeps 14 days.
- **Restore drill (do quarterly, record timings here):**
  1. `pg_restore -d $SCRATCH_DATABASE_URL --no-owner backup.dump`
  2. Point a scratch api at it, run `pytest tests/test_booking_availability.py`
  3. Record: date, dump size, restore minutes, verified-by.

| Date | Dump size | Restore time | By |
|------|-----------|--------------|----|
| —    | —         | —            | —  |

## Incident quick refs

- **Bot answering wrong / owner panic** → owner sends `bot band karo` in their
  WhatsApp thread (pauses whole business) or use dashboard toggle
  (`businesses.status = 'paused'`).
- **Meta 131049** (marketing cap): expected; messages marked
  `blocked_marketing_cap`, nothing to do — design never depends on marketing.
- **Webhook signature failures**: check `META_APP_SECRET` rotation; api rejects
  with 403 and logs `sig_mismatch`.
- **Redis down**: webhooks still 200 (Meta must not retry-storm us) but processing
  is degraded — dedupe falls back to DB unique index on `wa_message_id`.
- **Hold leak** (slots stuck): worker `expire_holds` runs every minute; manual:
  `UPDATE bookings SET status='cancelled' WHERE status='hold' AND hold_expires_at < now();`

## Rate limits

- Webhook endpoint: 100 req/10s per phone_number_id (in-app limiter).
- Dashboard API: 60 req/min per user token.
- Broadcast: chunked 20 msgs/min per business, cost preview mandatory.

## Load test

`k6 run scripts/k6_conversations.js` — target: 50 concurrent conversations,
p95 webhook→reply < 4s (LLM excluded via ECHO_MODE=true for infra runs).
