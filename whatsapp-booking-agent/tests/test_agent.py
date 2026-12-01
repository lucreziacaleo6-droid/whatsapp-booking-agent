import json

from conftest import FakeClaude, text_block, tool_block

from booking_agent.agent import FALLBACK_REPLY, BookingAgent, trim_history

PHONE = "whatsapp:+393331111111"


def make_agent(business, tools, responses):
    client = FakeClaude(responses)
    return BookingAgent(client, "test-model", business, tools), client


def test_plain_answer_without_tools(business, tools):
    agent, client = make_agent(business, tools, [("end_turn", [text_block("Ciao! Come posso aiutarti?")])])
    assert agent.reply(PHONE, "Ciao") == "Ciao! Come posso aiutarti?"
    assert "Monday 30 November 2026" in client.requests[0]["system"]  # Claude is told today's date


def test_full_booking_conversation(business, tools, calendar):
    agent, client = make_agent(
        business,
        tools,
        [
            ("tool_use", [tool_block("t1", "check_availability", {"service_id": "cut", "date": "2026-12-02"})]),
            ("end_turn", [text_block("On Wednesday I have 09:00, 09:30 or 10:00. Which works?")]),
            (
                "tool_use",
                [
                    tool_block(
                        "t2",
                        "book_appointment",
                        {"service_id": "cut", "date": "2026-12-02", "time": "10:00", "customer_name": "Alice"},
                    )
                ],
            ),
            ("end_turn", [text_block("Booked: haircut, Wednesday 2 December at 10:00. See you then!")]),
        ],
    )

    agent.reply(PHONE, "Haircut on Wednesday?")
    # The tool result was sent back to Claude, linked to the right request.
    tool_result = client.requests[1]["messages"][-1]["content"][0]
    assert tool_result["tool_use_id"] == "t1"
    assert "10:00" in json.loads(tool_result["content"])["free_times"]

    answer = agent.reply(PHONE, "10:00 please, I'm Alice")
    assert answer.startswith("Booked")
    assert len(calendar.bookings) == 1 and calendar.bookings[0].phone == PHONE
    # The second turn still had the first turn in its history.
    assert client.requests[2]["messages"][0]["content"] == "Haircut on Wednesday?"


def test_tool_errors_are_flagged_to_claude(business, tools):
    agent, client = make_agent(
        business,
        tools,
        [
            ("tool_use", [tool_block("t1", "check_availability", {"service_id": "nails", "date": "2026-12-02"})]),
            ("end_turn", [text_block("Sorry, we don't do nails.")]),
        ],
    )
    agent.reply(PHONE, "Nails on Wednesday?")
    tool_result = client.requests[1]["messages"][-1]["content"][0]
    assert tool_result["is_error"] is True


def test_api_failure_gives_fallback_and_clean_history(business, tools):
    agent, _ = make_agent(business, tools, [])  # no scripted answers: the fake raises
    assert agent.reply(PHONE, "Hello") == FALLBACK_REPLY
    assert agent.histories[PHONE] == []


def test_endless_tool_use_is_stopped(business, tools):
    loop = [("tool_use", [tool_block(f"t{i}", "list_services", {})]) for i in range(10)]
    agent, client = make_agent(business, tools, loop)
    assert agent.reply(PHONE, "Hi") == FALLBACK_REPLY
    assert len(client.requests) == 6


def test_customers_have_separate_conversations(business, tools):
    agent, client = make_agent(
        business, tools, [("end_turn", [text_block("Hi A")]), ("end_turn", [text_block("Hi B")])]
    )
    agent.reply("whatsapp:+1", "I'm A")
    agent.reply("whatsapp:+2", "I'm B")
    assert client.requests[1]["messages"] == [{"role": "user", "content": "I'm B"}]


def test_trim_history_cuts_at_a_customer_message():
    history = []
    for i in range(30):
        history += [
            {"role": "user", "content": f"message {i}"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": str(i), "name": "x", "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": str(i), "content": "{}"}]},
            {"role": "assistant", "content": "ok"},
        ]
    trimmed = trim_history(history, limit=10)
    assert len(trimmed) <= 10
    assert trimmed[0]["role"] == "user" and isinstance(trimmed[0]["content"], str)
    assert trimmed[-1] == history[-1]
