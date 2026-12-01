# WhatsApp Booking Agent

![tests](https://github.com/lucreziacaleo6-droid/whatsapp-booking-agent/actions/workflows/tests.yml/badge.svg)

An AI assistant that lets customers book, check and cancel appointments by chatting on WhatsApp. It understands normal messages ("can I get a haircut Friday after 5?"), checks real availability, and writes the booking straight into Google Calendar.

It is built for small service businesses like hair salons, beauty studios and clinics, where the phone and the WhatsApp inbox take up a lot of staff time. The example configuration is a fictional hair salon, *Fiore di Luna Hair Studio*.

An example of the kind of conversation it handles (tool calls shown in brackets):

```
Customer:  Ciao! Posso prenotare un taglio venerdì pomeriggio?
           [check_availability(service_id="cut", date="2026-12-04")]
Assistant: Certo! Venerdì pomeriggio ho liberi le 14:00, le 15:30, le 16:00 o le 17:30. Quale preferisci?
Customer:  17:30, sono Giulia
Assistant: Perfetto Giulia: taglio, venerdì 4 dicembre alle 17:30 (25 €). Confermo?
Customer:  sì
           [book_appointment(service_id="cut", date="2026-12-04", time="17:30", customer_name="Giulia")]
Assistant: Fatto! Ti aspettiamo venerdì alle 17:30. 💇‍♀️
```

## How it works

```
WhatsApp ──► Twilio ──► /whatsapp webhook (FastAPI)
                              │
                              ▼
                        Agent loop ◄──► Claude (Anthropic API)
                              │            asks to use tools
                              ▼
                        Booking tools ──► availability rules
                              │
                              ▼
                        Google Calendar  (or an in-memory calendar for the demo)
```

1. **Twilio** receives the WhatsApp message and forwards it to the `/whatsapp` webhook.
2. The **agent loop** sends the conversation to **Claude**, together with a list of tools it may use.
3. Claude decides what it needs and asks for a tool, for example `check_availability`. The code runs the tool and sends the result back. This repeats until Claude has a reply.
4. The reply goes back to Twilio, which delivers it on WhatsApp.

The rule behind the design is that **Claude talks, but the code decides.** Claude never invents free times and never writes to the calendar itself. It can only ask for one of five tools, and each tool checks the request first: valid service, opening hours, notice period, no double booking. The customer's identity comes from their WhatsApp number, never from the AI, so one customer can never see or cancel another customer's booking.

For a step-by-step explanation in plain language, see [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

### The five tools

| Tool | What it does |
|---|---|
| `list_services` | Services, durations and prices, from `business.json` |
| `check_availability` | Free start times for a service on a date |
| `book_appointment` | Re-checks the slot, then creates the calendar event |
| `list_my_bookings` | This customer's upcoming bookings |
| `cancel_booking` | Cancels one of *this customer's* bookings |

## Features

- Natural conversation in any language: it replies in the customer's language
- Real availability from opening hours, lunch breaks, service length and existing calendar events, including events staff add by hand
- Rules for minimum notice and how far ahead bookings open
- Double-booking protection: the slot is checked again right before booking
- Cancellations, limited to the customer's own bookings
- Twilio signature check, so only Twilio can call the webhook
- Configurable business: services, hours and rules all live in `business.json`
- A terminal demo that needs only an Anthropic key
- 26 automated tests that run with no API keys at all, on every push (GitHub Actions)

## Tech

Python · Anthropic Claude API (tool use) · FastAPI · Twilio WhatsApp API · Google Calendar API · pytest · GitHub Actions

## Project structure

```
booking_agent/
  business.py      loads business.json (services, hours, rules)
  availability.py  pure logic: which times are free
  calendars.py     MemoryCalendar (demo/tests) and GoogleCalendar
  tools.py         the tools Claude can use, with all safety checks
  agent.py         the agent loop and conversation history
  app.py           FastAPI webhook for Twilio
  main.py          starts the real server
  demo.py          terminal chat demo
tests/             pytest tests, using a scripted fake Claude
business.json      the example salon
```

## Try it

### 1. Terminal demo (only needs an Anthropic API key)

```bash
git clone https://github.com/lucreziacaleo6-droid/whatsapp-booking-agent.git
cd whatsapp-booking-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # then put your ANTHROPIC_API_KEY in .env
python -m booking_agent.demo
```

Chat as a customer. Grey lines show each tool Claude uses. Type `/calendar` to see the bookings.

### 2. Run the tests (no keys needed)

```bash
pytest -q
```

The tests replace Claude with a scripted fake, so they are fast, free and give the same result every time.

### 3. Connect real WhatsApp and Google Calendar

**Google Calendar**
1. In Google Cloud Console, create a project and enable the **Google Calendar API**.
2. Create a **service account** and download its JSON key as `service-account.json` in the project folder. It is already in `.gitignore`.
3. In Google Calendar, open the calendar's settings, share it with the service account's email address, and choose **Make changes to events**.
4. Copy the **Calendar ID** from the same settings page.
5. In `.env`, set `CALENDAR_BACKEND=google` and `GOOGLE_CALENDAR_ID=...`.

**Twilio WhatsApp (sandbox)**
1. In the Twilio console, open the **WhatsApp sandbox** and join it from your phone.
2. Start the server and a tunnel:
   ```bash
   uvicorn booking_agent.main:app --port 8000
   ngrok http 8000
   ```
3. In the sandbox settings, set **When a message comes in** to `https://<your-ngrok-address>/whatsapp` (method POST).
4. In `.env`, set `TWILIO_AUTH_TOKEN` and `PUBLIC_URL=https://<your-ngrok-address>`, then restart the server.
5. Send a WhatsApp message to the sandbox number.

## Limitations and next steps

This is a working prototype, not a finished product. These are the honest gaps:

- **Conversations are kept in memory**, so they are forgotten when the server restarts. Bookings are safe in Google Calendar. Next step: store conversations in Redis or SQLite.
- **The reply happens inside the webhook request.** Twilio waits about 15 seconds, which is enough for normal conversations. For heavier use, the reply should be sent afterwards through the Twilio REST API.
- **There is no reminder message** the day before. Next step: a daily job that sends WhatsApp reminders, which needs approved WhatsApp templates in production.
- **There is one calendar per business.** Next step: several staff members, each with their own calendar.
- **There is no booking log.** Next step: a Google Sheet or dashboard of bookings, cancellations and no-shows, to measure whether the agent saves staff time.

## How this was built

See [AI_DISCLOSURE.md](AI_DISCLOSURE.md).

## Author

**Lucrezia Caleo**: [GitHub](https://github.com/lucreziacaleo6-droid)

