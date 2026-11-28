"""Servidor web: recebe os webhooks do WhatsApp e responde em segundo plano.

Rodar:  uvicorn bot.main:build_app --factory --port 8000
"""
import hashlib
import hmac
import json
import logging
from datetime import datetime

from fastapi import BackgroundTasks, FastAPI, Request, Response
from fastapi.responses import PlainTextResponse

from bot.config import Settings
from bot.handler import handle
from bot.history import History
from bot.llm import LLMProvider
from bot.whatsapp import parse_webhook

log = logging.getLogger("bot")


def _valid_signature(body: bytes, header: str | None, secret: str) -> bool:
    """A Meta assina cada webhook com o App Secret (HMAC-SHA256). Confere a assinatura."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def create_app(*, settings: Settings, history: History, llm: LLMProvider, wa_client, system_prompt: str) -> FastAPI:
    app = FastAPI(title="Bot de atendimento")

    def process(payload: dict) -> None:
        # Resumo do que chegou (sem conteúdo): ajuda a entender webhooks que não viram mensagem.
        for entry in payload.get("entry") or []:
            for change in entry.get("changes") or []:
                value = change.get("value") or {}
                log.info("webhook: field=%s value_keys=%s", change.get("field"), sorted(value))
                for st in value.get("statuses") or []:
                    # "failed" traz o motivo em errors (ex.: número fora da lista de teste)
                    log.info("status: %s para %s errors=%s", st.get("status"), st.get("recipient_id"), st.get("errors"))
        for msg in parse_webhook(payload):
            try:
                outgoing = handle(msg, history=history, llm=llm, system_prompt=system_prompt,
                                  settings=settings, now=datetime.now())
            except Exception:
                log.exception("Erro processando mensagem %s", msg.id)
                continue
            for out in outgoing:
                try:
                    wa_client.send(out)
                    log.info("-> %s: %s", out.to, out.text[:80])
                except Exception:
                    log.exception("Falha ao enviar para %s", out.to)

    @app.get("/")
    def health():
        return {"status": "ok"}

    @app.get("/webhook")
    def verify(request: Request):
        """A Meta chama isso uma vez, ao configurar o webhook, pra confirmar que o servidor é seu."""
        p = request.query_params
        if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == settings.verify_token:
            return PlainTextResponse(p.get("hub.challenge", ""))
        return Response(status_code=403)

    @app.post("/webhook")
    async def receive(request: Request, background: BackgroundTasks):
        body = await request.body()
        if settings.app_secret and not _valid_signature(
            body, request.headers.get("X-Hub-Signature-256"), settings.app_secret
        ):
            log.warning("Webhook com assinatura inválida recusado")
            return Response(status_code=403)
        try:
            payload = json.loads(body)
        except ValueError:
            return Response(status_code=200)  # lixo: ignora, mas não faz a Meta reenviar
        # Responde 200 na hora; a IA pode demorar, e a Meta reenvia se esperar demais.
        background.add_task(process, payload)
        return Response(status_code=200)

    return app


def build_app() -> FastAPI:
    """Monta o app com as dependências de verdade (usado pelo uvicorn --factory)."""
    from bot.config import load_settings
    from bot.llm import get_provider
    from bot.loja import build_system_prompt, load_loja
    from bot.whatsapp import WhatsAppClient

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_settings()
    if not settings.app_secret:
        log.warning("APP_SECRET vazio: qualquer um que souber a URL pode chamar o webhook.")
    return create_app(
        settings=settings,
        history=History(settings.db_path),
        llm=get_provider(settings),
        wa_client=WhatsAppClient(settings),
        system_prompt=build_system_prompt(load_loja("loja.yaml")),
    )
