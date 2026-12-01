"""The tools Claude is allowed to use, and the code that runs when it uses them.

Claude only ever *asks* to use a tool ("check availability for Friday").
This file decides what actually happens. That split is the safety rule of
the project: Claude can talk, but only this code can touch the calendar,
and it checks every request first.

The customer's phone number never comes from Claude. It comes from WhatsApp
(through Twilio), so one customer can never see or cancel another customer's
booking, whatever they type.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from .availability import check_bookable, free_slots
from .business import Business
from .calendars import Calendar

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_services",
        "description": "List the services the business offers, with duration and price.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "check_availability",
        "description": (
            "Get the free start times for a service on one date. "
            "Always call this before offering times to the customer; never guess."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "service_id": {"type": "string", "description": "Service id from list_services."},
                "date": {"type": "string", "description": "Date as YYYY-MM-DD."},
            },
            "required": ["service_id", "date"],
        },
    },
    {
        "name": "book_appointment",
        "description": (
            "Book an appointment. Only call this after the customer has clearly confirmed "
            "the service, date, time and their name."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "service_id": {"type": "string"},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "time": {"type": "string", "description": "HH:MM, 24-hour, local time"},
                "customer_name": {"type": "string"},
            },
            "required": ["service_id", "date", "time", "customer_name"],
        },
    },
    {
        "name": "list_my_bookings",
        "description": "List this customer's upcoming bookings, with their booking ids.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "cancel_booking",
        "description": (
            "Cancel one of this customer's upcoming bookings. Call list_my_bookings first "
            "and only cancel after the customer confirms which one."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"booking_id": {"type": "string"}},
            "required": ["booking_id"],
        },
    },
]


class ToolError(Exception):
    """A problem to report back to Claude (for example, a bad date), not a crash."""


class BookingTools:
    def __init__(self, business: Business, calendar: Calendar, now: Callable[[], datetime] | None = None):
        self.business = business
        self.calendar = calendar
        # `now` can be replaced in tests so "tomorrow" always means the same day.
        self._now = now or (lambda: datetime.now(business.timezone))

    def now(self) -> datetime:
        return self._now().astimezone(self.business.timezone)

    def run(self, name: str, tool_input: dict[str, Any], phone: str) -> dict[str, Any]:
        """Run one tool and return a JSON-friendly result. Errors become {"error": ...}."""
        handlers = {
            "list_services": lambda: self.list_services(),
            "check_availability": lambda: self.check_availability(**tool_input),
            "book_appointment": lambda: self.book_appointment(phone=phone, **tool_input),
            "list_my_bookings": lambda: self.list_my_bookings(phone),
            "cancel_booking": lambda: self.cancel_booking(phone=phone, **tool_input),
        }
        if name not in handlers:
            return {"error": f"unknown tool {name}"}
        try:
            return handlers[name]()
        except ToolError as error:
            return {"error": str(error)}
        except TypeError as error:  # wrong or missing arguments from the model
            return {"error": f"invalid arguments: {error}"}

    # ---- helpers -------------------------------------------------------------

    def _service(self, service_id: str):
        service = self.business.find_service(service_id)
        if service is None:
            valid = ", ".join(s.id for s in self.business.services)
            raise ToolError(f"unknown service_id '{service_id}'. Valid ids: {valid}")
        return service

    @staticmethod
    def _date(text: str) -> date:
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise ToolError(f"'{text}' is not a date in YYYY-MM-DD format") from None

    def _start(self, day: date, text: str) -> datetime:
        try:
            hours, minutes = (int(part) for part in text.split(":"))
            return datetime(day.year, day.month, day.day, hours, minutes, tzinfo=self.business.timezone)
        except ValueError:
            raise ToolError(f"'{text}' is not a time in HH:MM format") from None

    def _busy_on(self, day: date):
        tz = self.business.timezone
        start = datetime(day.year, day.month, day.day, tzinfo=tz)
        return self.calendar.busy_intervals(start, start + timedelta(days=1))

    # ---- tools ---------------------------------------------------------------

    def list_services(self) -> dict[str, Any]:
        return {
            "services": [
                {"service_id": s.id, "name": s.name, "duration_minutes": s.duration_minutes, "price_eur": s.price_eur}
                for s in self.business.services
            ]
        }

    def check_availability(self, service_id: str, date: str) -> dict[str, Any]:
        service = self._service(service_id)
        day = self._date(date)
        if not self.business.opening_hours[day.weekday()]:
            return {"date": date, "weekday": day.strftime("%A"), "free_times": [], "note": "closed on this day"}
        slots = free_slots(self.business, service, day, self._busy_on(day), self.now())
        return {
            "date": date,
            "weekday": day.strftime("%A"),
            "service": service.name,
            "free_times": [slot.strftime("%H:%M") for slot in slots],
        }

    def book_appointment(self, service_id: str, date: str, time: str, customer_name: str, phone: str) -> dict[str, Any]:
        service = self._service(service_id)
        customer_name = customer_name.strip()
        if not customer_name:
            raise ToolError("customer_name is empty; ask the customer for their name")
        start = self._start(self._date(date), time)

        # Check again right before writing: someone else may have just taken the slot.
        problem = check_bookable(self.business, service, start, self._busy_on(start.date()), self.now())
        if problem:
            raise ToolError(f"cannot book {date} {time}: {problem}")

        end = start + timedelta(minutes=service.duration_minutes)
        booking = self.calendar.create_booking(service.id, service.name, customer_name, phone, start, end)
        return {
            "booked": True,
            "booking_id": booking.id,
            "service": service.name,
            "date": date,
            "weekday": start.strftime("%A"),
            "time": start.strftime("%H:%M"),
            "ends": end.strftime("%H:%M"),
            "price_eur": service.price_eur,
        }

    def list_my_bookings(self, phone: str) -> dict[str, Any]:
        bookings = self.calendar.upcoming_bookings(phone, self.now())
        result = []
        for b in bookings:
            service = self.business.find_service(b.service_id)
            start = b.start.astimezone(self.business.timezone)
            result.append(
                {
                    "booking_id": b.id,
                    "service": service.name if service else b.service_id,
                    "date": start.date().isoformat(),
                    "weekday": start.strftime("%A"),
                    "time": start.strftime("%H:%M"),
                }
            )
        return {"bookings": result}

    def cancel_booking(self, booking_id: str, phone: str) -> dict[str, Any]:
        # Only bookings that belong to this phone number can be cancelled.
        mine = {b.id for b in self.calendar.upcoming_bookings(phone, self.now())}
        if booking_id not in mine:
            raise ToolError("no upcoming booking with that id for this customer")
        self.calendar.cancel_booking(booking_id)
        return {"cancelled": True, "booking_id": booking_id}
