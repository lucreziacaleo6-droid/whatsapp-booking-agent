"""Working out which appointment times are free.

This is plain Python with no AI and no internet, so it is easy to test.
The AI never invents free times: it asks this module, and this module
answers from the opening hours and the calendar.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .business import Business, Service

Interval = tuple[datetime, datetime]


def overlaps(a: Interval, b: Interval) -> bool:
    """True if two time ranges share at least one minute.

    Touching ranges (one ends at 10:00, the next starts at 10:00) do not overlap.
    """
    return a[0] < b[1] and b[0] < a[1]


def opening_periods(business: Business, day: date) -> list[Interval]:
    """The opening periods for one day, as timezone-aware datetimes."""
    tz = business.timezone
    return [
        (datetime.combine(day, open_at, tz), datetime.combine(day, close_at, tz))
        for open_at, close_at in business.opening_hours[day.weekday()]
    ]


def fits_opening_hours(business: Business, start: datetime, end: datetime) -> bool:
    """The whole appointment must sit inside one opening period (not across lunch)."""
    day = start.astimezone(business.timezone).date()
    return any(open_at <= start and end <= close_at for open_at, close_at in opening_periods(business, day))


def check_bookable(
    business: Business,
    service: Service,
    start: datetime,
    busy: list[Interval],
    now: datetime,
) -> str | None:
    """Return None if `start` can be booked, otherwise a short reason why not."""
    end = start + timedelta(minutes=service.duration_minutes)

    if start < now + timedelta(minutes=business.min_notice_minutes):
        return f"too soon: bookings need at least {business.min_notice_minutes} minutes' notice"
    if start.date() > (now + timedelta(days=business.max_days_ahead)).date():
        return f"too far ahead: bookings open {business.max_days_ahead} days in advance"
    if not fits_opening_hours(business, start, end):
        return "outside opening hours"
    if any(overlaps((start, end), interval) for interval in busy):
        return "that time is already taken"
    return None


def free_slots(
    business: Business,
    service: Service,
    day: date,
    busy: list[Interval],
    now: datetime,
) -> list[datetime]:
    """Every start time on `day` where `service` fits, stepping through the opening hours."""
    step = timedelta(minutes=business.slot_step_minutes)
    length = timedelta(minutes=service.duration_minutes)
    slots = []
    for open_at, close_at in opening_periods(business, day):
        start = open_at
        while start + length <= close_at:
            if check_bookable(business, service, start, busy, now) is None:
                slots.append(start)
            start += step
    return slots
