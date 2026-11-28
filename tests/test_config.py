from bot.config import load_settings


def test_load_settings_reads_env_and_defaults(monkeypatch):
    monkeypatch.setenv("VERIFY_TOKEN", "tok")
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.delenv("HISTORY_LIMIT", raising=False)
    s = load_settings(env_file=None)
    assert s.verify_token == "tok"
    assert s.llm_provider == "claude"
    assert s.history_limit == 20
    assert s.pause_hours == 4
