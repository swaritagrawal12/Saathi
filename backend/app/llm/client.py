from dataclasses import dataclass
import time
from typing import Literal, Protocol

from google import genai
from google.genai import types

from app.config import Settings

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

        response = self._client.models.generate_content(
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
        return LLMResult(text=text, model=target_model, latency_ms=latency_ms)


def get_llm_client(settings: Settings) -> LLMClient:
    """Build the configured LLMClient from application settings."""
    provider = settings.llm_provider.lower().strip()
    if provider == "gemini":
        return GeminiLLMClient(
            api_key=settings.gemini_api_key,
            default_model=settings.llm_model_live,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")
