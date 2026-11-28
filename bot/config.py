"""Configurações do bot, lidas de variáveis de ambiente (arquivo .env)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class Settings:
    whatsapp_token: str = ""
    phone_number_id: str = ""
    verify_token: str = ""
    graph_api_version: str = "v23.0"
    owner_number: str = ""
    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"
    db_path: str = "bot.db"
    history_limit: int = 20
    pause_hours: int = 4
    app_secret: str = ""


def load_settings(env_file: str | None = ".env") -> Settings:
    """Lê o .env (se existir) e monta as Settings. Campos vazios usam o padrão."""
    if env_file:
        load_dotenv(env_file)
    defaults = Settings()
    values = {}
    for name, default in vars(defaults).items():
        raw = os.getenv(name.upper())
        if raw is None or raw == "":
            values[name] = default
        else:
            values[name] = type(default)(raw)
    return Settings(**values)
