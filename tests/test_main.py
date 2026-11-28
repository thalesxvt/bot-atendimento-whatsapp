import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from bot.history import History
from bot.llm import FakeProvider
from bot.main import create_app


class FakeWhatsApp:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def send(self, out):
        if self.fail:
            raise RuntimeError("meta fora do ar")
        self.sent.append(out)


def sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def setup(tmp_path, make_settings):
    def _setup(app_secret="", wa=None, llm=None):
        wa = wa or FakeWhatsApp()
        app = create_app(
            settings=make_settings(verify_token="tok", app_secret=app_secret),
            history=History(str(tmp_path / "t.db")),
            llm=llm or FakeProvider("olá! abrimos às 18h"),
            wa_client=wa,
            system_prompt="SYS",
        )
        return TestClient(app), wa
    return _setup


def test_verify_ok(setup):
    client, _ = setup()
    r = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "tok", "hub.challenge": "123"})
    assert r.status_code == 200 and r.text == "123"


def test_verify_bad(setup):
    client, _ = setup()
    r = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "1"})
    assert r.status_code == 403


def test_post_status_200(setup, load):
    client, wa = setup()
    assert client.post("/webhook", json=load("webhook_status.json")).status_code == 200
    assert wa.sent == []


def test_post_text_sends_reply(setup, load):
    client, wa = setup()
    assert client.post("/webhook", json=load("webhook_text.json")).status_code == 200
    assert len(wa.sent) == 1 and wa.sent[0].text == "olá! abrimos às 18h"


def test_send_failure_does_not_break_server(setup, load):
    client, _ = setup(wa=FakeWhatsApp(fail=True))
    assert client.post("/webhook", json=load("webhook_text.json")).status_code == 200


def test_invalid_json_returns_200_and_sends_nothing(setup):
    client, wa = setup()
    r = client.post("/webhook", content=b"isso nao e json", headers={"content-type": "application/json"})
    assert r.status_code == 200 and wa.sent == []


def test_signature_required_when_secret_set(setup, load):
    client, wa = setup(app_secret="segredo")
    body = json.dumps(load("webhook_text.json")).encode()
    r = client.post("/webhook", content=body, headers={"content-type": "application/json",
                                                        "X-Hub-Signature-256": "sha256=errada"})
    assert r.status_code == 403 and wa.sent == []
    r = client.post("/webhook", content=body, headers={"content-type": "application/json",
                                                        "X-Hub-Signature-256": sign(body, "segredo")})
    assert r.status_code == 200 and len(wa.sent) == 1


def test_health(setup):
    client, _ = setup()
    assert client.get("/").json() == {"status": "ok"}
