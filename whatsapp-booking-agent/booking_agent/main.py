"""Entry point for the real server: uvicorn booking_agent.main:app --port 8000"""

import logging

from .app import build_agent, create_app
from .config import Settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = Settings.from_env()
app = create_app(build_agent(settings), settings.twilio_auth_token, settings.public_url)
