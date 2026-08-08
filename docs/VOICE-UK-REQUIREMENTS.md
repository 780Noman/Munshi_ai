# VOICE-UK — Requirements Checklist

> Target: AI **voice** receptionist for UK service businesses (salons, aesthetic
> clinics, dental practices). This is a **new channel on the existing brain**, not
> a rewrite. Same booking engine, same DB, same no-show killer — different ears
> and mouth.
>
> Discipline is unchanged: anything marked **[VERIFY]** must be confirmed against
> live docs/pricing before it is built on. Do not guess.

---

## 0. Strategic read (why voice, why UK)

UK small businesses miss a large share of inbound calls — that is the pain that
sells. WhatsApp is a weaker primary channel in the UK than in PK, but it is an
excellent **follow-up** channel. So the winning shape is:

```
Inbound phone call → AI answers → books against real calendar
                                → sends SMS/WhatsApp confirmation
                                → reminder ladder + no-show killer runs (ALREADY BUILT)
                                → post-visit review + rebook (ALREADY BUILT)
```

The voice call is the new part. Everything after "books against real calendar"
already exists and is tested.

---

## 1. What transfers from this codebase (the good news)

| Reused as-is | File(s) |
|---|---|
| Booking engine, availability, holds, buffers | `apps/api/munshi_api/booking/` |
| DB-level anti-double-booking (EXCLUDE constraint) | `supabase/migrations/0001_init.sql` |
| Agent tools (get_availability, create_hold, confirm_booking…) | `apps/api/munshi_api/agent/tools.py` |
| Guards: no invented slots, no invented prices, medical deflection, injection resistance | `apps/api/munshi_api/agent/guards.py`, `tools.py` |
| No-show reminder ladder, waitlist auto-fill | `apps/worker/munshi_worker/jobs/` |
| Retention: review ask, rebook nudges | `apps/worker/munshi_worker/jobs/retention.py` |
| Multi-tenancy + RLS + staff scheduling | schema + `tenants.py` |
| Owner control plane concept | `apps/api/munshi_api/agent/owner.py` |
| Test infrastructure (80 passing) | `tests/` |

**Estimated reuse: ~70% of backend logic.**

## 2. What is genuinely new

| New | Why |
|---|---|
| Telephony channel adapter | Replaces `wa/client.py` + `webhooks/whatsapp.py` for the voice path |
| Real-time audio pipeline (STT → LLM → TTS) | Did not exist; text-only before |
| **Voice reply composer** | `flow.py` returns buttons/list_rows — meaningless on a phone call. Needs a variant that speaks options ("I have 2pm, 3:30 or 5 — which suits?") and handles spoken selection |
| Barge-in / interruption handling | Caller talks over the bot; must stop speaking instantly |
| Turn detection (endpointing/VAD) | Knowing when the caller finished talking |
| Call state machine + transfer-to-human | Warm transfer to a real phone, voicemail fallback |
| Post-call SMS/WhatsApp confirmation | Bridge from voice back into the existing text pipeline |
| UK localisation | GBP, Europe/London, +44 E.164, en-GB catalog (see §7) |

---

## 3. Legal & compliance — UK (DO NOT SKIP)

This is the part most builders ignore and it is the part that kills UK deals with
clinics, because clinics handle health data.

- [ ] **ICO registration** — UK data controllers must register with the Information
      Commissioner's Office and pay the annual data protection fee. **[VERIFY current
      tier + fee at ico.org.uk]**
- [ ] **UK GDPR lawful basis** documented for processing caller data
- [ ] **Data Processing Agreement (DPA)** template — every client business will ask
      for one; we are their *processor*
- [ ] **Call recording consent** — callers must be informed before recording.
      Implement an opening announcement. **[VERIFY exact UK wording requirements]**
- [ ] **AI disclosure** — state that the caller is speaking to an AI assistant.
      Expected by clients and increasingly by regulation
- [ ] **Data residency** — keep call data/recordings in UK or EU region. Affects
      Supabase region choice, TTS/STT vendor region, and droplet location
- [ ] **Right to erasure** — per-caller delete endpoint (schema already has
      `redact_old_messages()`; extend to call recordings/transcripts)
- [ ] **Retention policy** — how long recordings/transcripts are kept (default 30
      days recommended; existing message redaction is 180 days)
