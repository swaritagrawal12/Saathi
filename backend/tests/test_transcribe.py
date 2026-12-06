from fastapi.testclient import TestClient

from app.api.transcribe import get_stt_dependency
from app.main import app
from app.speech.stt import STTResult


class FakeSTTClient:
    """In-memory STT test double so /transcribe tests run offline."""

    def __init__(self) -> None:
        self.last_audio: bytes = b""
        self.last_mime_type: str = ""
        self.last_language_hint: str = ""

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
        language_hint: str = "hi-IN",
    ) -> STTResult:
        self.last_audio = audio_bytes
        self.last_mime_type = mime_type
        self.last_language_hint = language_hint
        return STTResult(
            text="Haan beta, chai pi li hai.",
            model="fake-stt",
            latency_ms=120,
        )


def test_transcribe_endpoint_returns_transcript() -> None:
    fake = FakeSTTClient()
    app.dependency_overrides[get_stt_dependency] = lambda: fake
    try:
        client = TestClient(app)
        response = client.post(
            "/transcribe",
            files={"file": ("clip.webm", b"fake-audio-bytes", "audio/webm;codecs=opus")},
            data={"language_hint": "hi-IN"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["transcript"] == "Haan beta, chai pi li hai."
    assert body["model"] == "fake-stt"
    assert body["latency_ms"] == 120
    assert fake.last_audio == b"fake-audio-bytes"
    assert fake.last_mime_type == "audio/webm;codecs=opus"
    assert fake.last_language_hint == "hi-IN"


def test_transcribe_rejects_empty_audio_file() -> None:
    fake = FakeSTTClient()
    app.dependency_overrides[get_stt_dependency] = lambda: fake
    try:
        client = TestClient(app)
        response = client.post(
            "/transcribe",
            files={"file": ("empty.webm", b"", "audio/webm")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()
