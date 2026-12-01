"""Settings read from environment variables (or a .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: str | Path = ".env") -> None:
    """Minimal .env reader: KEY=value lines, # comments. Real environment variables win."""
    file = Path(path)
    if not file.exists():
        return
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    anthropic_model: str
    business_file: str
    calendar_backend: str  # "memory" or "google"
    google_calendar_id: str
    google_credentials_file: str
    twilio_auth_token: str
    public_url: str

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv()
        return cls(
            anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
            business_file=os.getenv("BUSINESS_FILE", "business.json"),
            calendar_backend=os.getenv("CALENDAR_BACKEND", "memory").lower(),
            google_calendar_id=os.getenv("GOOGLE_CALENDAR_ID", ""),
            google_credentials_file=os.getenv("GOOGLE_CREDENTIALS_FILE", "service-account.json"),
            twilio_auth_token=os.getenv("TWILIO_AUTH_TOKEN", ""),
            public_url=os.getenv("PUBLIC_URL", "").rstrip("/"),
        )
