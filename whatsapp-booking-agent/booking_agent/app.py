"""The web server Twilio talks to.

When a customer sends a WhatsApp message, Twilio sends it here as a web
request (a "webhook"). We get the agent's reply and send it back in TwiML,
the small XML format Twilio uses, and Twilio delivers it on WhatsApp.

Run it with:  uvicorn booking_agent.main:app --port 8000
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

from .agent import BookingAgent
from .business import load_business
from .calendars import GoogleCalendar, MemoryCalendar
from .config import Settings
from .tools import BookingTools

log = logging.getLogger(__name__)

WHATSAPP_MAX_CHARS = 1600  # Twilio's limit for one WhatsApp message


def build_agent(settings: Settings, client=None) -> BookingAgent:
    business = load_business(settings.business_file)
    if settings.calendar_backend == "google":
        if not settings.google_calendar_id:
            raise RuntimeError("CALENDAR_BACKEND=google needs GOOGLE_CALENDAR_ID")
        calendar = GoogleCalendar(settings.google_calendar_id, settings.google_credentials_file)
    else:
        calendar = MemoryCalendar()
    if client is None:
        import anthropic

        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    return BookingAgent(client, settings.anthropic_model, business, BookingTools(business, calendar))


def twiml(text: str) -> Response:
    response = MessagingResponse()
    response.message(text[:WHATSAPP_MAX_CHARS])
    return Response(content=str(response), media_type="application/xml")


def create_app(agent: BookingAgent, twilio_auth_token: str = "", public_url: str = "") -> FastAPI:
    app = FastAPI(title="WhatsApp Booking Agent")
    validator = RequestValidator(twilio_auth_token) if twilio_auth_token else None
    if validator is None:
        log.warning("TWILIO_AUTH_TOKEN is not set: incoming requests are NOT verified. Use only for local testing.")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/whatsapp")
    async def whatsapp(request: Request) -> Response:
        form = dict(await request.form())

        # Check the request really comes from Twilio, so nobody else can book through this URL.
        if validator is not None:
            # Behind a tunnel or proxy (ngrok, Render...) the URL Twilio signed is the public one.
            url = f"{public_url}{request.url.path}" if public_url else str(request.url)
            signature = request.headers.get("X-Twilio-Signature", "")
            if not validator.validate(url, form, signature):
                raise HTTPException(status_code=403, detail="invalid Twilio signature")

        phone = str(form.get("From", ""))
        text = str(form.get("Body", "")).strip()
        if not phone:
            raise HTTPException(status_code=400, detail="missing From")
        if not text:
            return twiml("Sorry, I can only read text messages. What would you like to book?")

        # agent.reply is ordinary blocking code, so run it in a worker thread.
        answer = await run_in_threadpool(agent.reply, phone, text)
        return twiml(answer)

    return app
