from fastapi.testclient import TestClient

from app.api.chat import get_llm_dependency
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
            text="Namaste Dadi, Saathi here, your daily AI friend. Aaj kaisi hain aap?",
            model=model or "fake-gemini",
            latency_ms=42,
        )


def test_chat_endpoint_builds_prompt_and_returns_reply() -> None:
    fake = FakeLLMClient()
    app.dependency_overrides[get_llm_dependency] = lambda: fake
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
    assert "Saathi here" in body["reply"]
    assert body["model"] == "fake-gemini"
    assert body["latency_ms"] == 42
    assert "Dadi" in fake.last_system_prompt
    assert "Swarit" in fake.last_system_prompt
    assert len(fake.last_messages) == 1
    assert fake.last_messages[0].content == "Haan beta, theek hoon."
