import pytest

from bot.config import Settings


def _make_settings(**overrides) -> Settings:
    base = dict(
        whatsapp_token="wa-token",
        phone_number_id="123",
        verify_token="tok",
        owner_number="5511000000000",
        llm_provider="gemini",
        gemini_api_key="fake-gemini",
        anthropic_api_key="fake-claude",
        db_path=":memory:",
    )
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def make_settings():
    return _make_settings
