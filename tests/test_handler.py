from datetime import datetime, timedelta

import pytest

from bot.handler import MSG_PEDIDO_OK, handle
from bot.history import History
from bot.llm import FakeProvider
from bot.whatsapp import Incoming, Outgoing

OWNER = "5511000000000"
CLIENTE = "5511999990000"
NOW = datetime(2026, 1, 1, 20, 0)
_ids = iter(range(10_000))


def text(body, frm=CLIENTE, msg_id=None):
    return Incoming(id=msg_id or f"wamid.{next(_ids)}", from_=frm, type="text", text=body)


def audio(frm=CLIENTE):
    return Incoming(id=f"wamid.{next(_ids)}", from_=frm, type="audio", text=None)


@pytest.fixture
def history(tmp_path):
    return History(str(tmp_path / "t.db"))


@pytest.fixture
def run(history, make_settings):
    settings = make_settings(owner_number=OWNER)

    def _run(msg, llm, now=NOW):
        return handle(msg, history=history, llm=llm, system_prompt="SYS", settings=settings, now=now)

    return _run


def test_normal_reply_saves_history(run, history):
    out = run(text("que horas abre?"), FakeProvider("abrimos às 18h"))
    assert out == [Outgoing(CLIENTE, "abrimos às 18h")]
    assert [(m.role, m.text) for m in history.recent(CLIENTE, 20)] == [
        ("user", "que horas abre?"),
        ("assistant", "abrimos às 18h"),
    ]


def test_llm_receives_system_prompt_and_history(run):
    llm = FakeProvider("ok")
    run(text("oi"), llm)
    run(text("tem pizza?"), llm)
    system, msgs = llm.calls[-1]
    assert system == "SYS"
    assert [m.text for m in msgs] == ["oi", "ok", "tem pizza?"]


def test_duplicate_id_ignored(run):
    llm = FakeProvider("oi!")
    assert run(text("oi", msg_id="wamid.DUP"), llm) != []
    assert run(text("oi", msg_id="wamid.DUP"), llm) == []
    assert len(llm.calls) == 1


def test_handoff_pauses_and_notifies_owner(run, history):
    out = run(text("quero falar com alguém"), FakeProvider("[HUMANO]"))
    assert [o.to for o in out] == [CLIENTE, OWNER]
    assert "[HUMANO]" not in out[0].text
    assert "quero falar com alguém" in out[1].text and CLIENTE in out[1].text
    assert history.is_paused(CLIENTE, NOW + timedelta(hours=3))
    assert not history.is_paused(CLIENTE, NOW + timedelta(hours=5))


def test_paused_customer_gets_no_reply_but_is_recorded(run, history):
    run(text("quero falar com alguém"), FakeProvider("[HUMANO]"))
    llm = FakeProvider("não devia ser chamado")
    assert run(text("alô?"), llm) == []
    assert llm.calls == []
    assert history.recent(CLIENTE, 20)[-1].text == "alô?"


def test_pause_ends_and_bot_answers_again(run):
    run(text("quero falar com alguém"), FakeProvider("[HUMANO]"))
    out = run(text("oi de novo"), FakeProvider("oi!"), now=NOW + timedelta(hours=5))
    assert out == [Outgoing(CLIENTE, "oi!")]


def test_owner_resume_command(run, history):
    run(text("quero falar com alguém"), FakeProvider("[HUMANO]"))
    out = run(text(f"/voltar {CLIENTE}", frm=OWNER), FakeProvider("x"))
    assert not history.is_paused(CLIENTE, NOW)
    assert len(out) == 1 and out[0].to == OWNER and CLIENTE in out[0].text


def test_depois_do_voltar_ia_comeca_do_zero(run):
    # Bug real: o histórico cheio de "vou chamar alguém" fazia a IA chamar o dono de novo.
    run(text("quanto é a calabresa?"), FakeProvider("R$ 49,90"))
    run(text("quero falar com alguém"), FakeProvider("[HUMANO]"))
    run(text("voltou?"), FakeProvider("x"))  # pausado: só registra
    run(text(f"/voltar {CLIENTE}", frm=OWNER), FakeProvider("x"))
    llm = FakeProvider("Olá!")
    assert run(text("oi tudo bem"), llm) == [Outgoing(CLIENTE, "Olá!")]
    assert [m.text for m in llm.calls[-1][1]] == ["oi tudo bem"]


def test_pausa_que_expira_nao_mostra_conversa_de_antes_do_humano(run):
    run(text("quanto é a calabresa?"), FakeProvider("R$ 49,90"))
    run(text("quero falar com alguém"), FakeProvider("[HUMANO]"))
    run(text("ainda aí?"), FakeProvider("x"))  # pausado
    llm = FakeProvider("Oi!")
    run(text("oi"), llm, now=NOW + timedelta(hours=5))
    assert [m.text for m in llm.calls[-1][1]] == ["ainda aí?", "oi"]


