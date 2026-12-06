from types import SimpleNamespace

import pytest

from app.config import Settings
from app.speech.stt import GeminiSTTClient, get_stt_client, normalize_mime_type


def test_normalize_mime_type_strips_codecs() -> None:
    assert normalize_mime_type("audio/webm;codecs=opus") == "audio/webm"
    assert normalize_mime_type("AUDIO/WAV") == "audio/wav"
    assert normalize_mime_type(None) == "audio/webm"


def test_get_stt_client_requires_gemini_key() -> None:
    settings = Settings(stt_provider="gemini", gemini_api_key="")
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        get_stt_client(settings)


def test_get_stt_client_rejects_unknown_provider() -> None:
    settings = Settings(stt_provider="unknown")
    with pytest.raises(ValueError, match="Unsupported STT_PROVIDER"):
        get_stt_client(settings)


def test_gemini_stt_rejects_empty_audio() -> None:
    client = GeminiSTTClient(api_key="test-key")
    with pytest.raises(ValueError, match="empty"):
        client.transcribe(audio_bytes=b"")


def test_gemini_stt_transcribe_normalizes_mime_and_returns_result() -> None:
    captured: dict[str, object] = {}

    def fake_generate_content(
        *, model: str, contents: list[object], config: object
    ) -> object:
        captured["model"] = model
        captured["contents"] = contents
        captured["config"] = config
        return SimpleNamespace(text="  Haan beta, theek hoon.  ")

    client = GeminiSTTClient(api_key="test-key", model="gemini-3.5-flash-lite")
    client._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=fake_generate_content)
    )

    result = client.transcribe(
        audio_bytes=b"abc-audio",
        mime_type="audio/webm;codecs=opus",
        language_hint="hi-IN",
    )

    assert result.text == "Haan beta, theek hoon."
    assert result.model == "gemini-3.5-flash-lite"
    assert result.latency_ms >= 0
    assert captured["model"] == "gemini-3.5-flash-lite"
    assert captured["config"].temperature == 0.0
    assert captured["config"].thinking_config.thinking_level.name == "MINIMAL"
    prompt_part, audio_part = captured["contents"]
    assert "hi-IN" in prompt_part
    assert audio_part.inline_data.mime_type == "audio/webm"
    assert audio_part.inline_data.data == b"abc-audio"
