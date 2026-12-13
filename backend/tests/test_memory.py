from types import SimpleNamespace

import pytest

from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt
from app.memory.embeddings import GeminiEmbeddingClient, format_vector
from app.memory.store import (
    PostgresMemoryStore,
    estimate_tokens,
    trim_memory_pack_to_budget,
)


def test_format_vector_formats_pgvector_literal() -> None:
    assert format_vector([0.5, -0.25]) == "[0.50000000,-0.25000000]"


def test_trim_memory_pack_keeps_under_budget_and_preserves_followups() -> None:
    pack = MemoryPack(
        profile=ElderProfile(name="Mummy", medicines=["BP tablet"]),
        recent_summaries=[f"Call summary {i}: " + ("word " * 80) for i in range(3)],
        open_followups=["Ask about right knee pain."],
        relevant_memories=[f"Older memory {i}: " + ("fact " * 80) for i in range(5)],
    )

    trimmed = trim_memory_pack_to_budget(pack, max_tokens=220)
    rendered = build_system_prompt(
        memory_pack=trimmed,
        todays_goals=trimmed.open_followups,
    )
    memory_section = rendered.split("MEMORY PACK (for this call):", 1)[-1]

    assert estimate_tokens(memory_section) <= 220
    assert trimmed.open_followups == ["Ask about right knee pain."]
    assert len(trimmed.relevant_memories) == 0


def test_gemini_embedding_client_calls_embed_content() -> None:
    captured: dict[str, object] = {}

    def fake_embed_content(*, model: str, contents: str, config: object) -> object:
        captured["model"] = model
        captured["contents"] = contents
        captured["config"] = config
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.3])])

    client = GeminiEmbeddingClient(api_key="test-key", dimensions=768)
    client._client = SimpleNamespace(models=SimpleNamespace(embed_content=fake_embed_content))

    vec = client.embed("knee pain")
    assert vec == [0.1, 0.2, 0.3]
    assert captured["model"] == "gemini-embedding-001"
    assert captured["config"].output_dimensionality == 768


def test_postgres_memory_store_parses_elder_calls_and_memories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeResult:
        def __init__(self, one=None, many=None):
            self._one = one
            self._many = many or []

        def fetchone(self):
            return self._one

        def fetchall(self):
            return self._many

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql: str, params=()):
            if "from public.elders" in sql:
                return FakeResult(
                    one={
                        "id": "elder-1",
                        "name": "Mummy",
                        "preferred_language": "Hinglish",
                        "medicines": ["BP tablet"],
                        "interests": ["Kishore Kumar"],
                        "family_contacts": [{"name": "Swarit"}],
                    }
                )
            if "from public.calls" in sql:
                return FakeResult(many=[{"summary": "Yesterday: mild knee pain."}])
            if "type = 'follow_up'" in sql:
                return FakeResult(many=[{"fact": "Ask about knee pain today."}])
            if "embedding <=>" in sql:
                return FakeResult(many=[{"fact": "Grandson Aarav won science fair."}])
            return FakeResult()

    store = PostgresMemoryStore("postgresql://fake")
    monkeypatch.setattr(store, "_connect", lambda: FakeConn())

    pack = store.load_memory_pack(elder_name="Mummy", query_embedding=[0.1, 0.2])

    assert pack.profile.name == "Mummy"
    assert pack.profile.family_contact_name == "Swarit"
    assert pack.recent_summaries == ["Yesterday: mild knee pain."]
    assert pack.open_followups == ["Ask about knee pain today."]
    assert pack.relevant_memories == ["Grandson Aarav won science fair."]


def test_postgres_memory_store_update_elder_profile_pin_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executed: list[tuple[str, tuple]] = []

    class FakeResult:
        def __init__(self, one=None):
            self._one = one

        def fetchone(self):
            return self._one

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql: str, params=()):
            executed.append((sql, tuple(params)))
            return FakeResult(
                one={
                    "id": "0438debc-67c6-4589-aa18-1e15c3633012",
                    "name": "Mummy",
                    "preferred_language": "Hinglish",
                    "call_time": "10:00",
                    "medicines": [],
                    "interests": [],
                    "family_contacts": [],
                    "avatar_url": None,
                    "phone": None,
                    "consent_date": None,
                    "has_family_pin": True,
                }
            )

        def commit(self):
            return None

    store = PostgresMemoryStore("postgresql://fake")
    monkeypatch.setattr(store, "_connect", lambda: FakeConn())

    updated = store.update_elder_profile(
        elder_id="0438debc-67c6-4589-aa18-1e15c3633012",
        family_pin="2468",
    )

    assert updated is not None
    assert updated["has_family_pin"] is True
    assert len(executed) == 1
    sql, params = executed[0]
    assert "set family_pin_hash = %s" in sql
    assert "trim(%s)" not in sql
    assert "%s is not null" not in sql
    assert len(params) == 2
    assert params[0].startswith("pbkdf2_sha256$")
    assert params[1] == "0438debc-67c6-4589-aa18-1e15c3633012"
