from conftest import FakeClaude, text_block
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from booking_agent.agent import BookingAgent
from booking_agent.app import create_app

TOKEN = "test-auth-token"
PUBLIC_URL = "https://example.ngrok.app"
FORM = {"From": "whatsapp:+393331111111", "Body": "Ciao", "To": "whatsapp:+14155238886"}


def make_client(business, tools, token="", reply="Ciao! Vuoi prenotare?"):
    agent = BookingAgent(FakeClaude([("end_turn", [text_block(reply)])]), "test-model", business, tools)
    return TestClient(create_app(agent, twilio_auth_token=token, public_url=PUBLIC_URL)), agent


def test_health(business, tools):
    client, _ = make_client(business, tools)
    assert client.get("/health").json() == {"status": "ok"}


def test_reply_is_twiml(business, tools):
    client, _ = make_client(business, tools, reply="Prenotato per <mercoledì> & grazie")
    response = client.post("/whatsapp", data=FORM)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    # Special characters are escaped so the XML stays valid.
    assert "<Message>Prenotato per &lt;mercoledì&gt; &amp; grazie</Message>" in response.text


def test_valid_signature_is_accepted(business, tools):
    client, _ = make_client(business, tools, token=TOKEN)
    signature = RequestValidator(TOKEN).compute_signature(f"{PUBLIC_URL}/whatsapp", FORM)
    response = client.post("/whatsapp", data=FORM, headers={"X-Twilio-Signature": signature})
    assert response.status_code == 200


def test_missing_or_wrong_signature_is_rejected(business, tools):
    client, agent = make_client(business, tools, token=TOKEN)
    assert client.post("/whatsapp", data=FORM).status_code == 403
    assert client.post("/whatsapp", data=FORM, headers={"X-Twilio-Signature": "fake"}).status_code == 403
    assert agent.histories == {}  # Claude was never called


def test_media_only_message_gets_a_polite_answer(business, tools):
    client, agent = make_client(business, tools)
    response = client.post("/whatsapp", data={**FORM, "Body": ""})
    assert "only read text" in response.text
    assert agent.histories == {}
