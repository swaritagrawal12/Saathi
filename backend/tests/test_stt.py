from types import SimpleNamespace

import pytest

from app.config import Settings
from app.speech.stt import (
    GeminiSTTClient,
    LocalWhisperSTTClient,
    get_stt_client,
    normalize_mime_type,
)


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


def test_gemini_stt_retries_and_falls_back_on_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.llm.client.time.sleep", lambda _s: None)
    called_models: list[str] = []

    def flaky_generate_content(*, model: str, contents, config):
        _ = (contents, config)
        called_models.append(model)
        if model == "gemini-3.5-flash-lite":
            raise RuntimeError("503 UNAVAILABLE")
        return SimpleNamespace(text="Dawai kha li")

    client = GeminiSTTClient(api_key="test-key", model="gemini-3.5-flash-lite")
    client._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=flaky_generate_content)
    )

    result = client.transcribe(audio_bytes=b"abc-audio", mime_type="audio/webm")
    assert result.text == "Dawai kha li"
    assert result.model == "gemini-2.5-flash-lite"
    assert called_models[:3] == [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
    ]
    assert called_models[-1] == "gemini-2.5-flash-lite"


def test_get_stt_client_returns_local_whisper() -> None:
    settings = Settings(stt_provider="whisper_local", stt_model="base")
    client = get_stt_client(settings)
    assert isinstance(client, LocalWhisperSTTClient)


def test_local_whisper_rejects_empty_audio() -> None:
    client = LocalWhisperSTTClient(model_size="base")
    with pytest.raises(ValueError, match="empty"):
        client.transcribe(audio_bytes=b"")


def test_local_whisper_transcribes_segments_with_language_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import numpy as np

    captured: dict[str, object] = {}

    class FakeModel:
        def transcribe(self, waveform, **kwargs):
            captured["waveform"] = waveform
            captured["kwargs"] = kwargs
            return [SimpleNamespace(text=" हाँ बेटा "), SimpleNamespace(text="ठीक हूँ।")], None

    monkeypatch.setattr("app.speech.stt._load_whisper_model", lambda size: FakeModel())
    monkeypatch.setattr(
        "app.speech.stt.decode_audio_to_16k_mono",
        lambda raw: np.ones(1600, dtype=np.float32),
    )

    client = LocalWhisperSTTClient(model_size="small")
    result = client.transcribe(audio_bytes=b"fake-webm", language_hint="hi-IN")

    assert result.text == "haan beta theek hoon."
    assert result.model == "whisper-small"
    assert result.latency_ms >= 0
    assert captured["waveform"].shape == (1600,)
    assert captured["kwargs"]["language"] == "hi"
    assert captured["kwargs"]["vad_filter"] is True


def test_decode_audio_to_16k_mono_resamples_wav() -> None:
    from app.speech.stt import decode_audio_to_16k_mono
    from app.speech.tts import pcm_to_wav

    wav = pcm_to_wav(b"\x01\x00" * 24000, sample_rate=24000)
    waveform = decode_audio_to_16k_mono(wav)
    assert waveform.shape == (16000,)
    assert str(waveform.dtype) == "float32"
