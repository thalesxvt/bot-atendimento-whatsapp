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


import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def load():
    def _load(name: str) -> dict:
        return json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return _load