- [ ] **PCI-DSS avoidance** — **never take card numbers over voice.** Send a payment
      link by SMS instead. This keeps us entirely out of PCI scope
- [ ] **Clinic sub-vertical**: health data is special-category under UK GDPR. Either
      avoid storing any health detail (recommended — bot books appointments only,
      never discusses conditions; the existing medical-deflection guard already
      enforces this) or accept a much heavier compliance load
- [ ] **Ofcom / telephony rules** — CLI presentation, number porting if a client
      wants to move their existing number. **[VERIFY]**
- [ ] **Professional indemnity insurance** — clients may ask. Worth pricing
- [ ] **Business entity** — can invoice from Pakistan initially; a UK entity makes
      contracts and payment collection easier later. Not a day-1 blocker

---

## 4. Accounts & API keys needed

### Telephony
- [ ] **Twilio** (or Vonage / Telnyx) account + **UK local number** (+44)
      — Twilio requires a local address for UK number provisioning **[VERIFY current
      UK regulatory address requirements]**
- [ ] Inbound voice webhook configured to our endpoint
- [ ] Outbound SMS capability (for confirmations) — UK SMS sender ID rules apply

### Voice AI stack — pick ONE approach (see §5)
- [ ] **Managed orchestration**: Vapi **or** Retell **or** Bland — API key
- [ ] **or Self-hosted**: LiveKit Agents / Pipecat + separate STT + TTS keys
- [ ] **or OpenAI Realtime API** key (speech-to-speech, fewer moving parts)

### If self-hosting the pipeline
- [ ] **STT**: Deepgram (Nova) or AssemblyAI — must handle **UK regional accents**
- [ ] **TTS**: ElevenLabs / Cartesia / PlayHT — need a natural **en-GB** voice
- [ ] **LLM**: OpenAI or Anthropic key (already in `.env.example`)

