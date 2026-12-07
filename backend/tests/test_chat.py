from fastapi.testclient import TestClient

from app.agent.prompt import ElderProfile, MemoryPack
from app.api.chat import (
    get_embedding_dependency,
    get_llm_dependency,
    get_memory_store_dependency,
)
from app.llm.client import ChatMessage, LLMResult
from app.main import app


class FakeLLMClient:
    """In-memory test double so /chat tests run offline and cost nothing."""

    def __init__(self) -> None:
        self.last_system_prompt: str = ""
        self.last_messages: list[ChatMessage] = []

    def generate_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> LLMResult:
        self.last_system_prompt = system_prompt
        self.last_messages = messages
        return LLMResult(
            text="Namaste Dadi, aapki AI saathi Noor yahan hai. Chaliye, aaj ki pyaari si gupshup shuru karein?",
            model=model or "fake-gemini",
            latency_ms=42,
        )


class FakeMemoryStore:
    """In-memory MemoryStore double returning a knee-pain follow-up."""

    def __init__(self) -> None:
        self.last_embedding: list[float] | None = None

    def load_memory_pack(
        self,
        *,
        elder_name: str,
        family_contact_name: str = "Swarit",
        query_embedding: list[float] | None = None,
        max_tokens: int = 1000,
    ) -> MemoryPack:
        self.last_embedding = query_embedding
        return MemoryPack(
            profile=ElderProfile(
                name=elder_name,
                family_contact_name=family_contact_name,
                medicines=["BP tablet (morning)"],
            ),
            recent_summaries=["Yesterday: mentioned mild right knee pain."],
            open_followups=["Ask how her right knee feels today."],
            relevant_memories=["Enjoys Kishore Kumar songs."],
        )

    def save_call(self, **kwargs) -> str | None:
        return "call-123"

    def close_followup(self, memory_id: str) -> None:
        return None

    def save_call_extraction(self, **kwargs) -> str | None:
        return "call-123"


class FakeEmbedder:
    def embed(self, text: str) -> list[float]:
        return [0.25, 0.5, 0.75]


def test_chat_endpoint_builds_prompt_and_returns_reply() -> None:
    fake = FakeLLMClient()
    app.dependency_overrides[get_llm_dependency] = lambda: fake
    app.dependency_overrides[get_memory_store_dependency] = lambda: None
    app.dependency_overrides[get_embedding_dependency] = lambda: None
    try:
        client = TestClient(app)
        response = client.post(
            "/chat",
            json={
                "elder_name": "Dadi",
                "family_contact_name": "Swarit",
                "messages": [{"role": "user", "content": "Haan beta, theek hoon."}],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert "Noor yahan hai" in body["reply"]
    assert body["model"] == "fake-gemini"
    assert body["latency_ms"] == 42
    assert body["memory_loaded"] is False
    assert "Dadi" in fake.last_system_prompt
    assert "Swarit" in fake.last_system_prompt
    assert len(fake.last_messages) == 1
    assert fake.last_messages[0].content == "Haan beta, theek hoon."


def test_chat_endpoint_injects_loaded_memory_pack() -> None:
    fake_llm = FakeLLMClient()
    fake_store = FakeMemoryStore()
    app.dependency_overrides[get_llm_dependency] = lambda: fake_llm
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake_store
    app.dependency_overrides[get_embedding_dependency] = lambda: FakeEmbedder()
    try:
        client = TestClient(app)
        response = client.post(
            "/chat",
            json={
                "elder_name": "Mummy",
                "family_contact_name": "Swarit",
                "messages": [{"role": "user", "content": "Namaste beta"}],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["memory_loaded"] is True
    assert body["followups_count"] == 1
    assert fake_store.last_embedding == [0.25, 0.5, 0.75]
    assert "Ask how her right knee feels today." in fake_llm.last_system_prompt
    assert "Kishore Kumar" in fake_llm.last_system_prompt


def test_chat_endpoint_passes_local_hour_to_prompt() -> None:
    fake_llm = FakeLLMClient()
    app.dependency_overrides[get_llm_dependency] = lambda: fake_llm
    app.dependency_overrides[get_memory_store_dependency] = lambda: None
    app.dependency_overrides[get_embedding_dependency] = lambda: None
    try:
        client = TestClient(app)
        res = client.post(
            "/chat",
            json={
                "elder_name": "Mummy",
                "family_contact_name": "Swarit",
                "messages": [],
                "local_hour": 20,
                "local_time_label": "8:15 PM",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    assert "8:15 PM" in fake_llm.last_system_prompt
    assert "whole-day summary" in fake_llm.last_system_prompt
