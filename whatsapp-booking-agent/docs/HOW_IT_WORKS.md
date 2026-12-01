# How it works, explained simply

This page explains the project without jargon, file by file. It's useful if you are new to the code, and it's what I'd say if someone asked me "so how does it actually work?"

## The big picture: a restaurant

Think of the system as a restaurant.

- The **customer** is the person writing on WhatsApp.
- **Twilio** is the **door**. Messages come in through it and replies go out through it.
- **Claude** is the **waiter**. It's great at talking, understands what people mean in any language, and is polite. But the waiter is **not allowed into the kitchen**.
- The **tools** are the **kitchen window**. The waiter can pass a note through ("is there a table on Friday at 5?") and gets an answer back. The waiter can't go and look for itself.
- The **calendar** is the **reservations book** in the kitchen. Only the kitchen writes in it.

So when a customer says "can I come Friday afternoon?", Claude doesn't guess. It passes a note to the kitchen (`check_availability`), reads the answer, and tells the customer. When the customer says "yes, 17:30", Claude passes another note (`book_appointment`). The kitchen checks again that 17:30 is still free, writes it in the book, and says "done".

That's the most important idea in the project: **the AI talks, but plain code makes the decisions.** AI can sometimes make things up, so it is never allowed to invent a free time or write to the calendar on its own.

## One message, step by step

1. Giulia writes "Ciao, un taglio venerdì?" on WhatsApp.
2. Twilio receives it and sends it to our server, at the address `/whatsapp` (this is called a **webhook**: Twilio "calls" our server whenever a message arrives). → `app.py`
3. The server checks the message really comes from Twilio, using a secret signature. Without this check, anyone on the internet could make bookings. → `app.py`
4. The server finds Giulia's earlier messages, using her phone number, so Claude remembers the conversation. → `agent.py`
5. The **agent loop** starts. → `agent.py`
   - It sends Claude the conversation, today's date, the rules, and the list of 5 tools.
   - Claude answers either with **text** (a reply for Giulia) or with **"please use this tool"**.
   - If it's a tool, our code runs it, gives Claude the result, and asks again.
   - It stops when Claude replies with text, or after 6 rounds as a safety limit.
6. The reply goes back to Twilio, and Twilio delivers it to Giulia's WhatsApp.

## The files

| File | What it does, simply |
|---|---|
| `business.json` | The salon's details: services, prices, how long each takes, opening hours. A different business only needs to change this file. |
| `business.py` | Reads `business.json` and checks it makes sense, for example that closing time is after opening time. |
| `availability.py` | The maths of free times. Example: a 2-hour colour can't start at 11:30 if the salon closes for lunch at 13:00. There's no AI here, just rules. |
| `calendars.py` | Two "reservation books" with the same buttons: a pretend one that lives in memory (for the demo and tests) and the real Google Calendar. |
| `tools.py` | The kitchen window. It describes the 5 tools to Claude, then runs them with all the safety checks. |
| `agent.py` | The conversation loop between the customer, Claude and the tools. |
| `app.py` / `main.py` | The web server Twilio talks to. |
| `demo.py` | Lets you chat with the agent in the terminal, without WhatsApp. |

## Safety, simply

- **Claude never decides what's free.** `availability.py` does.
- **The slot is checked twice.** Once when offering times, and again right before booking, in case someone else took it in the meantime.
- **Your bookings are yours.** The phone number comes from WhatsApp, not from what the customer types. So even if someone writes "cancel booking abc123", the code only cancels it if it belongs to their own number.
- **Errors don't crash anything.** A wrong date or an unknown service becomes a message to Claude ("that's not a valid date"), and Claude explains it to the customer.
- **Only Twilio can talk to the server**, thanks to the signature check.

## How the tests work without an API key

Calling the real Claude costs money and gives slightly different answers each time, which is bad for tests. So the tests use a **pretend Claude** (`FakeClaude` in `tests/conftest.py`) that follows a script: "first ask to check availability, then say these words". That way the tests check *our* code: that tool results go back to the right place, that bookings land in the calendar, and that one customer can't cancel another's booking. They run in under a second with no keys.

The tests also fix "now" to Monday 30 November 2026, so "tomorrow" means the same day every time they run.

## Words you might hear in an interview

- **Tool use / function calling**: the AI asks the program to run a function, instead of answering directly.
- **Agent loop**: repeating "ask the AI → run the tool it wants → give back the result" until it has an answer.
- **Webhook**: a URL that another service calls when something happens (here, when a WhatsApp message arrives).
- **Guardrails**: the checks that stop the AI from doing something wrong. Here they're in `tools.py` and `availability.py`.
- **Dependency injection**: passing in the calendar and the Claude client from outside, so the tests can swap in fake ones. That's why `BookingAgent` receives `client` and `BookingTools` receives `calendar`.
