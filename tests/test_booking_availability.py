"""Property-based tests (hypothesis) for the pure availability core (Phase 2):
slots never overlap busy intervals, always inside working hours, respect
buffers, Friday gap, and Ramadan mode."""

from datetime import UTC, date, datetime, time, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from munshi_api.booking.availability import (
    FRIDAY_GAP_END,
    FRIDAY_GAP_START,
    Interval,
    compute_free_slots,
)
from munshi_shared.timeutil import KARACHI

DAY = date(2026, 7, 8)      # Wednesday
FRIDAY = date(2026, 7, 10)  # Friday


def _mk_busy(day: date, entries: list[tuple[int, int]]) -> list[Interval]:
    out = []
    for start_min, dur in entries:
        start = datetime.combine(day, time(start_min // 60, start_min % 60),
                                 tzinfo=KARACHI).astimezone(UTC)
        out.append(Interval(start, start + timedelta(minutes=dur)))
    return out


busy_strategy = st.lists(
    st.tuples(st.integers(min_value=600, max_value=1150),  # start 10:00–19:10 local
              st.integers(min_value=15, max_value=120)),   # duration
    max_size=6,
)


@given(busy=busy_strategy,
       duration=st.sampled_from([15, 30, 45, 60, 90]),
       buffer=st.sampled_from([0, 5, 10, 15]))
@settings(max_examples=200, deadline=None)
def test_slots_never_clash_and_respect_hours(busy, duration, buffer) -> None:
    busy_intervals = _mk_busy(DAY, busy)
    slots = compute_free_slots(
        day=DAY, working_windows=[(time(10, 0), time(20, 0))],
        busy=busy_intervals, duration_min=duration, buffer_min=buffer,
        friday_gap=True, ramadan_mode=False,
    )
    open_utc = datetime.combine(DAY, time(10, 0), tzinfo=KARACHI).astimezone(UTC)
    close_utc = datetime.combine(DAY, time(20, 0), tzinfo=KARACHI).astimezone(UTC)
    buf = timedelta(minutes=buffer)
    for s in slots:
        assert s.start >= open_utc and s.end <= close_utc, "slot outside working hours"
        assert (s.end - s.start) == timedelta(minutes=duration)
        for b in busy_intervals:
            # buffered slot must not overlap any busy interval
            assert not (s.start - buf < b.end and b.start < s.end + buf), \
                f"slot {s} clashes with busy {b} (buffer={buffer})"
    # offered slots must not overlap each other when booked back-to-back is
    # impossible; they MAY overlap as offers (customer picks one) — but each
    # individual slot must be well-formed
    for s in slots:
        assert s.start < s.end


def test_friday_gap_blocks_prayer_time() -> None:
    slots = compute_free_slots(
        day=FRIDAY, working_windows=[(time(10, 0), time(20, 0))],
        busy=[], duration_min=60, buffer_min=0, friday_gap=True, ramadan_mode=False,
    )
    gap_start = datetime.combine(FRIDAY, FRIDAY_GAP_START, tzinfo=KARACHI).astimezone(UTC)
    gap_end = datetime.combine(FRIDAY, FRIDAY_GAP_END, tzinfo=KARACHI).astimezone(UTC)
    assert slots, "friday should still have slots outside the gap"
    for s in slots:
        assert not (s.start < gap_end and gap_start < s.end), \
            f"slot {s} intrudes into the Friday prayer gap"


def test_friday_gap_disabled_when_flag_off() -> None:
    slots = compute_free_slots(
        day=FRIDAY, working_windows=[(time(10, 0), time(20, 0))],
        busy=[], duration_min=60, buffer_min=0, friday_gap=False, ramadan_mode=False,
    )
    gap_start = datetime.combine(FRIDAY, FRIDAY_GAP_START, tzinfo=KARACHI).astimezone(UTC)
    assert any(s.start <= gap_start < s.end or s.start >= gap_start for s in slots)
    assert any(s.start < gap_start + timedelta(hours=1) and s.end > gap_start
               for s in slots), "with the flag off, 12:30-14:30 should be bookable"


def test_ramadan_mode_squeezes_hours() -> None:
    slots = compute_free_slots(
        day=DAY, working_windows=[(time(10, 0), time(20, 0))],
        busy=[], duration_min=30, buffer_min=0, friday_gap=True, ramadan_mode=True,
    )
    open_utc = datetime.combine(DAY, time(11, 0), tzinfo=KARACHI).astimezone(UTC)
    close_utc = datetime.combine(DAY, time(16, 0), tzinfo=KARACHI).astimezone(UTC)
    assert slots
    for s in slots:
        assert s.start >= open_utc and s.end <= close_utc


def test_no_hours_no_slots() -> None:
    assert compute_free_slots(
        day=DAY, working_windows=[], busy=[], duration_min=30, buffer_min=0,
        friday_gap=True, ramadan_mode=False,
    ) == []
