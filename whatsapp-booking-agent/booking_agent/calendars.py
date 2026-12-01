"""Where bookings are stored.

There are two interchangeable calendars:

- MemoryCalendar keeps bookings in a Python list. It is used by the demo and
  the tests, so the project runs without a Google account.
- GoogleCalendar reads and writes a real Google Calendar through a service
  account.

Both have the same four methods, so the rest of the code does not care which
one it is talking to.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .availability import Interval


@dataclass
class Booking:
    id: str
    service_id: str
    customer_name: str
    phone: str
    start: datetime
    end: datetime


class Calendar(Protocol):
    def busy_intervals(self, start: datetime, end: datetime) -> list[Interval]: ...

    def create_booking(
        self, service_id: str, service_name: str, customer_name: str, phone: str, start: datetime, end: datetime
    ) -> Booking: ...

    def upcoming_bookings(self, phone: str, now: datetime) -> list[Booking]: ...

    def cancel_booking(self, booking_id: str) -> None: ...


class MemoryCalendar:
    def __init__(self, blocked: list[Interval] | None = None):
        self.bookings: list[Booking] = []
        # Time that is busy for other reasons (a staff meeting, a walk-in...).
        self.blocked: list[Interval] = list(blocked or [])

    def busy_intervals(self, start: datetime, end: datetime) -> list[Interval]:
        intervals = self.blocked + [(b.start, b.end) for b in self.bookings]
        return [(s, e) for s, e in intervals if s < end and start < e]

    def create_booking(self, service_id, service_name, customer_name, phone, start, end) -> Booking:
        booking = Booking(uuid.uuid4().hex[:8], service_id, customer_name, phone, start, end)
        self.bookings.append(booking)
        return booking

    def upcoming_bookings(self, phone: str, now: datetime) -> list[Booking]:
        mine = [b for b in self.bookings if b.phone == phone and b.start >= now]
        return sorted(mine, key=lambda b: b.start)

    def cancel_booking(self, booking_id: str) -> None:
        self.bookings = [b for b in self.bookings if b.id != booking_id]


class GoogleCalendar:
    """A real Google Calendar, accessed with a service account.

    Setup (see README): create a service account, download its JSON key, and
    share your calendar with the service account's email ("Make changes to events").
    The customer's phone number is stored in a private field on each event,
    which is how the agent finds "my bookings" later.
    """

    def __init__(self, calendar_id: str, credentials_file: str):
        # Imported here so the demo and tests don't need the Google libraries.
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        credentials = service_account.Credentials.from_service_account_file(
            credentials_file, scopes=["https://www.googleapis.com/auth/calendar"]
        )
        self.api = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        self.calendar_id = calendar_id

    def busy_intervals(self, start: datetime, end: datetime) -> list[Interval]:
        # The freebusy query covers every event, including ones added by hand in Google Calendar.
        result = (
            self.api.freebusy()
            .query(body={"timeMin": start.isoformat(), "timeMax": end.isoformat(), "items": [{"id": self.calendar_id}]})
            .execute()
        )
        periods = result["calendars"][self.calendar_id]["busy"]
        return [(datetime.fromisoformat(p["start"]), datetime.fromisoformat(p["end"])) for p in periods]

    def create_booking(self, service_id, service_name, customer_name, phone, start, end) -> Booking:
        event = {
            "summary": f"{service_name} - {customer_name}",
            "description": f"Booked via WhatsApp by {customer_name} ({phone})",
            "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": end.isoformat()},
            "extendedProperties": {
                "private": {
                    "booked_by_agent": "true",
                    "phone": phone,
                    "service_id": service_id,
                    "customer_name": customer_name,
                }
            },
        }
        created = self.api.events().insert(calendarId=self.calendar_id, body=event).execute()
        return Booking(created["id"], service_id, customer_name, phone, start, end)

    def upcoming_bookings(self, phone: str, now: datetime) -> list[Booking]:
        result = (
            self.api.events()
            .list(
                calendarId=self.calendar_id,
                timeMin=now.isoformat(),
                privateExtendedProperty=f"phone={phone}",
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
        bookings = []
        for event in result.get("items", []):
            private = event.get("extendedProperties", {}).get("private", {})
            bookings.append(
                Booking(
                    id=event["id"],
                    service_id=private.get("service_id", ""),
                    customer_name=private.get("customer_name", ""),
                    phone=phone,
                    start=datetime.fromisoformat(event["start"]["dateTime"]),
                    end=datetime.fromisoformat(event["end"]["dateTime"]),
                )
            )
        return bookings

    def cancel_booking(self, booking_id: str) -> None:
        self.api.events().delete(calendarId=self.calendar_id, eventId=booking_id).execute()
