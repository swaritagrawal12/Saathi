import asyncio
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from app.api.tts import get_tts_dependency
from app.config import Settings
from app.main import app
from app.speech.tts import (
    EdgeTTSClient,
    GeminiTTSClient,
    TTSResult,
    get_tts_client,
    pcm_to_wav,
    select_edge_voice,
    split_complete_sentences,
)


class FakeTTSClient:
    """In-memory TTS test double so /tts tests run offline."""

    def __init__(self) -> None:
        self.last_text: str = ""
        self.last_language_code: str = ""

    async def synthesize(self, *, text: str, language_code: str = "hi-IN") -> TTSResult:
        self.last_text = text
        self.last_language_code = language_code
        return TTSResult(
            audio_bytes=b"ID3fakemp3",
            mime_type="audio/mpeg",
            model="fake-tts",
            latency_ms=88,
        )


def test_pcm_to_wav_writes_valid_riff_header() -> None:
    wav_bytes = pcm_to_wav(b"\x00\x00" * 100, sample_rate=24000)
    assert wav_bytes[:4] == b"RIFF"
    assert wav_bytes[8:12] == b"WAVE"


def test_select_edge_voice_picks_hindi_for_devanagari() -> None:
    assert select_edge_voice("Namaste Mummy!", "en-IN-NeerjaExpressiveNeural") == "en-IN-NeerjaExpressiveNeural"
    assert select_edge_voice("नमस्ते मम्मी!", "en-IN-NeerjaExpressiveNeural") == "hi-IN-SwaraNeural"


def test_get_tts_client_returns_edge_by_default() -> None:
    settings = Settings(tts_provider="edge", tts_voice="en-IN-NeerjaExpressiveNeural")
    client = get_tts_client(settings)
    assert isinstance(client, EdgeTTSClient)


def test_get_tts_client_requires_gemini_key() -> None:
    settings = Settings(tts_provider="gemini", gemini_api_key="")
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        get_tts_client(settings)


def test_edge_tts_streams_audio_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCommunicate:
        def __init__(self, text: str, voice: str, rate: str) -> None:
            assert text == "Namaste Mummy!"
            assert voice == "en-IN-NeerjaExpressiveNeural"
            assert rate == "-5%"

        async def stream(self):
            yield {"type": "audio", "data": b"part1"}
            yield {"type": "WordBoundary", "offset": 0}
            yield {"type": "audio", "data": b"part2"}

    monkeypatch.setattr("app.speech.tts.edge_tts.Communicate", FakeCommunicate)
    client = EdgeTTSClient()
    result = asyncio.run(client.synthesize(text="Namaste Mummy!"))

    assert result.audio_bytes == b"part1part2"
    assert result.mime_type == "audio/mpeg"
    assert result.model == "en-IN-NeerjaExpressiveNeural"


def test_gemini_tts_wraps_pcm_in_wav_when_needed() -> None:
    def fake_generate_content(*, model: str, contents: str, config: object) -> object:
        assert model == "gemini-3.8-flash-lite-tts"
        assert contents == "Namaste Mummy!"
        assert config.speech_config.language_code == "hi-IN"
        part = SimpleNamespace(
            inline_data=SimpleNamespace(
                data=b"\x01\x00" * 16,
                mime_type="audio/L16;rate=24000",
            )
        )
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    client = GeminiTTSClient(api_key="test-key")
    client._client = SimpleNamespace(
        models=SimpleNamespace(generate_content=fake_generate_content)
    )
    result = asyncio.run(client.synthesize(text="Namaste Mummy!"))

    assert result.mime_type == "audio/wav"
    assert result.audio_bytes[:4] == b"RIFF"
    assert result.model == "gemini-3.8-flash-lite-tts"


def test_tts_endpoint_returns_audio_and_headers() -> None:
    fake = FakeTTSClient()
    app.dependency_overrides[get_tts_dependency] = lambda: fake
    try:
        client = TestClient(app)
        response = client.post(
            "/tts",
            json={"text": "Namaste Mummy, chai pi li?", "language_code": "hi-IN"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["x-tts-model"] == "fake-tts"
    assert response.headers["x-tts-latency-ms"] == "88"
    assert response.content == b"ID3fakemp3"
    assert fake.last_text == "Namaste Mummy, chai pi li?"


def test_edge_tts_caches_repeated_phrases(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    class FakeCommunicate:
        def __init__(self, text: str, voice: str, rate: str) -> None:
            nonlocal calls
            calls += 1

        async def stream(self):
            yield {"type": "audio", "data": b"cached-mp3-bytes"}

    monkeypatch.setattr("app.speech.tts.edge_tts.Communicate", FakeCommunicate)
    client = EdgeTTSClient()
    first = asyncio.run(client.synthesize(text="Namaste   Mummy!"))
    second = asyncio.run(client.synthesize(text="namaste mummy!"))

    assert calls == 1
    assert first.audio_bytes == b"cached-mp3-bytes"
    assert second.audio_bytes == b"cached-mp3-bytes"
    assert second.latency_ms == 0


def test_tts_stream_endpoint_streams_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCommunicate:
        def __init__(self, text: str, voice: str, rate: str) -> None:
            assert text == "Aaj neend kaisi rahi?"

        async def stream(self):
            yield {"type": "audio", "data": b"chunkA"}
            yield {"type": "audio", "data": b"chunkB"}

    monkeypatch.setattr("app.speech.tts.edge_tts.Communicate", FakeCommunicate)
    live_edge = EdgeTTSClient()
    app.dependency_overrides[get_tts_dependency] = lambda: live_edge
    try:
        client = TestClient(app)
        response = client.post(
            "/tts/stream",
            json={"text": "Aaj neend kaisi rahi?", "language_code": "hi-IN"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/mpeg")
    assert response.content == b"chunkAchunkB"


def test_split_complete_sentences_preserves_decimals_and_abbreviations() -> None:
    buf = "Dr. Mehta ne 98.6 check kiya. Haan! Sab bilkul "
    ready, rem = split_complete_sentences(buf)
    assert ready == ["Dr. Mehta ne 98.6 check kiya."]
    assert rem == "Haan! Sab bilkul "

    # Flushing completes tiny trailing phrase cleanly without choppy splits
    ready2, rem2 = split_complete_sentences("Haan! Sab bilkul theek hai?", flush=True)
    assert ready2 == ["Haan! Sab bilkul theek hai?"]
    assert rem2 == ""
