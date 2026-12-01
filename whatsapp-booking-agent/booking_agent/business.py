"""The business the agent books for: services, opening hours, booking rules.

Everything here is loaded from a JSON file (business.json by default), so a
different salon, clinic or studio can use the agent by editing that file,
without touching the code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass(frozen=True)
class Service:
    id: str
    name: str
    duration_minutes: int
    price_eur: float


@dataclass(frozen=True)
class Business:
    name: str
    timezone: ZoneInfo
    services: tuple[Service, ...]
    # One list of (open, close) periods per weekday, Monday first.
    opening_hours: tuple[tuple[tuple[time, time], ...], ...]
    slot_step_minutes: int = 30
    min_notice_minutes: int = 60
    max_days_ahead: int = 30
    language_hint: str = ""

    def find_service(self, service_id: str) -> Service | None:
        for service in self.services:
            if service.id == service_id:
                return service
        return None


def _parse_time(text: str) -> time:
    hours, minutes = text.split(":")
    return time(int(hours), int(minutes))


def load_business(path: str | Path = "business.json") -> Business:
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    services = tuple(
        Service(
            id=s["id"],
            name=s["name"],
            duration_minutes=int(s["duration_minutes"]),
            price_eur=float(s["price_eur"]),
        )
        for s in data["services"]
    )
    if not services:
        raise ValueError("business.json must list at least one service")

    hours = []
    for day in WEEKDAYS:
        periods = []
        for start, end in data["opening_hours"].get(day, []):
            open_at, close_at = _parse_time(start), _parse_time(end)
            if close_at <= open_at:
                raise ValueError(f"{day}: closing time {end} is not after opening time {start}")
            periods.append((open_at, close_at))
        hours.append(tuple(periods))

    return Business(
        name=data["name"],
        timezone=ZoneInfo(data["timezone"]),
        services=services,
        opening_hours=tuple(hours),
        slot_step_minutes=int(data.get("slot_step_minutes", 30)),
        min_notice_minutes=int(data.get("min_notice_minutes", 60)),
        max_days_ahead=int(data.get("max_days_ahead", 30)),
        language_hint=data.get("language_hint", ""),
    )
