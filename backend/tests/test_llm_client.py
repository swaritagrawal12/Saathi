from types import SimpleNamespace

import pytest

from app.config import Settings
from app.llm.client import (
    ChatMessage,
    GeminiLLMClient,
    get_llm_client,
    to_gemini_contents,
)


def test_to_gemini_contents_empty_triggers_greeting() -> None:
    contents = to_gemini_contents([])
    assert len(contents) == 1
    assert contents[0].role == "user"
    assert "Start the daily check-in" in contents[0].parts[0].text


def test_to_gemini_contents_maps_assistant_to_model() -> None:
    messages = [
        ChatMessage(role="assistant", content="Namaste Mummy!"),
        ChatMessage(role="user", content="Namaste beta."),
    ]
    contents = to_gemini_contents(messages)
    assert [c.role for c in contents] == ["model", "user"]
    assert contents[0].parts[0].text == "Namaste Mummy!"
    assert contents[1].parts[0].text == "Namaste beta."


def test_get_llm_client_requires_gemini_key() -> None:
    settings = Settings(llm_provider="gemini", gemini_api_key="")
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        get_llm_client(settings)


def test_get_llm_client_rejects_unknown_provider() -> None:
    settings = Settings(llm_provider="unknown")
    with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
        get_llm_client(settings)


def test_gemini_client_generate_reply_passes_config_and_returns_result() -> None:
    captured: dict[str, object] = {}

    def fake_generate_content(*, model: str, contents: object, config: object) -> object:
        captured["model"] = model
        captured["contents"] = contents
        captured["config"] = config
        return SimpleNamespace(text="  Namaste Mummy!  ")

    client = GeminiLLMClient(api_key="test-key", default_model="gemini-3.5-flash-lite")
    client._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=fake_generate_content)
    )

    result = client.generate_reply(
        system_prompt="Be warm and concise.",
        messages=[ChatMessage(role="user", content="Namaste beta")],
        temperature=0.4,
    )

    assert result.text == "Namaste Mummy!"
    assert result.model == "gemini-3.5-flash-lite"
    assert result.latency_ms >= 0
    assert captured["model"] == "gemini-3.5-flash-lite"
    assert captured["config"].system_instruction == "Be warm and concise."
    assert captured["config"].temperature == 0.4
    assert captured["config"].thinking_config.thinking_level.name == "MINIMAL"


def test_gemini_client_retries_and_falls_back_on_503(monkeypatch) -> None:
    monkeypatch.setattr("app.llm.client.time.sleep", lambda _s: None)
    calls: list[str] = []

    def flaky_generate_content(*, model: str, contents: object, config: object) -> object:
        calls.append(model)
        if model == "gemini-3.5-flash-lite":
            raise RuntimeError("503 UNAVAILABLE: high demand")
        return SimpleNamespace(text="Namaste! Main Noor hoon.")

    client = GeminiLLMClient(api_key="test-key", default_model="gemini-3.5-flash-lite")
    client._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=flaky_generate_content)
    )

    result = client.generate_reply(
        system_prompt="Be warm.",
        messages=[ChatMessage(role="user", content="Hello")],
    )

    assert result.text == "Namaste! Main Noor hoon."
    assert result.model == "gemini-2.5-flash-lite"
    assert calls[:3] == ["gemini-3.5-flash-lite"] * 3
    assert calls[3] == "gemini-2.5-flash-lite"


def test_gemini_client_stream_reply_streams_chunks_and_falls_back() -> None:
    calls: list[str] = []

    def flaky_stream(*, model: str, contents: object, config: object):
        calls.append(model)
        if model == "gemini-3.5-flash-lite":
            raise RuntimeError("503 UNAVAILABLE")
        return iter([SimpleNamespace(text="Namaste "), SimpleNamespace(text="Mummy!")])

    client = GeminiLLMClient(api_key="test-key", default_model="gemini-3.5-flash-lite")
    client._client = SimpleNamespace(
        models=SimpleNamespace(generate_content_stream=flaky_stream)
    )

    chunks = list(
        client.stream_reply(
            system_prompt="Be warm.",
            messages=[ChatMessage(role="user", content="Hi")],
        )
    )
    assert chunks == ["Namaste ", "Mummy!"]
    assert calls == ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]
