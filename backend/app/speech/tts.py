import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator
from dataclasses import dataclass
from functools import lru_cache
import io
import re
import time
from typing import Protocol
import wave

import edge_tts
from google import genai
from google.genai import types

from app.config import Settings

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_ABBREVIATIONS_RE = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|St|Pt)\.$", re.IGNORECASE)


def split_complete_sentences(
    buffer: str,
    *,
    min_chars: int = 18,
    flush: bool = False,
) -> tuple[list[str], str]:
    """Extract ready-to-speak sentences from a streaming LLM text buffer.

    Avoids splitting inside decimal numbers (e.g. '98.6') or common honorifics
    ('Dr. Mehta') and merges ultra-short exclamations ('Haan!') into the next phrase.
    """
    ready: list[str] = []
    start = 0
    n = len(buffer)
    i = 0

    while i < n:
        ch = buffer[i]
        if ch in ".?!।\n":
            is_decimal = (
                ch == "."
                and i > 0
                and i + 1 < n
                and buffer[i - 1].isdigit()
                and buffer[i + 1].isdigit()
            )
            at_boundary = ch == "\n" or i + 1 == n or buffer[i + 1].isspace()
            candidate_raw = buffer[start : i + 1]
            is_abbrev = ch == "." and bool(_ABBREVIATIONS_RE.search(candidate_raw.strip()))
            if not is_decimal and not is_abbrev and at_boundary:
                sentence = candidate_raw.strip()
                if len(sentence) >= min_chars:
                    ready.append(sentence)
                    start = i + 1
                    while start < n and buffer[start].isspace():
                        start += 1
                    i = start
                    continue
        i += 1

    remainder = buffer[start:]
    if flush:
        tail = remainder.strip()
        if tail:
            if ready and len(tail) < min_chars:
                ready[-1] = f"{ready[-1]} {tail}"
            else:
                ready.append(tail)
        remainder = ""
    return ready, remainder


@dataclass(frozen=True)
class TTSResult:
    """Normalized text-to-speech audio payload."""

    audio_bytes: bytes
    mime_type: str
    model: str
    latency_ms: int


class TTSClient(Protocol):
    """Minimal interface every Text-to-Speech adapter must implement."""

    async def synthesize(
        self,
        *,
        text: str,
        language_code: str = "hi-IN",
    ) -> TTSResult:
        """Convert reply text into playable audio bytes."""
        ...


