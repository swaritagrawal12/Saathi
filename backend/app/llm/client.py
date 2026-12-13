from collections.abc import Iterator
from dataclasses import dataclass
import time
from typing import Any, Literal, Protocol

from google import genai
from google.genai import types

from app.config import Settings

DEFAULT_GEMINI_FALLBACK_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
)

TRANSIENT_ERROR_MARKERS: tuple[str, ...] = (
    "503",
    "429",
    "unavailable",
    "resource_exhausted",
    "overloaded",
    "high demand",
    "try again later",
    "timeout",
    "timed out",
    "connecterror",
    "connection",
)


def is_transient_llm_error(exc: Exception) -> bool:
    """Return True if an upstream LLM exception is likely temporary or capacity-related."""
    text = str(exc).lower()
    return any(marker in text for marker in TRANSIENT_ERROR_MARKERS)


def generate_content_with_retry(
    client: Any,
    *,
    model: str,
    contents: Any,
    config: Any,
    fallback_models: tuple[str, ...] = DEFAULT_GEMINI_FALLBACK_MODELS,
    retry_delays: tuple[float, ...] = (0.35, 0.75),
) -> tuple[Any, str]:
    """Call Gemini generate_content with quick retries and fallback models on 503/429 spikes."""
    candidates: list[str] = [model]
    for fb in fallback_models:
        if fb and fb not in candidates:
            candidates.append(fb)

    last_exc: Exception | None = None
    for idx, candidate in enumerate(candidates):
        attempts = len(retry_delays) + 1 if idx == 0 else 1
        for attempt in range(attempts):
            try:
                response = client.models.generate_content(
                    model=candidate,
                    contents=contents,
                    config=config,
                )
                return response, candidate
            except Exception as exc:
                last_exc = exc
                if not is_transient_llm_error(exc):
                    raise
                if attempt < attempts - 1:
                    time.sleep(retry_delays[attempt])

    assert last_exc is not None
    raise last_exc

Role = Literal["user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    """Provider-agnostic chat turn."""

    role: Role
    content: str


@dataclass(frozen=True)
class LLMResult:
    """Normalized response returned by any LLM provider wrapper."""

    text: str
    model: str
    latency_ms: int


class LLMClient(Protocol):
    """Minimal interface that every LLM provider adapter must implement."""

    def generate_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> LLMResult:
        """Generate a single assistant reply given a system prompt and chat history."""
        ...


def to_gemini_contents(messages: list[ChatMessage]) -> list[types.Content]:
    """Convert provider-agnostic ChatMessages into Gemini Content objects.

    Note: Gemini uses role="model" where OpenAI/Anthropic use role="assistant".
    When messages is empty (start of call), we send a short trigger prompt so
    Saathi opens with its AI-disclosed greeting.
    """
    if not messages:
        return [
            types.Content(
                role="user",
                parts=[types.Part.from_text(text="Start the daily check-in call now.")],
            )
        ]

    contents: list[types.Content] = []
    for msg in messages:
        gemini_role = "model" if msg.role == "assistant" else "user"
        contents.append(
            types.Content(
                role=gemini_role,
                parts=[types.Part.from_text(text=msg.content)],
            )
        )
    return contents


class GeminiLLMClient:
    """Google Gemini adapter using the official google-genai SDK."""

    def __init__(self, api_key: str, default_model: str = "gemini-3.5-flash-lite") -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing. Add it to your .env file.")
        self._client = genai.Client(api_key=api_key)
        self._default_model = default_model

    def generate_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> LLMResult:
        """Generate a reply from Gemini with system instructions and latency tracking."""
        target_model = model or self._default_model
        contents = to_gemini_contents(messages)
        start = time.perf_counter()

        response, used_model = generate_content_with_retry(
            self._client,
            model=target_model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=temperature,
                thinking_config=types.ThinkingConfig(
                    thinking_level=types.ThinkingLevel.MINIMAL
                ),
            ),
        )

        latency_ms = int((time.perf_counter() - start) * 1000)
        text = (response.text or "").strip()
        return LLMResult(text=text, model=used_model, latency_ms=latency_ms)

    def stream_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> Iterator[str]:
        """Yield reply text chunks as Gemini streams tokens (with pre-stream fallback)."""
        target_model = model or self._default_model
        contents = to_gemini_contents(messages)
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.MINIMAL
            ),
        )
        candidates: list[str] = [target_model]
        for fb in DEFAULT_GEMINI_FALLBACK_MODELS:
            if fb and fb not in candidates:
                candidates.append(fb)

        last_exc: Exception | None = None
        for idx, candidate in enumerate(candidates):
            attempts = 2 if idx == 0 else 1
            for attempt in range(attempts):
                emitted_any = False
                try:
                    for chunk in self._client.models.generate_content_stream(
                        model=candidate,
                        contents=contents,
                        config=config,
                    ):
                        chunk_text = getattr(chunk, "text", None) or ""
                        if chunk_text:
                            emitted_any = True
                            yield chunk_text
                    return
                except Exception as exc:
                    last_exc = exc
                    if emitted_any or not is_transient_llm_error(exc):
                        raise
                    if attempt < attempts - 1:
                        time.sleep(0.3)

        if last_exc is not None:
            raise last_exc


def get_llm_client(settings: Settings) -> LLMClient:
    """Build the configured LLMClient from application settings."""
    provider = settings.llm_provider.lower().strip()
    if provider == "gemini":
        return GeminiLLMClient(
            api_key=settings.gemini_api_key,
            default_model=settings.llm_model_live,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")
