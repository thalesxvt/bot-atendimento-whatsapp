from datetime import datetime, timedelta

from bot.history import History, Message


def make(tmp_path):
    return History(str(tmp_path / "t.db"))


def test_recent_returns_last_n_in_order(tmp_path):
    h = make(tmp_path)
    for i in range(25):
        h.add("551199", "user", f"m{i}")
    r = h.recent("551199", 20)
    assert len(r) == 20 and r[0].text == "m5" and r[-1].text == "m24"
    assert r[0] == Message(role="user", text="m5")


def test_recent_is_per_customer(tmp_path):
    h = make(tmp_path)
    h.add("551199", "user", "oi")
    h.add("552288", "user", "olá")
    assert [m.text for m in h.recent("551199", 20)] == ["oi"]


def test_seen_dedupes(tmp_path):
    h = make(tmp_path)
    assert h.seen("wamid.1") is False
    assert h.seen("wamid.1") is True


def test_pause_expires_and_resume(tmp_path):
    h = make(tmp_path)
    now = datetime(2026, 1, 1, 12)
    h.pause("551199", now + timedelta(hours=4))
    assert h.is_paused("551199", now + timedelta(hours=3))
    assert not h.is_paused("551199", now + timedelta(hours=5))
    h.pause("551199", now + timedelta(hours=4))
    h.resume("551199")
    assert not h.is_paused("551199", now)


def test_reset_context_esconde_mensagens_antigas_sem_apagar(tmp_path):
    h = make(tmp_path)
    h.add("551199", "user", "antiga")
    h.add("552288", "user", "outro cliente")
    h.reset_context("551199")
    h.add("551199", "user", "nova")
    assert [m.text for m in h.recent("551199", 20)] == ["nova"]
    assert [m.text for m in h.recent("552288", 20)] == ["outro cliente"]
    total = h.conn.execute("SELECT COUNT(*) FROM messages WHERE phone = '551199'").fetchone()[0]
    assert total == 2  # continua guardada, só não vai pra IA


def test_reset_context_sobrevive_reabrir(tmp_path):
    h = make(tmp_path)
    h.add("551199", "user", "antiga")
    h.reset_context("551199")
    assert make(tmp_path).recent("551199", 20) == []


def test_data_survives_reopen(tmp_path):
    h = make(tmp_path)
    h.add("551199", "user", "oi")
    h2 = make(tmp_path)
    assert len(h2.recent("551199", 20)) == 1
