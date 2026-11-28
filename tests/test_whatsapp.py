import json

import httpx

from bot.whatsapp import Incoming, Outgoing, WhatsAppClient, parse_webhook, split_text


def test_parse_text(load):
    [m] = parse_webhook(load("webhook_text.json"))
    assert m == Incoming(id="wamid.TEXTO001", from_="5511999990000", type="text", text="oi")


def test_parse_audio_has_no_text(load):
    [m] = parse_webhook(load("webhook_audio.json"))
    assert m.type == "audio" and m.text is None


def test_parse_status_is_empty(load):
    assert parse_webhook(load("webhook_status.json")) == []


def test_parse_garbage_is_empty():
    assert parse_webhook({}) == []
    assert parse_webhook({"entry": [{"changes": [{"value": None}]}]}) == []


def test_split_text_hard_limit():
    parts = split_text("a" * 9000)
    assert len(parts) == 3 and all(len(p) <= 4096 for p in parts)
    assert "".join(parts) == "a" * 9000


def test_split_text_prefers_spaces():
    parts = split_text("palavra " * 10, limit=20)
    assert all(len(p) <= 20 for p in parts)
    assert all(not p.startswith(" ") and "palavr " not in p for p in parts)
    assert " ".join(parts).split() == ["palavra"] * 10


def test_split_text_short_and_empty():
    assert split_text("oi") == ["oi"]
    assert split_text("") == []


def test_send_posts_to_graph_api(make_settings):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers["Authorization"]
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"messages": [{"id": "wamid.X"}]})

    s = make_settings(graph_api_version="v23.0", phone_number_id="123", whatsapp_token="wa-token")
    client = WhatsAppClient(s, http=httpx.Client(transport=httpx.MockTransport(handler)))
    client.send(Outgoing(to="5511999990000", text="olá"))

    assert captured["url"] == "https://graph.facebook.com/v23.0/123/messages"
    assert captured["auth"] == "Bearer wa-token"
    assert captured["body"] == {
        "messaging_product": "whatsapp",
        "to": "5511999990000",
        "type": "text",
        "text": {"body": "olá"},
    }