def pcm_to_wav(pcm_bytes: bytes, sample_rate: int = 24000) -> bytes:
    """Wrap raw 16-bit mono PCM audio in a standard WAV container for browsers."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm_bytes)
    return buf.getvalue()


def _parse_pcm_rate(mime_type: str) -> int:
    for part in mime_type.split(";"):
        part = part.strip().lower()
        if part.startswith("rate="):
            try:
                return int(part.split("=", 1)[1])
            except ValueError:
                return 24000
    return 24000


def select_edge_voice(text: str, default_voice: str) -> str:
    """Use Hindi neural voice when Devanagari is present, else default Indian voice."""
    if DEVANAGARI_RE.search(text):
        return "hi-IN-SwaraNeural"
    return default_voice


class EdgeTTSClient:
    """Text-to-Speech adapter using Microsoft Edge Indian neural voices."""

    def __init__(
        self,
        voice_name: str = "en-IN-NeerjaExpressiveNeural",
        rate: str = "-5%",
        max_cache_entries: int = 256,
    ) -> None:
        self._voice_name = voice_name
        self._rate = rate
        self._max_cache_entries = max(0, max_cache_entries)
        self._cache: OrderedDict[tuple[str, str, str], TTSResult] = OrderedDict()

    def _cache_get(self, key: tuple[str, str, str]) -> TTSResult | None:
        if self._max_cache_entries <= 0:
            return None
        hit = self._cache.get(key)
        if hit is not None:
            self._cache.move_to_end(key)
        return hit

    def _cache_put(self, key: tuple[str, str, str], value: TTSResult) -> None:
        if self._max_cache_entries <= 0 or len(value.audio_bytes) > 512_000:
            return
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self._max_cache_entries:
            self._cache.popitem(last=False)

    async def stream_chunks(
        self,
        *,
        text: str,
        language_code: str = "hi-IN",
    ) -> AsyncIterator[bytes]:
        """Yield MP3 audio chunks progressively as Edge TTS streams them."""
        _ = language_code
        cleaned = re.sub(r"\s+", " ", text).strip()
        if not cleaned:
            raise ValueError("Cannot synthesize empty text.")

        voice = select_edge_voice(cleaned, self._voice_name)
        cache_key = (voice, self._rate, cleaned.lower())
        cached = self._cache_get(cache_key)
        if cached is not None:
            yield cached.audio_bytes
            return

        start = time.perf_counter()
        communicator = edge_tts.Communicate(cleaned, voice=voice, rate=self._rate)
        chunks: list[bytes] = []
        async for chunk in communicator.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                data = chunk["data"]
                chunks.append(data)
                yield data

        audio_bytes = b"".join(chunks)
        if not audio_bytes:
            raise RuntimeError("Edge TTS returned no audio data.")

        latency_ms = int((time.perf_counter() - start) * 1000)
        self._cache_put(
            cache_key,
            TTSResult(
                audio_bytes=audio_bytes,
                mime_type="audio/mpeg",
                model=voice,
                latency_ms=latency_ms,
            ),
        )

    async def synthesize(
        self,
        *,
        text: str,
        language_code: str = "hi-IN",
    ) -> TTSResult:
        """Synthesize natural Indian Hinglish or Hindi speech as MP3 (with LRU cache)."""
        _ = language_code
        cleaned = re.sub(r"\s+", " ", text).strip()
        if not cleaned:
            raise ValueError("Cannot synthesize empty text.")

        voice = select_edge_voice(cleaned, self._voice_name)
        cache_key = (voice, self._rate, cleaned.lower())
        cached = self._cache_get(cache_key)
        if cached is not None:
            return TTSResult(
                audio_bytes=cached.audio_bytes,
                mime_type=cached.mime_type,
                model=cached.model,
                latency_ms=0,
            )

        start = time.perf_counter()
        communicator = edge_tts.Communicate(cleaned, voice=voice, rate=self._rate)
        chunks: list[bytes] = []

        async def _collect() -> None:
            async for chunk in communicator.stream():
                if chunk.get("type") == "audio" and chunk.get("data"):
                    chunks.append(chunk["data"])

        await asyncio.wait_for(_collect(), timeout=12.0)
        latency_ms = int((time.perf_counter() - start) * 1000)

        audio_bytes = b"".join(chunks)
        if not audio_bytes:
            raise RuntimeError("Edge TTS returned no audio data.")

        result = TTSResult(
            audio_bytes=audio_bytes,
            mime_type="audio/mpeg",
            model=voice,
            latency_ms=latency_ms,
        )
        self._cache_put(cache_key, result)
        return result


class GeminiTTSClient:
    """Text-to-Speech adapter using Gemini native audio TTS models."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.8-flash-lite-tts",
        voice_name: str = "Kore",
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing. Add it to your .env file.")
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._voice_name = voice_name

    def _synthesize_sync(self, *, text: str, language_code: str) -> TTSResult:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Cannot synthesize empty text.")

        start = time.perf_counter()
        response = self._client.models.generate_content(
            model=self._model,
            contents=cleaned,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    language_code=language_code,
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=self._voice_name,
                        )
                    ),
                ),
            ),
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        inline_data = None
        if response.candidates and response.candidates[0].content:
            for part in response.candidates[0].content.parts or []:
                if part.inline_data and part.inline_data.data:
                    inline_data = part.inline_data
                    break

        if not inline_data or not inline_data.data:
            raise RuntimeError("TTS model returned no audio data.")

        raw_bytes = inline_data.data
        mime_type = (inline_data.mime_type or "audio/wav").lower()
        if mime_type.startswith("audio/l16") or mime_type.startswith("audio/pcm"):
            raw_bytes = pcm_to_wav(raw_bytes, sample_rate=_parse_pcm_rate(mime_type))
            mime_type = "audio/wav"

        return TTSResult(
            audio_bytes=raw_bytes,
            mime_type=mime_type,
            model=self._model,
            latency_ms=latency_ms,
        )

    async def synthesize(
        self,
        *,
        text: str,
        language_code: str = "hi-IN",
    ) -> TTSResult:
        """Run synchronous Gemini TTS SDK call in a worker thread."""
        return await asyncio.to_thread(
            self._synthesize_sync,
            text=text,
            language_code=language_code,
        )


@lru_cache(maxsize=8)
def _cached_edge_client(voice_name: str) -> EdgeTTSClient:
    return EdgeTTSClient(voice_name=voice_name)


def get_tts_client(settings: Settings) -> TTSClient:
    """Build the configured TTSClient from application settings (cached for Edge LRU reuse)."""
    provider = settings.tts_provider.lower().strip()
    if provider == "edge":
        return _cached_edge_client(settings.tts_voice)
    if provider == "gemini":
        return GeminiTTSClient(
            api_key=settings.gemini_api_key,
            model=settings.tts_model,
            voice_name=settings.tts_voice,
        )
    raise ValueError(f"Unsupported TTS_PROVIDER: {settings.tts_provider}")
