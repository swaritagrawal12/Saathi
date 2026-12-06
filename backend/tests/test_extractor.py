from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.agent.prompt import ElderProfile, MemoryPack
from app.api.calls import get_extractor_dependency
from app.api.chat import get_embedding_dependency, get_memory_store_dependency
from app.extractor.schema import CallExtraction, EvidenceQuotes, NewMemoryItem
from app.extractor.service import GeminiSignalExtractor, format_transcript_for_extraction
from app.llm.client import ChatMessage
from app.main import app


class FakeExtractor:
    def __init__(self) -> None:
        self.last_open_followups: list[str] = []

    def extract(
        self,
        *,
        elder_name: str,
        messages: list[ChatMessage],
        open_followups: list[str] | None = None,
    ) -> CallExtraction:
        self.last_open_followups = list(open_followups or [])
        return CallExtraction(
            summary="Mummy took her morning BP tablet and said her knee feels better.",
            mood=4,
            sleep="good",
            meals="ate well",
            meds_taken="yes",
            pain_sites=[],
            evidence_quotes=EvidenceQuotes(
                meds="BP goli le li",
                pain="aaj ghutna theek hai",
            ),
            confidence=0.92,
            new_memories=[NewMemoryItem(fact="Had poha for breakfast", type="event")],
            closed_followups=["Ask how her knee feels today."],
        )


class FakeCompleteMemoryStore:
    def __init__(self) -> None:
        self.saved_payload: dict | None = None

    def load_memory_pack(self, **kwargs) -> MemoryPack:
        return MemoryPack(
            profile=ElderProfile(name="Mummy"),
            open_followups=["Ask how her knee feels today."],
        )

    def save_call(self, **kwargs) -> str | None:
        return "call-1"

    def close_followup(self, memory_id: str) -> None:
        return None

    def save_call_extraction(self, **kwargs) -> str | None:
        self.saved_payload = kwargs
        return "call-999"


def test_format_transcript_includes_open_followups() -> None:
    formatted = format_transcript_for_extraction(
        elder_name="Mummy",
        messages=[ChatMessage(role="user", content="Haan beta theek hoon.")],
        open_followups=["Ask about knee pain."],
    )
    assert "Ask about knee pain." in formatted
    assert "Mummy: Haan beta theek hoon." in formatted


def test_gemini_signal_extractor_parses_structured_json() -> None:
    sample_json = CallExtraction(
        summary="Slept well, took BP tablet.",
        mood=4,
        sleep="good",
        meals="unknown",
        meds_taken="yes",
        evidence_quotes=EvidenceQuotes(sleep="neend acchi aayi", meds="BP goli li"),
        confidence=0.9,
    ).model_dump_json()

    extractor = GeminiSignalExtractor(api_key="test-key")
    extractor._client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kwargs: SimpleNamespace(text=sample_json)
        )
    )

    result = extractor.extract(
        elder_name="Mummy",
        messages=[ChatMessage(role="user", content="Neend acchi aayi, BP goli li.")],
    )
    assert result.mood == 4
    assert result.meals == "unknown"
    assert result.meds_taken == "yes"
    assert result.evidence_quotes.meds == "BP goli li"


def test_complete_call_endpoint_extracts_and_persists() -> None:
    fake_ext = FakeExtractor()
    fake_store = FakeCompleteMemoryStore()
    app.dependency_overrides[get_extractor_dependency] = lambda: fake_ext
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake_store
    app.dependency_overrides[get_embedding_dependency] = lambda: None
    try:
        client = TestClient(app)
        res = client.post(
            "/calls/complete",
            json={
                "elder_name": "Mummy",
                "family_contact_name": "Swarit",
                "duration_seconds": 180,
                "messages": [
                    {"role": "assistant", "content": "Namaste Mummy!"},
                    {"role": "user", "content": "Aaj ghutna theek hai, BP goli le li."},
                ],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    body = res.json()
    assert body["call_id"] == "call-999"
    assert body["saved_to_db"] is True
    assert body["extraction"]["meds_taken"] == "yes"
    assert fake_ext.last_open_followups == ["Ask how her knee feels today."]
    assert fake_store.saved_payload is not None
    assert fake_store.saved_payload["duration_seconds"] == 180
