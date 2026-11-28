"""O coração do bot: decide o que fazer com cada mensagem recebida.

Não acessa rede nem relógio sozinho: recebe tudo por parâmetro.
Por isso dá pra testar cada regra com um provedor falso e um horário fixo."""
import logging
from datetime import datetime, timedelta

from bot.config import Settings
from bot.history import History
from bot.llm import LLMProvider
from bot.whatsapp import Incoming, Outgoing, split_text

log = logging.getLogger(__name__)

HANDOFF_TOKEN = "[HUMANO]"
MSG_SO_TEXTO = "Por enquanto só consigo ler mensagens de texto 🙂 Pode escrever sua dúvida?"
MSG_HANDOFF = "Vou chamar alguém da equipe pra te ajudar, só um instante!"
MSG_ERRO = "Tive um probleminha aqui, já te respondo!"
RESUME_COMMAND = "/voltar"
CONFIRM_COMMAND = "/ok"
MESSAGE_COMMAND = "/msg"
OWNER_HELP = (
    "Comandos:\n"
    "/ok <numero> <tempo> → confirma o pedido (ex.: /ok 5511999999999 40 min)\n"
    "/msg <numero> <texto> → manda uma mensagem pro cliente\n"
    "/voltar <numero> → reativa o bot pra esse cliente"
)
ORDER_TOKEN = "[PEDIDO]"
MSG_PEDIDO_OK = "Pedido enviado pra equipe! ✅ Já já confirmamos o endereço e o tempo de entrega."


def handle(
    msg: Incoming,
    *,
    history: History,
    llm: LLMProvider,
    system_prompt: str,
    settings: Settings,
    now: datetime,
) -> list[Outgoing]:
    owner = settings.owner_number

    # 1. Mensagem repetida (a Meta reenviou o webhook): ignora.
    if history.seen(msg.id):
        return []

    # 2. Mensagem do dono: só entende o comando /voltar <numero>.
    if owner and msg.from_ == owner:
        return _owner_command(msg, history, owner)

    # 3. Cliente pausado (um humano está atendendo): só registra.
    if history.is_paused(msg.from_, now):
        if msg.text:
            history.add(msg.from_, "user", msg.text)
        return []

    # 4. Áudio, foto, figurinha...: não chama a IA.
    if msg.type != "text" or not msg.text:
        return [Outgoing(msg.from_, MSG_SO_TEXTO)]

    # 5. Pergunta pra IA, com o histórico da conversa.
    history.add(msg.from_, "user", msg.text)
    try:
        reply = llm.reply(system_prompt, history.recent(msg.from_, settings.history_limit))
    except Exception:
        log.exception("Erro na IA atendendo %s", msg.from_)
        out = [Outgoing(msg.from_, MSG_ERRO)]
        if owner:
            out.append(Outgoing(owner, f"⚠️ Erro na IA ao atender {msg.from_}. Responda o cliente manualmente."))
        return out

    # 6. A IA pediu um humano: pausa o bot pra esse cliente e avisa o dono.
    if HANDOFF_TOKEN in reply:
        history.pause(msg.from_, now + timedelta(hours=settings.pause_hours))
        history.add(msg.from_, "assistant", MSG_HANDOFF)
        history.reset_context(msg.from_)  # quando o bot voltar, começa do zero
        out = [Outgoing(msg.from_, MSG_HANDOFF)]
        if owner:
            out.append(Outgoing(
                owner,
                f"🙋 Cliente {msg.from_} precisa de atendimento:\n\"{msg.text}\"\n\n"
                f"O bot fica pausado com ele por {settings.pause_hours}h. "
                f"Pra reativar antes: {RESUME_COMMAND} {msg.from_}",
            ))
        return out

    # 7. Pedido fechado: confirma pro cliente e manda o resumo pro dono. Não pausa.
    if ORDER_TOKEN in reply:
        resumo = reply.replace(ORDER_TOKEN, "").strip() or msg.text
        # Guarda o resumo no histórico pra IA saber que o pedido já foi enviado.
        history.add(msg.from_, "assistant", f"{MSG_PEDIDO_OK}\nResumo do pedido: {resumo}")
        out = [Outgoing(msg.from_, MSG_PEDIDO_OK)]
        if owner:
            out.append(Outgoing(
                owner,
                f"🍕 Novo pedido de {msg.from_}:\n{resumo}\n\n"
                f"Pra confirmar: {CONFIRM_COMMAND} {msg.from_} 40 min\n"
                f"Pra falar com ele: {MESSAGE_COMMAND} {msg.from_} <texto>",
            ))
        return out

    # 8. Caso normal: responde (quebrando se for longo) e guarda no histórico.
    history.add(msg.from_, "assistant", reply)
    return [Outgoing(msg.from_, part) for part in split_text(reply)]


def _owner_command(msg: Incoming, history: History, owner: str) -> list[Outgoing]:
    """Comandos que o dono manda do celular dele. O número do bot não funciona no app
    do WhatsApp, então é por aqui que a loja fala com o cliente."""
    text = (msg.text or "").strip()
    if not text.startswith("/"):
        return []  # conversa normal do dono com o bot: ignora
    parts = text.split(maxsplit=2)
    cmd = parts[0].lower()
    customer = "".join(ch for ch in parts[1] if ch.isdigit()) if len(parts) > 1 else ""

    if cmd == RESUME_COMMAND and customer and len(parts) == 2:
        history.resume(customer)
        history.reset_context(customer)  # o que foi dito durante o atendimento humano não vai pra IA
        return [Outgoing(owner, f"✅ Bot reativado pra {customer}.")]

    if cmd in (CONFIRM_COMMAND, MESSAGE_COMMAND) and customer and len(parts) == 3:
        if cmd == CONFIRM_COMMAND:
            to_customer = f"Pedido confirmado! ✅ Previsão de entrega: {parts[2]}."
        else:
            to_customer = parts[2]
        history.add(customer, "assistant", to_customer)  # a IA fica sabendo o que a loja disse
        return [Outgoing(customer, to_customer), Outgoing(owner, f"✉️ Enviado pra {customer}.")]

    return [Outgoing(owner, OWNER_HELP)]
