from dataclasses import dataclass
import time
from typing import Protocol

from google import genai
from google.genai import types

from app.config import Settings

DEFAULT_STT_PROMPT = (
    "Transcribe this audio accurately. The speaker may use Hindi, English, or "
    "Hinglish (mixed Hindi and English). Preserve Hinglish words naturally in "
    "Roman script or Devanagari as spoken, without adding commentary. "
    "If the audio contains only silence or noise with no speech, return an empty string."
)


@dataclass(frozen=True)
class STTResult:
    """Normalized speech-to-text response across any STT provider."""

    text: str
    model: str
    latency_ms: int


class STTClient(Protocol):
    """Minimal interface every Speech-to-Text adapter must implement."""

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
        language_hint: str = "hi-IN",
    ) -> STTResult:
        """Convert spoken audio bytes into text."""
        ...


def normalize_mime_type(mime_type: str | None) -> str:
    """Strip codec parameters (e.g. 'audio/webm;codecs=opus' -> 'audio/webm')."""
    if not mime_type:
        return "audio/webm"
    return mime_type.split(";", 1)[0].strip().lower() or "audio/webm"


class GeminiSTTClient:
    """Speech-to-Text adapter using Gemini audio understanding / transcribe models."""

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing. Add it to your .env file.")
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
        language_hint: str = "hi-IN",
    ) -> STTResult:
        """Transcribe audio bytes into text using Gemini."""
        if not audio_bytes:
            raise ValueError("Audio clip is empty.")

        clean_mime = normalize_mime_type(mime_type)
        start = time.perf_counter()

        contents = [
            f"{DEFAULT_STT_PROMPT} Primary language hint: {language_hint}.",
            types.Part.from_bytes(data=audio_bytes, mime_type=clean_mime),
        ]
        response = self._client.models.generate_content(
            model=self._model,
            contents=contents,
            config=types.GenerateContentConfig(
                temperature=0.0,
                thinking_config=types.ThinkingConfig(
                    thinking_level=types.ThinkingLevel.MINIMAL
                ),
            ),
        )

        latency_ms = int((time.perf_counter() - start) * 1000)
        text = (response.text or "").strip()
        return STTResult(text=text, model=self._model, latency_ms=latency_ms)


def get_stt_client(settings: Settings) -> STTClient:
    """Build the configured STTClient from application settings."""
    provider = settings.stt_provider.lower().strip()
    if provider == "gemini":
        return GeminiSTTClient(
            api_key=settings.gemini_api_key,
            model=settings.stt_model,
        )
    raise ValueError(f"Unsupported STT_PROVIDER: {settings.stt_provider}")
