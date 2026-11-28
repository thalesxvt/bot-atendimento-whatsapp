"""Cérebro do bot: provedores de IA trocáveis (Gemini grátis, Claude, e um falso pra testes)."""
from typing import Protocol

from bot.config import Settings
from bot.history import Message

TIMEOUT_SECONDS = 30


class LLMProvider(Protocol):
    def reply(self, system: str, messages: list[Message]) -> str: ...


def normalize(messages: list[Message]) -> list[Message]:
    """Deixa a conversa no formato que as APIs exigem:
    começa com o cliente (user) e não tem duas falas seguidas do mesmo lado."""
    out: list[Message] = []
    for m in messages:
        if not out and m.role != "user":
            continue  # descarta respostas do bot antes da primeira fala do cliente
        if out and out[-1].role == m.role:
            out[-1] = Message(m.role, out[-1].text + "\n" + m.text)
        else:
            out.append(Message(m.role, m.text))
    return out


class FakeProvider:
    """Usado nos testes: devolve sempre a mesma resposta (ou levanta o erro dado)."""

    def __init__(self, answer: "str | Exception"):
        self.answer = answer
        self.calls: list[tuple[str, list[Message]]] = []

    def reply(self, system: str, messages: list[Message]) -> str:
        self.calls.append((system, messages))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class GeminiProvider:
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
        self._client = None

    def reply(self, system: str, messages: list[Message]) -> str:
        from google import genai
        from google.genai import types

        if self._client is None:
            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000),  # em ms
            )
        contents = [
            types.Content(
                role="model" if m.role == "assistant" else "user",  # Gemini chama o bot de "model"
                parts=[types.Part(text=m.text)],
            )
            for m in normalize(messages)
        ]
        resp = self._client.models.generate_content(
            model=self.model,
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=system),
        )
        return (resp.text or "").strip()


class ClaudeProvider:
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
        self._client = None

    def reply(self, system: str, messages: list[Message]) -> str:
        import anthropic

        if self._client is None:
            self._client = anthropic.Anthropic(api_key=self.api_key, timeout=TIMEOUT_SECONDS)
        resp = self._client.messages.create(
            model=self.model,
            max_tokens=500,
            system=system,
            messages=[{"role": m.role, "content": m.text} for m in normalize(messages)],
        )
        return "".join(b.text for b in resp.content if b.type == "text").strip()


def get_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "gemini":
        return GeminiProvider(settings.gemini_api_key, settings.gemini_model)
    if settings.llm_provider == "claude":
        return ClaudeProvider(settings.anthropic_api_key, settings.claude_model)
    raise ValueError(f"LLM_PROVIDER desconhecido: {settings.llm_provider!r} (use gemini ou claude)")


if __name__ == "__main__":
    # Teste manual: python -m bot.llm "sua pergunta"
    import sys

    from bot.config import load_settings
    from bot.loja import build_system_prompt, load_loja

    settings = load_settings()
    pergunta = " ".join(sys.argv[1:]) or "qual o horário de vocês?"
    llm = get_provider(settings)
    print(f"[{settings.llm_provider}] cliente: {pergunta}")
    print("bot:", llm.reply(build_system_prompt(load_loja("loja.yaml")), [Message("user", pergunta)]))
