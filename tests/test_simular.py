from datetime import datetime

from bot.history import History
from bot.llm import FakeProvider
from bot.simular import CLIENTE, DONO, MSG_PAUSADO, Simulador, to_incoming
from bot.whatsapp import Outgoing


def test_texto_vira_mensagem_do_cliente():
    msg = to_incoming("qual o horário?")
    assert (msg.from_, msg.type, msg.text) == (CLIENTE, "text", "qual o horário?")


def test_audio_simulado():
    msg = to_incoming("/audio")
    assert (msg.from_, msg.type, msg.text) == (CLIENTE, "audio", None)


def test_mensagem_do_dono():
    msg = to_incoming("/dono /voltar " + CLIENTE)
    assert (msg.from_, msg.type, msg.text) == (DONO, "text", "/voltar " + CLIENTE)


def test_linha_vazia_e_ignorada():
    assert to_incoming("   ") is None


def test_ids_sao_unicos():
    assert to_incoming("oi").id != to_incoming("oi").id


def test_formatar_separa_cliente_e_dono():
    assert Simulador.formatar(Outgoing(CLIENTE, "Olá!")) == "🤖 → cliente: Olá!"
    assert Simulador.formatar(Outgoing(DONO, "Alerta")) == "📲 → dono: Alerta"


def make_sim(tmp_path, make_settings, answer):
    return Simulador(
        settings=make_settings(),
        history=History(str(tmp_path / "sim.db")),
        llm=FakeProvider(answer),
        system_prompt="SYS",
        now=lambda: datetime(2026, 1, 1, 20, 0),
    )


def test_conversa_normal(tmp_path, make_settings):
    sim = make_sim(tmp_path, make_settings, "Abrimos às 18h.")
    assert sim.enviar("qual o horário?") == ["🤖 → cliente: Abrimos às 18h."]


def test_pedido_de_humano_avisa_o_dono_e_voltar_reativa(tmp_path, make_settings):
    sim = make_sim(tmp_path, make_settings, "[HUMANO]")
    linhas = sim.enviar("quero falar com alguém")
    assert any(l.startswith("🤖 → cliente:") for l in linhas)
    assert any(l.startswith("📲 → dono:") for l in linhas)
    assert sim.enviar("oi?") == [MSG_PAUSADO]  # pausado: bot fica quieto, simulador explica
    assert sim.enviar(f"/dono /voltar {CLIENTE}") == [f"📲 → dono: ✅ Bot reativado pra {CLIENTE}."]
