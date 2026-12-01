"""Chat with the agent in your terminal: no WhatsApp, Twilio or Google needed.

    python -m booking_agent.demo

Only an Anthropic API key is needed (ANTHROPIC_API_KEY in your environment or .env).
Bookings go into a pretend calendar that already has a few busy slots, and
every tool Claude uses is printed in grey so you can watch it work.
Type /calendar to see the bookings, /quit to exit.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timedelta

from .agent import BookingAgent
from .business import load_business
from .calendars import MemoryCalendar
from .config import Settings
from .tools import BookingTools

GREY, BOLD, RESET = "\033[90m", "\033[1m", "\033[0m"
DEMO_PHONE = "whatsapp:+390000000000"


def sample_busy_slots(timezone) -> list[tuple[datetime, datetime]]:
    """Make the pretend calendar look used: a few busy hours over the next week."""
    today = datetime.now(timezone).replace(minute=0, second=0, microsecond=0)
    busy = []
    for days_ahead, hour, length in [(1, 10, 2), (1, 15, 1), (2, 9, 3), (3, 16, 2), (4, 11, 1), (5, 9, 2)]:
        start = (today + timedelta(days=days_ahead)).replace(hour=hour)
        busy.append((start, start + timedelta(hours=length)))
    return busy


class ToolPrinter(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        print(f"{GREY}  [{record.getMessage()}]{RESET}")


def main() -> None:
    settings = Settings.from_env()
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY first (in your shell or in a .env file). See README.")

    import anthropic

    business = load_business(settings.business_file)
    calendar = MemoryCalendar(blocked=sample_busy_slots(business.timezone))
    agent = BookingAgent(anthropic.Anthropic(), settings.anthropic_model, business, BookingTools(business, calendar))

    agent_log = logging.getLogger("booking_agent.agent")
    agent_log.setLevel(logging.INFO)
    agent_log.addHandler(ToolPrinter())
    agent_log.propagate = False

    print(f"{BOLD}{business.name} - WhatsApp booking assistant (demo){RESET}")
    print("Write like a customer would, e.g. 'Hi, can I get a haircut on Friday afternoon?'")
    print("Commands: /calendar  /quit\n")

    while True:
        try:
            text = input(f"{BOLD}You:{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text == "/quit":
            break
        if text == "/calendar":
            if not calendar.bookings:
                print("  (no bookings yet)\n")
            for b in sorted(calendar.bookings, key=lambda b: b.start):
                print(f"  {b.start:%a %d %b %H:%M}-{b.end:%H:%M}  {b.service_id:<12} {b.customer_name}")
            print()
            continue
        print(f"{BOLD}Assistant:{RESET} {agent.reply(DEMO_PHONE, text)}\n")


if __name__ == "__main__":
    main()
