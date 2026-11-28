import pytest

from bot.history import Message
from bot.llm import ClaudeProvider, FakeProvider, GeminiProvider, get_provider, normalize


def test_get_provider_selects_by_name(make_settings):
    assert isinstance(get_provider(make_settings(llm_provider="gemini")), GeminiProvider)
    assert isinstance(get_provider(make_settings(llm_provider="claude")), ClaudeProvider)
    with pytest.raises(ValueError):
        get_provider(make_settings(llm_provider="xyz"))


def test_fake_provider():
    assert FakeProvider("oi").reply("sys", []) == "oi"
    with pytest.raises(RuntimeError):
        FakeProvider(RuntimeError("caiu")).reply("sys", [])


def test_normalize_starts_with_user_and_merges_same_role():
    msgs = [
        Message("assistant", "resposta antiga"),
        Message("user", "oi"),
        Message("user", "tem pizza?"),
        Message("assistant", "tem sim"),
    ]
    assert normalize(msgs) == [
        Message("user", "oi\ntem pizza?"),
        Message("assistant", "tem sim"),
    ]
