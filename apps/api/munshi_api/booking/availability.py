"""Availability engine (Phase 2) — pure function core, DB shell.

Slots = working hours − time off − existing live bookings − service buffer,
snapped to a grid. PK-aware defaults (D10): Friday-prayer gap 12:30–14:30 when
business.friday_gap, Ramadan-hours squeeze when business.ramadan_mode.

The pure function `compute_free_slots` is property-tested in isolation
(tests/test_booking_availability.py): never overlapping, always inside hours,
always respecting buffers.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from munshi_api import db
from munshi_shared.timeutil import KARACHI

SLOT_GRID_MIN = 15  # slot start times snap to :00 / :15 / :30 / :45

FRIDAY_GAP_START = time(12, 30)
FRIDAY_GAP_END = time(14, 30)
# Ramadan mode: default squeeze to 11:00–16:00 unless owner overrides hours
RAMADAN_OPEN = time(11, 0)
RAMADAN_CLOSE = time(16, 0)


@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime


def _overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def compute_free_slots(
    *,
    day: date,
    working_windows: list[tuple[time, time]],   # local (Asia/Karachi) open windows
    busy: list[Interval],                        # UTC, buffers already applied by caller? no — raw bookings
    duration_min: int,
    buffer_min: int,
    friday_gap: bool,
    ramadan_mode: bool,
) -> list[Interval]:
    """Return free slots (UTC) of `duration_min` for one staff member on `day`."""
    if not working_windows:
        return []

    windows: list[tuple[time, time]] = []
    for w_start, w_end in working_windows:
        if ramadan_mode:
            w_start = max(w_start, RAMADAN_OPEN)
            w_end = min(w_end, RAMADAN_CLOSE)
            if w_start >= w_end:
                continue
        # Friday (weekday 4) prayer gap: split the window around 12:30–14:30
        if friday_gap and day.weekday() == 4:
            if w_start < FRIDAY_GAP_START and w_end > FRIDAY_GAP_END:
                windows.append((w_start, FRIDAY_GAP_START))
                windows.append((FRIDAY_GAP_END, w_end))
                continue
            if FRIDAY_GAP_START <= w_start < FRIDAY_GAP_END:
                w_start = FRIDAY_GAP_END
            if FRIDAY_GAP_START < w_end <= FRIDAY_GAP_END:
                w_end = FRIDAY_GAP_START
            if w_start >= w_end:
                continue
        windows.append((w_start, w_end))

    slots: list[Interval] = []
    step = timedelta(minutes=SLOT_GRID_MIN)
    dur = timedelta(minutes=duration_min)
    buf = timedelta(minutes=buffer_min)

    for w_start, w_end in windows:
        cursor = datetime.combine(day, w_start, tzinfo=KARACHI).astimezone(UTC)
        window_end = datetime.combine(day, w_end, tzinfo=KARACHI).astimezone(UTC)
        while cursor + dur <= window_end:
            slot_end = cursor + dur
            # buffer applies around the appointment vs existing busy intervals
            clash = any(
                _overlaps(cursor - buf, slot_end + buf, b.start, b.end) for b in busy
            )
            if not clash:
                slots.append(Interval(cursor, slot_end))
            cursor += step

    return slots


async def get_availability(
    business: dict,
    service_id: str,
    day: date,
    staff_id: str | None = None,
    *,
    now: datetime | None = None,
) -> list[dict]:
    """DB shell: availability for a service on a day, optionally for one staff.

    Returns [{staff_id, staff_name, start, end}], future slots only, sorted.
    """
    service = await db.fetchrow(
        "select * from services where id = $1 and business_id = $2 and active",
        service_id, business["id"],
    )
    if service is None:
        return []

    staff_rows = await db.fetch(
        """select * from staff
           where business_id = $1 and active and $2 = any(services)
             and ($3::uuid is null or id = $3)""",
        business["id"], service_id, staff_id,
    )

    day_start = datetime.combine(day, time.min, tzinfo=KARACHI).astimezone(UTC)
    day_end = day_start + timedelta(days=1)
    now = now or datetime.now(UTC)

    out: list[dict] = []
    for st in staff_rows:
        hours = await db.fetch(
            "select start_min, end_min from staff_hours where staff_id = $1 and weekday = $2",
            st["id"], day.weekday(),
        )
        working = [
            (time(h["start_min"] // 60, h["start_min"] % 60),
             time(h["end_min"] // 60, h["end_min"] % 60) if h["end_min"] < 1440 else time(23, 59))
            for h in hours
        ]
        busy_rows = await db.fetch(
            """select starts_at, ends_at from bookings
               where staff_id = $1 and status in ('hold','pending_deposit','confirmed')
                 and tstzrange(starts_at, ends_at) && tstzrange($2, $3)
               union all
               select starts_at, ends_at from staff_time_off
               where staff_id = $1
                 and tstzrange(starts_at, ends_at) && tstzrange($2, $3)""",
            st["id"], day_start, day_end,
        )
        busy = [Interval(b["starts_at"], b["ends_at"]) for b in busy_rows]

        for slot in compute_free_slots(
            day=day, working_windows=working, busy=busy,
            duration_min=service["duration_min"], buffer_min=service["buffer_min"],
            friday_gap=business.get("friday_gap", True),
            ramadan_mode=business.get("ramadan_mode", False),
        ):
            if slot.start > now:
                out.append({"staff_id": str(st["id"]), "staff_name": st["name"],
                            "start": slot.start, "end": slot.end})

    out.sort(key=lambda s: (s["start"], s["staff_name"]))
    return out