### Existing (unchanged)
- [ ] Supabase project — **choose UK/EU region**
- [ ] Redis (Upstash EU, or the droplet's own Redis)
- [ ] DigitalOcean droplet — **London (LON1) region** for latency + data residency
- [ ] Domain + TLS (Caddy handles automatically)
- [ ] Sentry (optional)

### Payments (UK)
- [ ] **Stripe** UK account — payment links for deposits (replaces JazzCash/Easypaisa;
      the `PaymentProvider` adapter is already built for exactly this swap)

---

## 5. Stack decision — recommendation

**Recommendation: start with a managed orchestration platform (Vapi or Retell),
not DIY.**

Reasoning: the make-or-break in voice is **latency**. Natural conversation needs
roughly **sub-800ms** response time end-to-end. Getting there DIY means solving
streaming STT, interruption handling, endpointing, jitter, and TTS streaming
yourself — that is weeks of work before the first good demo. A managed platform
gets a demo-quality agent running in days, and the sales motion needs demos now.

Trade-off: managed costs more per minute and gives less control. The migration
path to self-hosted (LiveKit Agents / Pipecat) stays open once volume justifies
the margin work — **so keep our business logic in our own API, behind webhooks,
never inside the platform's prompt builder.** The platform should only do
audio; all booking decisions come from our tools.

```
Caller ──► Twilio number ──► Vapi/Retell (STT+TTS+turn-taking)
                                   │  function/tool calls over HTTPS
                                   ▼
                          OUR FastAPI  ── same tools.py ──► booking engine + DB
                                   │
                                   └──► post-call SMS/WhatsApp confirmation
```

This shape means: if we later swap Vapi for self-hosted, only the adapter changes.

**[VERIFY all vendor pricing at build time — voice AI pricing changes frequently.]**

---

## 6. Non-negotiable quality bar for voice

A text bot at 90% quality is acceptable. A voice bot at 90% quality gets hung up
on. Acceptance criteria before showing any prospect:

- [ ] **Latency**: p95 response under ~1s; target ~800ms **[measure, don't assume]**
- [ ] **Barge-in works**: caller interrupts → bot stops speaking within ~200ms
- [ ] **UK accent handling**: test with Scottish, Northern, Cockney, and
      non-native-English speakers. This is where UK voice agents usually fail
- [ ] **Noisy environment**: test from a car, a street, a speakerphone
- [ ] **Never invents a slot or a price** — same hard rule as the text agent;
      assert in tests that every spoken time exists in availability
- [ ] **Graceful transfer**: "let me put you through" → real warm transfer, and a
      voicemail path if no one picks up
- [ ] **Never asks for card details** over voice
- [ ] **Handles silence** — caller says nothing → prompt, then graceful hangup
- [ ] **Call cost cap** — hard maximum call duration to prevent runaway cost

---

## 7. UK localisation work (existing codebase)

Confirmed by grep: PK-specific values are spread across ~18 files. Architecture is
right (adapter/catalog/helper shaped) but values are hardcoded. Work required:

- [ ] `packages/shared/munshi_shared/money.py` — "Rs" hardcoded → per-business currency (GBP)
- [ ] `packages/shared/munshi_shared/timeutil.py` — `Asia/Karachi` constant → read
      `businesses.timezone` (column already exists) → `Europe/London` (**note: BST/GMT
      daylight saving — PK has none, so this is genuinely new logic to test**)
- [ ] `packages/shared/munshi_shared/phone.py` — `+92` normalisation → generic E.164 / `+44`
- [ ] `apps/api/munshi_api/costguard.py` — `country="PK"` default → per-business country
- [ ] `apps/worker/munshi_worker/jobs/rates.py` — `'PK'` → target country
- [ ] i18n — `en` catalog exists and works; keep `ur`/`ur_roman` (costs nothing, and
      the mixed-language engine is reusable for other markets later)
- [ ] Friday-prayer gap / Ramadan mode → make per-business toggles (already columns,
      just default them off for UK)
- [ ] Payments — add `StripeProvider` to the existing adapter; keep `ManualProvider`

**Estimate: 1–2 days focused.**

---

## 8. Cost model (per client business)

Voice is **far** more expensive per interaction than WhatsApp. Rough shape —
**[VERIFY every number against live pricing before quoting a client]**:

| Item | Rough order |
|---|---|
| UK phone number | ~£1–2 / month |
| Inbound minutes | pennies per minute |
| STT + TTS + LLM (or managed all-in) | the dominant cost, charged per minute |
| Supabase / Redis / droplet | shared across all clients, ~$15–30/mo total |

Rule of thumb to model: **assume a per-minute all-in cost and multiply by expected
call volume.** A clinic taking ~100 calls/month at ~3 minutes each is ~300
minutes/month. Price the plan so that raw cost is well under 20% of the fee.

**Pricing guidance for UK:** £200–500/month per location is realistic for this
category, plus a £500–2,000 setup fee. Do not model £1,000+/month MRR from a
single small salon — that is a multi-location or enterprise number.

---

## 9. Build order

**Stage 1 — prove the voice loop (1–2 weeks)**
1. Twilio UK number + chosen platform, "hello world" call answered
2. Wire ONE tool end-to-end: `get_availability` — bot speaks real slots from our DB
3. Measure latency. If it is bad, fix it before adding anything else

**Stage 2 — full booking by voice**
4. Voice reply composer (speak options, parse spoken selection)
5. create_hold → confirm_booking by voice
6. Post-call SMS confirmation → hands off to existing reminder ladder
7. Transfer-to-human + voicemail fallback

**Stage 3 — UK localisation + compliance**
8. §7 localisation refactor
9. §3 compliance items (recording announcement, AI disclosure, ICO, DPA template)
10. StripeProvider for deposits

**Stage 4 — demo + sell**
11. **Demo number a prospect can ring themselves** — this is the single strongest
    sales asset; the friend should be able to text a lead a UK number and say "call it"
12. Call recordings/transcripts visible in the dashboard
13. Two pilot clinics, free-for-feedback, 7 live days

**Stage 5 — existing Phase A gaps** (auth guard, rate limiter, KB embeddings,
services/staff editor, template submit) — still needed, do them in parallel.

---

## 10. Open questions for the sales partner

- [ ] Which **sub-vertical** exactly — hair salons, aesthetic clinics, dental,
      physio? Each has different call patterns and different compliance weight
- [ ] Do the leads already use a booking system (Fresha, Booksy, Treatwell)? If yes,
      **do we need to integrate with it, or replace it?** This is a major scoping
      question — integrating with Fresha is a completely different build from owning
      the calendar ourselves
- [ ] Do they want to keep their existing phone number (porting) or take a new one?
- [ ] Is out-of-hours-only acceptable for v1 (bot answers only when the shop is
      closed)? **This is a much easier sell and a much easier build** — worth
      considering as the wedge
- [ ] What does the friend need for the first demo, and by when?
