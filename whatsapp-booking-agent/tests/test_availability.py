from datetime import date, datetime, timedelta

from booking_agent.availability import check_bookable, free_slots, overlaps


def at(business, day, hh, mm=0):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=business.timezone)


WEDNESDAY = date(2026, 12, 2)  # open 09:00-13:00 and 14:30-19:00


def test_touching_intervals_do_not_overlap(business):
    a = (at(business, WEDNESDAY, 9), at(business, WEDNESDAY, 10))
    b = (at(business, WEDNESDAY, 10), at(business, WEDNESDAY, 11))
    assert not overlaps(a, b)
    assert overlaps(a, (at(business, WEDNESDAY, 9, 30), at(business, WEDNESDAY, 10, 30)))


def test_empty_day_has_slots_in_both_opening_periods(business, now):
    haircut = business.find_service("cut")  # 30 minutes
    slots = [s.strftime("%H:%M") for s in free_slots(business, haircut, WEDNESDAY, [], now)]
    assert slots[0] == "09:00"
    assert "12:30" in slots and "13:00" not in slots  # last morning slot must end by 13:00
    assert "14:00" not in slots and "14:30" in slots  # closed for lunch
    assert slots[-1] == "18:30"


def test_long_service_does_not_run_over_lunch(business, now):
    highlights = business.find_service("highlights")  # 120 minutes
    slots = [s.strftime("%H:%M") for s in free_slots(business, highlights, WEDNESDAY, [], now)]
    assert "11:00" in slots
    assert "11:30" not in slots  # would end 13:30, after the morning closes


def test_busy_time_is_skipped(business, now):
    haircut = business.find_service("cut_blowdry")  # 60 minutes
    busy = [(at(business, WEDNESDAY, 10), at(business, WEDNESDAY, 11))]
    slots = [s.strftime("%H:%M") for s in free_slots(business, haircut, WEDNESDAY, busy, now)]
    assert "09:00" in slots  # ends exactly when the busy time starts
    assert "09:30" not in slots and "10:00" not in slots and "10:30" not in slots
    assert "11:00" in slots


def test_closed_day_has_no_slots(business, now):
    monday = date(2026, 12, 7)
    assert free_slots(business, business.find_service("cut"), monday, [], now) == []


def test_needs_minimum_notice(business):
    haircut = business.find_service("cut")
    tuesday_morning = datetime(2026, 12, 1, 9, 10, tzinfo=business.timezone)
    assert check_bookable(business, haircut, at(business, date(2026, 12, 1), 9, 30), [], tuesday_morning)
    assert check_bookable(business, haircut, at(business, date(2026, 12, 1), 10, 30), [], tuesday_morning) is None


def test_too_far_ahead_is_refused(business, now):
    far = now + timedelta(days=business.max_days_ahead + 2)
    start = datetime(far.year, far.month, far.day, 10, tzinfo=business.timezone)
    reason = check_bookable(business, business.find_service("cut"), start, [], now)
    assert reason and "too far ahead" in reason
