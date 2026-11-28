from bot.loja import build_system_prompt, load_loja


def test_load_loja_reads_fields():
    loja = load_loja("loja.yaml")
    assert loja.nome == "Pizzaria do Bairro"
    assert len(loja.produtos) == 4
    assert loja.faq[0]["pergunta"] == "Vocês entregam?"


def test_prompt_contains_store_data_and_rules():
    loja = load_loja("loja.yaml")
    p = build_system_prompt(loja)
    assert loja.nome in p and loja.horario in p
    assert "Pizza portuguesa" in p
    assert "[HUMANO]" in p
    assert "não invente" in p.lower()


def test_prompt_ensina_a_fechar_pedido():
    p = build_system_prompt(load_loja("loja.yaml"))
    assert "[PEDIDO]" in p
    assert "área de entrega" in p  # a IA não decide se o endereço está no raio
    assert "uma coisa por vez" in p  # conversa, não formulário
