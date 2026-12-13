from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.agent.prompt import ElderProfile, MemoryPack
from app.api.calls import get_extractor_dependency
from app.api.chat import get_embedding_dependency, get_memory_store_dependency
from app.extractor.schema import (
    CallExtraction,
    DailyActivity,
    ElderNeed,
    EvidenceQuotes,
    NewMemoryItem,
)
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
            mood_reason="Sounded upbeat and relieved about knee improvement.",
            sleep="good",
            meals="ate well",
            meds_taken="yes",
            pain_sites=[],
            daily_activities=[
                DailyActivity(
                    activity="Took morning BP tablet",
                    status="completed",
                    time_hint="morning",
                    quote="BP goli le li",
                )
            ],
            elder_needs=[
                ElderNeed(
                    item="Kitchen tap washer repair",
                    category="repair",
                    urgency="normal",
                    quote="Kitchen ka nal tapak raha hai.",
                )
            ],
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


def test_live_emotion_endpoint_returns_emotion(monkeypatch) -> None:
    from app.api import calls as calls_api

    monkeypatch.setattr(
        calls_api,
        "detect_live_emotion",
        lambda **kwargs: calls_api.LiveEmotionResponse(
            mood=2, emotion="lonely", note="Sending warm company your way."
        ),
    )
    client = TestClient(app)
    res = client.post(
        "/calls/emotion",
        json={
            "elder_name": "Mummy",
            "messages": [{"role": "user", "content": "Aaj thoda akelepan lag raha hai."}],
        },
    )
    assert res.status_code == 200
    assert res.json() == {
        "mood": 2,
        "emotion": "lonely",
        "note": "Sending warm company your way.",
    }


def test_gemini_extractor_backfills_null_mood_and_meds() -> None:
    sample_json = CallExtraction(
        summary="Mummy said everything is fine and BP tablet was taken.",
        mood=None,
        meds_taken="unknown",
        confidence=0.85,
    ).model_dump_json()

    extractor = GeminiSignalExtractor(api_key="test-key")
    extractor._client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kwargs: SimpleNamespace(text=sample_json)
        )
    )

    result = extractor.extract(
        elder_name="Mummy",
        messages=[ChatMessage(role="user", content="Mummy theek hain, BP ki dawai le li")],
    )
    assert result.mood == 4
    assert result.meds_taken == "yes"
    assert result.mood_reason


def test_complete_call_falls_back_gracefully_on_503_outage() -> None:
    class Failing503Extractor:
        def extract(self, **kwargs) -> CallExtraction:
            raise RuntimeError("503 UNAVAILABLE. high demand")

    fake_store = FakeCompleteMemoryStore()
    app.dependency_overrides[get_extractor_dependency] = lambda: Failing503Extractor()
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake_store
    app.dependency_overrides[get_embedding_dependency] = lambda: None
    try:
        client = TestClient(app)
        res = client.post(
            "/calls/complete",
            json={
                "elder_name": "Mummy",
                "family_contact_name": "Swarit",
                "duration_seconds": 95,
                "messages": [
                    {"role": "assistant", "content": "Namaste Mummy!"},
                    {"role": "user", "content": "Haan beta sab theek hai, BP ki dawai le li."},
                ],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    body = res.json()
    assert body["call_id"] == "call-999"
    assert body["saved_to_db"] is True
    assert body["extraction"]["mood"] == 4
    assert body["extraction"]["meds_taken"] == "yes"
    assert "Mummy" in body["extraction"]["summary"]
