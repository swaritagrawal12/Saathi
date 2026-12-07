from fastapi.testclient import TestClient

from app.agent.safety import evaluate_call_ending, evaluate_live_safety
from app.api.chat import (
    get_embedding_dependency,
    get_llm_dependency,
    get_memory_store_dependency,
)
from app.llm.client import ChatMessage, LLMResult
from app.main import app


class FakeSafetyLLM:
    def __init__(self) -> None:
        self.last_system_prompt = ""

    def generate_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> LLMResult:
        self.last_system_prompt = system_prompt
        return LLMResult(
            text="Aap ghabraiye mat, main abhi Swarit ko bata rahi hoon. Kripya turant 112 par call karein.",
            model=model or "fake-gemini",
            latency_ms=25,
        )


class FakeSafetyStore:
    def __init__(self) -> None:
        self.recorded_alerts: list[dict[str, str]] = []

    def load_memory_pack(self, **kwargs):
        from app.agent.prompt import ElderProfile, MemoryPack

        return MemoryPack(
            profile=ElderProfile(
                name=kwargs["elder_name"],
                family_contact_name=kwargs.get("family_contact_name", "Swarit"),
            )
        )

    def record_live_safety_alert(self, *, elder_name: str, severity: str, message: str) -> bool:
        self.recorded_alerts.append(
            {"elder_name": elder_name, "severity": severity, "message": message}
        )
        return True


def test_evaluate_live_safety_detects_bilingual_emergencies() -> None:
    chest = evaluate_live_safety("Beta aaj subah se seene mein dard ho raha hai")
    assert chest is not None
    assert chest.triggered is True
    assert chest.category == "chest_pain"
    assert chest.severity == "critical"

    fall = evaluate_live_safety("Main bathroom mein fisal gayi thi abhi")
    assert fall is not None
    assert fall.category == "fall"

    breathing = evaluate_live_safety("Saans lene mein dikkat ho rahi hai")
    assert breathing is not None
    assert breathing.category == "breathing"


def test_evaluate_live_safety_ignores_normal_and_negated_statements() -> None:
    assert evaluate_live_safety("Haan beta, aaj mausam bahut achha hai") is None
    assert evaluate_live_safety("No chest pain today, feeling fresh") is None


def test_chat_triggers_live_safety_alert_and_persists_to_store() -> None:
    fake_llm = FakeSafetyLLM()
    fake_store = FakeSafetyStore()
    app.dependency_overrides[get_llm_dependency] = lambda: fake_llm
    app.dependency_overrides[get_memory_store_dependency] = lambda: fake_store
    app.dependency_overrides[get_embedding_dependency] = lambda: None
    try:
        client = TestClient(app)
        response = client.post(
            "/chat",
            json={
                "elder_name": "Mummy",
                "family_contact_name": "Swarit",
                "messages": [
                    {"role": "user", "content": "Beta mujhe abhi bahut tez chakkar aa raha hai"}
                ],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["safety_alert"] is not None
    assert body["safety_alert"]["triggered"] is True
    assert body["safety_alert"]["category"] == "fainting_dizziness"
    assert body["safety_alert"]["family_notified"] is True
    assert "URGENT SAFETY TRIGGER DETECTED" in fake_llm.last_system_prompt
    assert len(fake_store.recorded_alerts) == 1
    assert fake_store.recorded_alerts[0]["elder_name"] == "Mummy"


def test_evaluate_call_ending_and_chat_should_end_call() -> None:
    assert evaluate_call_ending("Achha beta bye, kal baat karenge") is True
    assert evaluate_call_ending("Theek hai main phone rakhti hoon") is True
    assert evaluate_call_ending("Good night Noor") is True
    assert evaluate_call_ending("Haan subah nashta kar liya") is False

    fake_llm = FakeSafetyLLM()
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
                "messages": [{"role": "user", "content": "Achha bye, ab rakhti hoon"}],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    assert res.json()["should_end_call"] is True
    assert "CALLER IS SAYING GOODBYE" in fake_llm.last_system_prompt


def test_chat_blocks_when_consent_not_granted() -> None:
    class UnconsentedStore:
        def load_memory_pack(self, **kwargs):
            from app.agent.prompt import ElderProfile, MemoryPack

            return MemoryPack(
                profile=ElderProfile(
                    name=kwargs["elder_name"],
                    family_contact_name="Swarit",
                    consent_granted=False,
                )
            )

    app.dependency_overrides[get_llm_dependency] = lambda: FakeSafetyLLM()
    app.dependency_overrides[get_memory_store_dependency] = lambda: UnconsentedStore()
    app.dependency_overrides[get_embedding_dependency] = lambda: None
    try:
        client = TestClient(app)
        res = client.post(
            "/chat",
            json={
                "elder_name": "Mummy",
                "family_contact_name": "Swarit",
                "messages": [],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 403
    assert "Consent required" in res.json()["detail"]
