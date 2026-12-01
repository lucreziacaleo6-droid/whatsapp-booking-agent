from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from booking_agent.business import load_business
from booking_agent.calendars import MemoryCalendar
from booking_agent.tools import BookingTools

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def business():
    return load_business(ROOT / "business.json")


@pytest.fixture
def now(business):
    # Monday 30 November 2026, 10:00 in Rome. Fixed, so tests give the same answer every day.
    return datetime(2026, 11, 30, 10, 0, tzinfo=business.timezone)


@pytest.fixture
def calendar():
    return MemoryCalendar()


@pytest.fixture
def tools(business, calendar, now):
    return BookingTools(business, calendar, now=lambda: now)


# ---- a pretend Claude, so the agent loop can be tested without an API key ----


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def tool_block(id, name, input):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


class FakeClaude:
    """Plays back scripted responses and records what it was sent."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.messages = self

    def create(self, **kwargs):
        # Copy the messages, because the agent keeps appending to the same list.
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        if not self.responses:
            raise AssertionError("FakeClaude ran out of scripted responses")
        stop_reason, blocks = self.responses.pop(0)
        return SimpleNamespace(stop_reason=stop_reason, content=blocks)
