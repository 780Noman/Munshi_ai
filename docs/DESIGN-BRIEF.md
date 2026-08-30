# Design Brief — paste these into Claude Design

Two separate designs are needed. Do **A** first — the sales partner cannot cold
call without it. **B** is needed before the first real demo.

> **Note on visual references.** Competitor sites could not be fetched from this
> environment (network egress policy), so nothing below claims to describe their
> visual style. Product/dashboard facts here are from published sources. **Before
> running these prompts, open arini.ai, heyrosie.com, goodcall.com and
> dialzara.com yourself**, screenshot the heroes and dashboards, and attach them
> to Claude Design as reference. Do not let anyone — including me — invent what
> those sites look like.

---

## A. Marketing landing page

```
Design a landing page for an AI voice receptionist sold to US dental clinics
and med spas. One page, desktop-first, with a mobile layout.

THE PRODUCT
It answers every phone call 24/7, books appointments into the clinic's real
calendar, then runs the follow-through automatically: SMS confirmation,
reminder ladder, refilling cancelled slots from a waitlist, review requests,
and rebooking nudges months later.

THE ONE IDEA THE PAGE MUST LAND
Competitors answer the phone. We also stop the no-shows. A clinic losing ten
no-shows a month at $150 each loses $1,500 — that is the number the page
argues against, not a monthly price.

HERO
Headline leads with the outcome, not the technology. Something in the register
of "Your front desk never closes. Your chairs never sit empty." Not "AI-powered
receptionist software." One primary CTA: a real phone number the visitor can
call right now and book a test appointment on. That live demo line is the most
persuasive thing on the page — treat it as the hero element, not a footnote.
Put one trust signal above the fold.

SECTIONS AFTER THE HERO
1. The leak — missed calls and no-shows shown as money, not percentages
2. What a call sounds like — an annotated transcript of a real booking,
   9pm, clinic closed, patient books a Friday slot. Make this feel like a
   real conversation, not marketing copy
3. What happens after the call — the follow-through timeline: confirmation,
   48h reminder, 3h nudge, waitlist refill, review request, 6-month rebook.
   This section is the differentiator; give it the most design attention
4. Product screenshot — the owner's call inbox. Real UI, not an illustration
5. Pricing — a single clear tier, framed against the cost of the problem
6. FAQ — HIPAA, call recording, what happens when the AI cannot answer,
   how it connects to existing practice software
7. Footer with trust signals

TONE
Clinic owners and practice managers, not engineers. Plain, concrete, slightly
unglamorous. No robot imagery, no purple-to-blue gradients, no floating 3D
orbs. Confidence through specificity.

CONSTRAINTS
- Real copy throughout, never lorem
- Accessible contrast, visible focus states, works in light and dark
- The demo phone number is the most prominent element on the page
```

---

## B. Product dashboard

```
Design the owner-facing dashboard for an AI voice receptionist used by dental
clinics and med spas. Desktop web, with a mobile view for the call inbox.

WHO USES IT
The clinic owner or practice manager. In week one they are anxious — they have
handed their phone line to software and want to hear exactly what it said to
their patients. So the dashboard's first job is trust, not configuration.
Design it to be listened to, not administered.

SCREENS

1. CALL INBOX — the home screen and the most important one.
   A list of calls, newest first. Each row: caller, time, a one-line AI summary
   of what they wanted, the outcome (booked / message taken / transferred /
   missed), and duration. Opening a call shows the audio player, the full
   transcript aligned to the audio, and what the AI did — including the booking
   it created. Unresolved calls needing a human must be obvious at a glance.

2. MISSED-REVENUE PANEL — the screen that earns the renewal.
   Plain-language impact for the month: calls answered after hours, no-shows
   prevented, cancelled slots refilled from the waitlist, reviews collected,
   and an estimated dollar figure recovered. This must read as an honest
   report, not a marketing dashboard — the owner will check the maths.

3. CALENDAR — appointments the AI booked, day and week views, editable,
   with deposit and confirmation status visible per booking.

4. SETUP — services with durations and prices, staff and their hours, and the
   knowledge base of answers the AI is allowed to give. This is the content the
   AI quotes from, so make it feel consequential and easy to keep correct.

DESIGN NOTES
- This is an operational tool, scanned rather than read. Summary before detail
- Encode state in form as well as text, so what needs attention is visible
  without reading
- Semantic colour for outcomes stays separate from the brand accent
- Tabular numerals wherever figures line up
- Light and dark themes, both properly considered
- Real clinic data in every mockup — real names, real times, real services
```

---

## Reference material worth collecting first

- **Product facts (verified):** Rosie ships a unified call-and-text inbox with
  recordings, transcripts, AI summaries, real-time alerts, a mobile app, and
  role-based team access. Goodcall logs each call with context, outcome and
  follow-up action. Treat that feature set as the floor.
- **Landing-page evidence (verified):** product-forward heroes using a real
  screenshot outconvert illustrated ones; lead with a specific outcome rather
  than a feature; keep one outcome, one CTA and one trust signal above the fold.
- **Pricing context (verified):** dental AI receptionists publish $250–$1,200
  per month; HVAC agencies charge $297–$497; general commodity tools sit at
  $29–$59. The page must argue in the upper band.