RESUMO = "Meia calabresa/meia mussarela R$ 49,90 + entrega R$ 6,00 = R$ 55,90. Rua Joana 10. Pix."


def test_pedido_fechado_vai_pro_dono_e_confirma_pro_cliente(run):
    out = run(text("sim, pode confirmar"), FakeProvider(f"[PEDIDO]\n{RESUMO}"))
    assert [o.to for o in out] == [CLIENTE, OWNER]
    assert out[0].text == MSG_PEDIDO_OK
    assert "[PEDIDO]" not in out[1].text
    assert RESUMO in out[1].text and CLIENTE in out[1].text


def test_pedido_nao_pausa_e_ia_lembra_que_enviou(run, history):
    run(text("sim, pode confirmar"), FakeProvider(f"[PEDIDO] {RESUMO}"))
    assert not history.is_paused(CLIENTE, NOW)
    llm = FakeProvider("Sim, pode pagar na entrega.")
    assert run(text("posso pagar na entrega?"), llm) == [Outgoing(CLIENTE, "Sim, pode pagar na entrega.")]
    historico = " ".join(m.text for m in llm.calls[-1][1])
    assert RESUMO in historico and "[PEDIDO]" not in historico


def test_pedido_sem_dono_configurado_so_confirma_cliente(history, make_settings):
    settings = make_settings(owner_number="")
    out = handle(text("sim"), history=history, llm=FakeProvider(f"[PEDIDO] {RESUMO}"),
                 system_prompt="SYS", settings=settings, now=NOW)
    assert out == [Outgoing(CLIENTE, MSG_PEDIDO_OK)]


def test_alerta_de_pedido_traz_comandos_prontos(run):
    out = run(text("sim"), FakeProvider(f"[PEDIDO] {RESUMO}"))
    assert f"/ok {CLIENTE}" in out[1].text and f"/msg {CLIENTE}" in out[1].text


def test_dono_confirma_pedido_com_tempo(run, history):
    out = run(text(f"/ok {CLIENTE} 40 min", frm=OWNER), FakeProvider(RuntimeError("não chama IA")))
    assert out[0] == Outgoing(CLIENTE, "Pedido confirmado! ✅ Previsão de entrega: 40 min.")
    assert out[1].to == OWNER and CLIENTE in out[1].text
    assert history.recent(CLIENTE, 20)[-1].text == out[0].text  # IA sabe o que a loja disse


def test_dono_manda_mensagem_livre_pro_cliente(run, history):
    out = run(text(f"/msg {CLIENTE} Oi! Acabou a calabresa, pode ser portuguesa?", frm=OWNER),
              FakeProvider("x"))
    assert out[0] == Outgoing(CLIENTE, "Oi! Acabou a calabresa, pode ser portuguesa?")
    assert out[1].to == OWNER
    assert history.recent(CLIENTE, 20)[-1].role == "assistant"


def test_comando_do_dono_incompleto_mostra_ajuda(run):
    out = run(text(f"/ok {CLIENTE}", frm=OWNER), FakeProvider("x"))
    assert len(out) == 1 and out[0].to == OWNER
    assert "/ok" in out[0].text and "/msg" in out[0].text and "/voltar" in out[0].text


def test_owner_other_messages_ignored(run):
    llm = FakeProvider("x")
    assert run(text("bom dia", frm=OWNER), llm) == []
    assert llm.calls == []


def test_non_text_does_not_call_llm(run):
    llm = FakeProvider(RuntimeError("não devia chamar"))
    out = run(audio(), llm)
    assert len(out) == 1 and out[0].to == CLIENTE and "só consigo ler" in out[0].text
    assert llm.calls == []


def test_llm_error_notifies_both(run):
    out = run(text("oi"), FakeProvider(RuntimeError("503 lotado")))
    assert [o.to for o in out] == [CLIENTE, OWNER]
    assert "probleminha" in out[0].text


def test_long_reply_is_split(run):
    out = run(text("me conta tudo"), FakeProvider("a" * 5000))
    assert len(out) == 2 and all(o.to == CLIENTE for o in out)


def test_no_owner_configured_still_answers_customer(history, make_settings):
    settings = make_settings(owner_number="")
    out = handle(text("quero um humano"), history=history, llm=FakeProvider("[HUMANO]"),
                 system_prompt="SYS", settings=settings, now=NOW)
    assert [o.to for o in out] == [CLIENTE]
