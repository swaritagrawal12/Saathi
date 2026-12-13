from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import io
import time
from typing import TYPE_CHECKING, Protocol

from google import genai
from google.genai import types

if TYPE_CHECKING:
    import numpy as np

from app.config import Settings
from app.llm.client import generate_content_with_retry
from app.speech.transliterate import devanagari_to_hinglish

WHISPER_INITIAL_PROMPT = (
    "नमस्ते मम्मी, दादी, बीपी की गोली, डॉक्टर, खिचड़ी, चाय, घुटने में दर्द, "
    "नींद अच्छी आई, ठीक हूँ।"
)

DEFAULT_STT_PROMPT = (
    "Transcribe this audio accurately in Romanized Hinglish (Latin alphabet). "
    "The speaker may mix Hindi and English. Preserve Hindi words naturally in "
    "readable Roman Hinglish and English words in English, without commentary. "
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
        response, used_model = generate_content_with_retry(
            self._client,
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
        text = devanagari_to_hinglish((response.text or "").strip())
        return STTResult(text=text, model=used_model, latency_ms=latency_ms)


def decode_audio_to_16k_mono(audio_bytes: bytes) -> "np.ndarray":
    """Decode browser/container audio bytes into a 16 kHz mono float32 waveform.

    Decoding explicitly with PyAV avoids faster-whisper's `metadata_errors="ignore"`
    kwarg incompatibility with newer PyAV (>=16) releases.
    """
    import av
    import numpy as np

    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    chunks: list[np.ndarray] = []
    with av.open(io.BytesIO(audio_bytes), mode="r") as container:
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                chunks.append(resampled.to_ndarray().reshape(-1))
    for resampled in resampler.resample(None):
        chunks.append(resampled.to_ndarray().reshape(-1))

    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32)


@lru_cache(maxsize=4)
def _load_whisper_model(model_size: str):
    """Load and cache a faster-whisper model in memory across requests."""
    from faster_whisper import WhisperModel

    return WhisperModel(model_size, device="cpu", compute_type="int8")


class LocalWhisperSTTClient:
    """Offline Speech-to-Text adapter powered by faster-whisper."""

    def __init__(self, model_size: str = "small") -> None:
        self._model_size = model_size

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
        language_hint: str = "hi-IN",
    ) -> STTResult:
        """Transcribe audio bytes locally using faster-whisper."""
        _ = mime_type
        if not audio_bytes:
            raise ValueError("Audio clip is empty.")

        language = language_hint.split("-", 1)[0].strip().lower() or None
        model = _load_whisper_model(self._model_size)
        waveform = decode_audio_to_16k_mono(audio_bytes)
        if waveform.size == 0:
            return STTResult(text="", model=f"whisper-{self._model_size}", latency_ms=0)

        start = time.perf_counter()
        segments, _info = model.transcribe(
            waveform,
            language=language,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=WHISPER_INITIAL_PROMPT,
        )
        raw_text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        text = devanagari_to_hinglish(raw_text)
        latency_ms = int((time.perf_counter() - start) * 1000)

        return STTResult(
            text=text,
            model=f"whisper-{self._model_size}",
            latency_ms=latency_ms,
        )


def get_stt_client(settings: Settings) -> STTClient:
    """Build the configured STTClient from application settings."""
    provider = settings.stt_provider.lower().strip()
    if provider == "gemini":
        return GeminiSTTClient(
            api_key=settings.gemini_api_key,
            model=settings.stt_model,
        )
    if provider in ("whisper_local", "whisper"):
        model_size = settings.stt_model
        if model_size.startswith("gemini"):
            model_size = "small"
        return LocalWhisperSTTClient(model_size=model_size)
    raise ValueError(f"Unsupported STT_PROVIDER: {settings.stt_provider}")
