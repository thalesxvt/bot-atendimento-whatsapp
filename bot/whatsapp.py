"""Ponte com o WhatsApp Cloud API: entender o que a Meta manda e enviar respostas."""
from dataclasses import dataclass

import httpx

from bot.config import Settings

WHATSAPP_LIMIT = 4096  # máximo de caracteres numa mensagem de texto


@dataclass
class Incoming:
    id: str            # id único da mensagem (wamid...), usado pra ignorar repetidas
    from_: str         # número do cliente (só dígitos, com DDI)
    type: str          # "text", "audio", "image", "sticker"...
    text: str | None   # conteúdo, só quando type == "text"


@dataclass
class Outgoing:
    to: str
    text: str


def parse_webhook(payload: dict) -> list[Incoming]:
    """Extrai as mensagens recebidas do JSON do webhook.
    Avisos de status (entregue, lido) e qualquer coisa estranha viram lista vazia."""
    result: list[Incoming] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:
                msg_type = msg.get("type", "unknown")
                text = (msg.get("text") or {}).get("body") if msg_type == "text" else None
                result.append(Incoming(id=msg["id"], from_=msg["from"], type=msg_type, text=text))
    return result


def split_text(text: str, limit: int = WHATSAPP_LIMIT) -> list[str]:
    """Quebra um texto longo em pedaços de até `limit` caracteres, de preferência num espaço."""
    parts: list[str] = []
    while len(text) > limit:
        cut = max(text.rfind(" ", 0, limit + 1), text.rfind("\n", 0, limit + 1))
        if cut <= 0:  # nenhuma quebra boa: corta seco no limite
            parts.append(text[:limit])
            text = text[limit:]
        else:
            parts.append(text[:cut].rstrip())
            text = text[cut + 1:].lstrip()
    if text.strip():
        parts.append(text.strip() if parts else text)
    return [p for p in parts if p]


class WhatsAppClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None):
        self.url = (
            f"https://graph.facebook.com/{settings.graph_api_version}/{settings.phone_number_id}/messages"
        )
        self.headers = {"Authorization": f"Bearer {settings.whatsapp_token}"}
        self.http = http or httpx.Client(timeout=15)

    def send(self, out: Outgoing) -> None:
        resp = self.http.post(
            self.url,
            headers=self.headers,
            json={
                "messaging_product": "whatsapp",
                "to": out.to,
                "type": "text",
                "text": {"body": out.text},
            },
        )
        resp.raise_for_status()  # erro da Meta (token vencido, número não cadastrado...) vira exceção
