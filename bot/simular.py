"""Simulador: conversa com o bot pelo terminal, sem WhatsApp nem Meta.

Usa as mesmas regras (handler), a mesma IA e a mesma memória do bot de verdade.
Só troca o WhatsApp por digitar e imprimir.

Rodar:  python -m bot.simular

Comandos:
  qualquer texto        você fala como cliente
  /audio                simula o cliente mandando um áudio
  /dono <texto>         você fala como dono (ex.: /dono /voltar 5511900000001)
  /sair                 encerra
"""
import sys
import uuid
from dataclasses import replace
from datetime import datetime
from typing import Callable

from bot.config import Settings
from bot.handler import handle
from bot.history import History
from bot.llm import LLMProvider
from bot.whatsapp import Incoming, Outgoing

CLIENTE = "5511900000001"  # números de mentira, só existem no simulador
DONO = "5511900000002"
DB_SIMULADOR = "simulador.db"  # separado do bot.db pra não misturar com conversas reais
MSG_PAUSADO = f"(bot pausado com esse cliente: ele chamou um humano. Pra reativar: /dono /voltar {CLIENTE})"


def to_incoming(linha: str) -> Incoming | None:
    """Transforma o que você digitou numa mensagem igual à que viria do WhatsApp."""
    linha = linha.strip()
    if not linha:
        return None
    msg_id = f"sim.{uuid.uuid4().hex}"
    if linha == "/audio":
        return Incoming(id=msg_id, from_=CLIENTE, type="audio", text=None)
    if linha.startswith("/dono "):
        return Incoming(id=msg_id, from_=DONO, type="text", text=linha.removeprefix("/dono ").strip())
    return Incoming(id=msg_id, from_=CLIENTE, type="text", text=linha)


class Simulador:
    def __init__(self, *, settings: Settings, history: History, llm: LLMProvider,
                 system_prompt: str, now: Callable[[], datetime] = datetime.now):
        # O dono do simulador é sempre o número de mentira, não o do .env.
        self.settings = replace(settings, owner_number=DONO)
        self.history = history
        self.llm = llm
        self.system_prompt = system_prompt
        self.now = now

    @staticmethod
    def formatar(out: Outgoing) -> str:
        quem = "📲 → dono" if out.to == DONO else "🤖 → cliente"
        return f"{quem}: {out.text}"

    def enviar(self, linha: str) -> list[str]:
        """Processa uma linha digitada e devolve o que o bot "mandaria" no WhatsApp."""
        msg = to_incoming(linha)
        if msg is None:
            return []
        agora = self.now()
        saida = handle(msg, history=self.history, llm=self.llm, system_prompt=self.system_prompt,
                       settings=self.settings, now=agora)
        if not saida and msg.from_ == CLIENTE and self.history.is_paused(CLIENTE, agora):
            return [MSG_PAUSADO]  # no WhatsApp o silêncio é proposital; aqui explicamos
        return [self.formatar(o) for o in saida]


def main() -> None:
    from bot.config import load_settings
    from bot.llm import get_provider
    from bot.loja import build_system_prompt, load_loja

    sys.stdout.reconfigure(encoding="utf-8")  # acentos e emojis no terminal do Windows
    settings = load_settings()
    sim = Simulador(
        settings=settings,
        history=History(DB_SIMULADOR),
        llm=get_provider(settings),
        system_prompt=build_system_prompt(load_loja("loja.yaml")),
    )
    print(f"Simulador ({settings.llm_provider}). Você é o cliente {CLIENTE}.")
    print("Comandos: /audio, /dono <texto>, /sair\n")
    while True:
        try:
            linha = input("você: ")
        except (EOFError, KeyboardInterrupt):
            break
        if linha.strip() == "/sair":
            break
        for resposta in sim.enviar(linha):
            print(resposta)
        print()


if __name__ == "__main__":
    main()
