import json

from fastapi.testclient import TestClient

from app.agent.prompt import ElderProfile, MemoryPack
from app.api.chat import (
    get_embedding_dependency,
    get_llm_dependency,
    get_memory_store_dependency,
)
from app.api.tts import get_tts_dependency
from app.llm.client import ChatMessage, LLMResult
from app.main import app
from app.speech.tts import TTSResult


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


class StreamingFakeLLMClient(FakeLLMClient):
    def stream_reply(self, *, system_prompt: str, messages: list[ChatMessage], model=None, temperature=0.6):
        self.last_system_prompt = system_prompt
        self.last_messages = messages
        for tok in [
            "Namaste Mummy, aapki AI ",
            "saathi Noor bol rahi hoon. ",
            "Aaj subah nashta kaisa raha?",
        ]:
            yield tok


class StreamingFakeTTSClient:
    def __init__(self, *, fail_second: bool = False) -> None:
        self.calls: list[str] = []
        self.fail_second = fail_second

    async def synthesize(self, *, text: str, language_code: str = "hi-IN") -> TTSResult:
        self.calls.append(text)
        if self.fail_second and len(self.calls) == 2:
            raise RuntimeError("transient edge error")
        return TTSResult(
            audio_bytes=f"MP3:{text[:12]}".encode("utf-8"),
            mime_type="audio/mpeg",
            model="fake-edge",
            latency_ms=15,
        )


def _parse_sse(raw_body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in raw_body.strip().split("\n\n"):
        if not block.strip():
            continue
        ev_name = "message"
        data_lines: list[str] = []
        for line in block.split("\n"):
            if line.startswith("event:"):
                ev_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        events.append((ev_name, json.loads("\n".join(data_lines))))
    return events


def test_chat_stream_endpoint_emits_deltas_sentences_audio_and_done() -> None:
    fake_llm = StreamingFakeLLMClient()
    fake_tts = StreamingFakeTTSClient()
    app.dependency_overrides[get_llm_dependency] = lambda: fake_llm
    app.dependency_overrides[get_tts_dependency] = lambda: fake_tts
    app.dependency_overrides[get_memory_store_dependency] = lambda: None
    app.dependency_overrides[get_embedding_dependency] = lambda: None
    try:
        client = TestClient(app)
        res = client.post(
            "/chat/stream",
            json={
                "elder_name": "Mummy",
                "family_contact_name": "Swarit",
                "messages": [{"role": "user", "content": "Haan beta theek hoon."}],
                "include_audio": True,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(res.text)
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert names.count("delta") == 3
    assert names.count("sentence") == 2
    assert names.count("audio") == 2

    audio_events = [data for name, data in events if name == "audio"]
    assert [a["index"] for a in audio_events] == [0, 1]
    assert fake_tts.calls == [
        "Namaste Mummy, aapki AI saathi Noor bol rahi hoon.",
        "Aaj subah nashta kaisa raha?",
    ]
    done_payload = events[-1][1]
    assert (
        done_payload["reply"]
        == "Namaste Mummy, aapki AI saathi Noor bol rahi hoon. Aaj subah nashta kaisa raha?"
    )


def test_chat_stream_handles_tts_error_without_failing_turn() -> None:
    fake_llm = StreamingFakeLLMClient()
    fake_tts = StreamingFakeTTSClient(fail_second=True)
    app.dependency_overrides[get_llm_dependency] = lambda: fake_llm
    app.dependency_overrides[get_tts_dependency] = lambda: fake_tts
    app.dependency_overrides[get_memory_store_dependency] = lambda: None
    app.dependency_overrides[get_embedding_dependency] = lambda: None
    try:
        client = TestClient(app)
        res = client.post(
            "/chat/stream",
            json={
                "elder_name": "Mummy",
                "family_contact_name": "Swarit",
                "messages": [],
                "include_audio": True,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    events = _parse_sse(res.text)
    names = [name for name, _ in events]
    assert "audio" in names
    assert "tts_error" in names
    assert names[-1] == "done"
