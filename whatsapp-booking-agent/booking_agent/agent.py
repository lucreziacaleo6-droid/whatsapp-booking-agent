"""The conversation loop between the customer, Claude and the tools.

One customer message goes in, one reply comes out. In between, Claude may
use tools several times (for example: list services, then check Friday,
then book). This is the "agent loop":

    1. Send the conversation and the tool list to Claude.
    2. If Claude answers with text, that's the reply. Done.
    3. If Claude asks to use tools, run them, send back the results, go to 1.
"""

from __future__ import annotations

import json
import logging
import threading
from collections import defaultdict
from typing import Any

from .business import Business
from .tools import TOOL_DEFINITIONS, BookingTools

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 6  # stops a confused model from looping forever
MAX_HISTORY_MESSAGES = 40  # older messages are dropped to keep requests small
FALLBACK_REPLY = "Sorry, something went wrong on our side. Please try again in a moment, or call the salon."


def build_system_prompt(business: Business, tools: BookingTools) -> str:
    now = tools.now()
    return f"""You are the WhatsApp booking assistant for {business.name}.
You help customers book, check and cancel appointments.

Today is {now.strftime("%A %d %B %Y")} and the local time is {now.strftime("%H:%M")} ({business.timezone.key}).
Work out dates like "tomorrow" or "next Friday" from today's date.

Rules:
- Use list_services to know what is offered. Never invent services or prices.
- Use check_availability before offering any time. Offer at most 4 times at once.
- Before booking, repeat the service, day, date and time, and get the customer's name and a clear yes.
- After booking, confirm the details. Do not show internal booking ids unless asked.
- To cancel, use list_my_bookings, confirm which booking, then cancel_booking.
- If a tool returns an error, explain it simply and suggest an alternative.
- For anything you cannot handle (complaints, medical or allergy questions, special requests), say a team member will get back to them.
- This is WhatsApp: keep replies short and friendly, no markdown headings or tables.
- {business.language_hint}"""


class BookingAgent:
    def __init__(self, client: Any, model: str, business: Business, tools: BookingTools, max_tokens: int = 1024):
        self.client = client  # an anthropic.Anthropic() client (or a fake one in tests)
        self.model = model
        self.business = business
        self.tools = tools
        self.max_tokens = max_tokens
        # Conversation history per phone number. In memory: lost on restart (see README, Limitations).
        self.histories: dict[str, list[dict[str, Any]]] = defaultdict(list)
        # One lock per phone number, so two quick messages from the same person are handled in order.
        self._locks: dict[str, threading.Lock] = defaultdict(threading.Lock)

    def reply(self, phone: str, text: str) -> str:
        with self._locks[phone]:
            history = self.histories[phone]
            checkpoint = len(history)
            history.append({"role": "user", "content": text})
            try:
                answer = self._run_loop(phone, history)
            except Exception:
                log.exception("agent failed for %s", phone)
                del history[checkpoint:]  # forget the half-finished turn so the next message starts clean
                return FALLBACK_REPLY
            self.histories[phone] = trim_history(history)
            return answer

    def _run_loop(self, phone: str, history: list[dict[str, Any]]) -> str:
        system = build_system_prompt(self.business, self.tools)
        for _ in range(MAX_TOOL_ROUNDS):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                tools=TOOL_DEFINITIONS,
                messages=history,
            )
            content = [block_to_dict(block) for block in response.content]
            tool_calls = [block for block in content if block["type"] == "tool_use"]

            if response.stop_reason != "tool_use" or not tool_calls:
                # Final answer. Drop any unfinished tool request (e.g. cut off by max_tokens),
                # because a stored tool request without a result would break the next call.
                text = "\n".join(block["text"] for block in content if block["type"] == "text").strip()
                history.append({"role": "assistant", "content": text or FALLBACK_REPLY})
                return text or FALLBACK_REPLY

            history.append({"role": "assistant", "content": content})

            results = []
            for call in tool_calls:
                result = self.tools.run(call["name"], call["input"], phone)
                log.info("tool %s(%s) -> %s", call["name"], call["input"], result)
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call["id"],
                        "content": json.dumps(result),
                        "is_error": "error" in result,
                    }
                )
            history.append({"role": "user", "content": results})

        raise RuntimeError("too many tool rounds without a final answer")


def block_to_dict(block: Any) -> dict[str, Any]:
    """Turn a response block from the SDK into a plain dict we can store and send back."""
    if block.type == "text":
        return {"type": "text", "text": block.text}
    if block.type == "tool_use":
        return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
    return block.model_dump() if hasattr(block, "model_dump") else dict(block)


def trim_history(history: list[dict[str, Any]], limit: int = MAX_HISTORY_MESSAGES) -> list[dict[str, Any]]:
    """Keep the most recent messages, cutting only where a new customer message starts.

    Cutting anywhere else could separate a tool request from its result, which the API rejects.
    """
    if len(history) <= limit:
        return history
    for i in range(len(history) - limit, len(history)):
        message = history[i]
        if message["role"] == "user" and isinstance(message["content"], str):
            return history[i:]
    return []
