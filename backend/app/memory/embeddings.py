from typing import Protocol

from google import genai
from google.genai import types


class EmbeddingClient(Protocol):
    """Minimal interface for generating dense text embeddings."""

    def embed(self, text: str) -> list[float]:
        """Generate an embedding vector for the given text."""
        ...


def format_vector(values: list[float]) -> str:
    """Format a float list as a pgvector literal string (e.g. '[0.1,0.2]')."""
    return "[" + ",".join(f"{v:.8f}" for v in values) + "]"


class GeminiEmbeddingClient:
    """Google Gemini text embedding adapter."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-embedding-001",
        dimensions: int = 768,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing. Add it to your .env file.")
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        """Generate a normalized embedding vector using Gemini."""
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Cannot embed empty text.")
        response = self._client.models.embed_content(
            model=self._model,
            contents=cleaned,
            config=types.EmbedContentConfig(output_dimensionality=self._dimensions),
        )
        return list(response.embeddings[0].values)
