import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt
from app.agent.safety import evaluate_call_ending, evaluate_live_safety
from app.alerts.email import (
    AlertNotifier,
    EmailAlertPayload,
    ResendEmailNotifier,
)
from app.config import Settings, get_settings
from app.llm.client import ChatMessage, LLMClient, get_llm_client
from app.memory.embeddings import EmbeddingClient, GeminiEmbeddingClient
from app.memory.store import MemoryStore, PostgresMemoryStore

logger = logging.getLogger(__name__)
router = APIRouter()


class MessageItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    elder_name: str = Field(default="Mummy", min_length=1, max_length=80)
    family_contact_name: str = Field(default="Rahul", min_length=1, max_length=80)
    messages: list[MessageItem] = Field(default_factory=list)
    local_hour: int | None = Field(default=None, ge=0, le=23)
    local_time_label: str | None = Field(default=None, max_length=40)


class LiveSafetyAlert(BaseModel):
    triggered: bool = True
    severity: Literal["warning", "critical"] = "critical"
    category: str
    matched_phrase: str
    message: str
    family_notified: bool = False
    email_sent: bool = False


class ChatResponse(BaseModel):
    reply: str
    model: str
    latency_ms: int
    memory_loaded: bool = False
    followups_count: int = 0
    safety_alert: LiveSafetyAlert | None = None
    should_end_call: bool = False


def get_llm_dependency(settings: Settings = Depends(get_settings)) -> LLMClient:
    """FastAPI dependency that provides the configured LLMClient (easy to override in tests)."""
    try:
        return get_llm_client(settings)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def get_memory_store_dependency(
    settings: Settings = Depends(get_settings),
) -> MemoryStore | None:
    """Provide PostgresMemoryStore when DATABASE_URL is set, else stateless fallback."""
    if not settings.database_url:
        return None
    return PostgresMemoryStore(settings.database_url)


def get_embedding_dependency(
    settings: Settings = Depends(get_settings),
) -> EmbeddingClient | None:
    """Provide GeminiEmbeddingClient when GEMINI_API_KEY is set."""
    if not settings.gemini_api_key:
        return None
    return GeminiEmbeddingClient(
        api_key=settings.gemini_api_key,
        model=settings.embedding_model,
        dimensions=settings.embedding_dimensions,
    )


def get_alert_notifier_dependency(
    settings: Settings = Depends(get_settings),
) -> AlertNotifier:
    """Provide the Resend email notifier (gracefully skips when API key is unset)."""
    return ResendEmailNotifier(
        api_key=settings.resend_api_key,
        from_email=settings.alert_from_email,
    )


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    llm: LLMClient = Depends(get_llm_dependency),
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
    embedder: EmbeddingClient | None = Depends(get_embedding_dependency),
    notifier: AlertNotifier = Depends(get_alert_notifier_dependency),
    settings: Settings = Depends(get_settings),
) -> ChatResponse:
    """Run one conversational turn with Saathi using memory pack + 3-part prompt."""
    memory_pack = MemoryPack(
        profile=ElderProfile(
            name=payload.elder_name,
            family_contact_name=payload.family_contact_name,
        )
    )
    memory_loaded = False

    if memory_store is not None:
        try:
            query_embedding = None
            if embedder is not None and payload.messages:
                last_user = next(
                    (m.content for m in reversed(payload.messages) if m.role == "user"),
                    "",
                )
                if last_user:
                    query_embedding = embedder.embed(last_user)

            memory_pack = memory_store.load_memory_pack(
                elder_name=payload.elder_name,
                family_contact_name=payload.family_contact_name,
                query_embedding=query_embedding,
            )
            memory_loaded = True
        except Exception:
            logger.warning(
                "Falling back to stateless profile; failed to load memory for %s",
                payload.elder_name,
                exc_info=True,
            )

    if memory_loaded and not memory_pack.profile.consent_granted:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Consent required: please grant check-in consent for {payload.elder_name} "
                "before starting a call."
            ),
        )

    todays_goals = list(memory_pack.open_followups) if memory_pack.open_followups else None
    system_prompt = build_system_prompt(
        memory_pack=memory_pack,
        todays_goals=todays_goals,
        local_hour=payload.local_hour,
        local_time_label=payload.local_time_label,
    )

    last_user_msg = next(
        (m.content for m in reversed(payload.messages) if m.role == "user"),
        "",
    )
    safety_hit = evaluate_live_safety(last_user_msg) if last_user_msg else None
    should_end_call = (
        evaluate_call_ending(last_user_msg)
        if last_user_msg and safety_hit is None
        else False
    )
    safety_alert: LiveSafetyAlert | None = None
    if safety_hit is not None:
        family_contact = memory_pack.profile.family_contact_name or payload.family_contact_name
        system_prompt += (
            f"\n\nURGENT SAFETY TRIGGER DETECTED ({safety_hit.category}): "
            f"Respond calmly, express immediate care, tell {memory_pack.profile.name} you are "
            f"informing {family_contact} right away, and suggest calling 112 immediately."
        )
        family_notified = False
        if memory_store is not None and hasattr(memory_store, "record_live_safety_alert"):
            try:
                family_notified = bool(
                    memory_store.record_live_safety_alert(
                        elder_name=payload.elder_name,
                        severity=safety_hit.severity,
                        message=safety_hit.message,
                    )
                )
            except Exception:
                logger.warning("Failed to persist live safety alert", exc_info=True)
        email_sent = False
        recipient_email = settings.alert_fallback_email.strip() or None
        if memory_store is not None and hasattr(memory_store, "get_elder_alert_target"):
            try:
                target_email, resolved_contact = memory_store.get_elder_alert_target(
                    elder_name=payload.elder_name,
                    fallback_email=settings.alert_fallback_email,
                )
                if target_email:
                    recipient_email = target_email
                if resolved_contact:
                    family_contact = resolved_contact
            except Exception:
                logger.warning("Could not look up elder alert email", exc_info=True)
        if recipient_email:
            delivery = notifier.send_alert_email(
                EmailAlertPayload(
                    elder_name=payload.elder_name,
                    recipient_email=recipient_email,
                    family_contact_name=family_contact,
                    alert_type=f"live_{safety_hit.category}",
                    severity=safety_hit.severity,
                    message=safety_hit.message,
                )
            )
            email_sent = delivery.sent
        safety_alert = LiveSafetyAlert(
            triggered=True,
            severity="critical" if safety_hit.severity == "critical" else "warning",
            category=safety_hit.category,
            matched_phrase=safety_hit.matched_phrase,
            message=safety_hit.message,
            family_notified=family_notified or email_sent,
            email_sent=email_sent,
        )
    elif should_end_call:
        system_prompt += (
            "\n\nCALLER IS SAYING GOODBYE: Give a short, warm, loving closing in Noor's voice "
            "(for example: \"Theek hai, apna dhyan rakhiyega! Kal phir baat karenge, bye!\") "
            "and do NOT ask another follow-up question."
        )

    history = [ChatMessage(role=m.role, content=m.content) for m in payload.messages]

    try:
        result = llm.generate_reply(system_prompt=system_prompt, messages=history)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {exc}") from exc

    return ChatResponse(
        reply=result.text,
        model=result.model,
        latency_ms=result.latency_ms,
        memory_loaded=memory_loaded,
        followups_count=len(memory_pack.open_followups),
        safety_alert=safety_alert,
        should_end_call=should_end_call,
    )
