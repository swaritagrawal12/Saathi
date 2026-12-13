import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.alerts.email import AlertNotifier
from app.api.chat import (
    MessageItem,
    get_alert_notifier_dependency,
    get_embedding_dependency,
    get_memory_store_dependency,
)
from app.config import Settings, get_settings
from app.extractor.schema import CallExtraction
from app.extractor.service import (
    SignalExtractor,
    build_fallback_extraction,
    get_signal_extractor,
)
from app.llm.client import ChatMessage, generate_content_with_retry, is_transient_llm_error
from app.memory.embeddings import EmbeddingClient
from app.memory.store import MemoryStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/calls", tags=["calls"])


class CompleteCallRequest(BaseModel):
    elder_name: str = Field(default="Mummy", min_length=1, max_length=80)
    family_contact_name: str = Field(default="Swarit", min_length=1, max_length=80)
    duration_seconds: int | None = Field(default=None, ge=0)
    messages: list[MessageItem] = Field(default_factory=list)


class CompleteCallResponse(BaseModel):
    call_id: str | None
    saved_to_db: bool
    extraction: CallExtraction


class LiveEmotionRequest(BaseModel):
    elder_name: str = Field(default="Mummy", min_length=1, max_length=80)
    messages: list[MessageItem] = Field(default_factory=list)


class LiveEmotionResponse(BaseModel):
    mood: int = Field(ge=1, le=5)
    emotion: Literal[
        "joyful", "content", "calm", "tired", "lonely", "pain", "worried"
    ] = "content"
    note: str = Field(default="Here and listening warmly.", max_length=80)


def detect_live_emotion(
    *,
    elder_name: str,
    messages: list[MessageItem],
    settings: Settings,
) -> LiveEmotionResponse:
    """Detect real-time elder emotion from recent turns for the live companion."""
    if not messages or not settings.gemini_api_key:
        return LiveEmotionResponse(
            mood=4, emotion="content", note="Warmly listening with you."
        )

    recent_lines = "\n".join(
        f"{elder_name if m.role == 'user' else 'Saathi'}: {m.content}"
        for m in messages[-4:]
    )
    client = genai.Client(api_key=settings.gemini_api_key)
    response, _ = generate_content_with_retry(
        client,
        model=settings.llm_model_extractor,
        contents=f"Recent dialogue:\n{recent_lines}",
        config=types.GenerateContentConfig(
            system_instruction=(
                "Read the elder's latest messages (Hindi, English, or Hinglish) and classify "
                "their current emotional state accurately: mood 1 (hurt/emergency/distressed) to "
                "5 (joyful/cheerful), emotion tag, and a short 4-8 word warm companion note "
                "addressed kindly to the elder."
            ),
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=LiveEmotionResponse,
        ),
    )
    return LiveEmotionResponse.model_validate_json(response.text or "{}")


@router.post("/emotion", response_model=LiveEmotionResponse)
def get_live_emotion(
    payload: LiveEmotionRequest,
    settings: Settings = Depends(get_settings),
) -> LiveEmotionResponse:
    """Fast non-blocking emotion check so Noor reacts accurately mid-conversation."""
    try:
        return detect_live_emotion(
            elder_name=payload.elder_name,
            messages=payload.messages,
            settings=settings,
        )
    except Exception:
        logger.warning("Live emotion detection fallback", exc_info=True)
        return LiveEmotionResponse(
            mood=4, emotion="content", note="Right here listening with you."
        )


def get_extractor_dependency(
    settings: Settings = Depends(get_settings),
) -> SignalExtractor:
    """FastAPI dependency providing the configured SignalExtractor."""
    try:
        return get_signal_extractor(settings)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/complete", response_model=CompleteCallResponse)
def complete_call(
    payload: CompleteCallRequest,
    extractor: SignalExtractor = Depends(get_extractor_dependency),
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
    embedder: EmbeddingClient | None = Depends(get_embedding_dependency),
    notifier: AlertNotifier = Depends(get_alert_notifier_dependency),
    settings: Settings = Depends(get_settings),
) -> CompleteCallResponse:
    """Extract structured signals from a completed call and persist to Supabase."""
    open_followups: list[str] = []
    if memory_store is not None:
        try:
            pack = memory_store.load_memory_pack(
                elder_name=payload.elder_name,
                family_contact_name=payload.family_contact_name,
            )
            open_followups = list(pack.open_followups)
        except Exception:
            logger.warning("Could not load open followups before extraction", exc_info=True)

    history = [ChatMessage(role=m.role, content=m.content) for m in payload.messages]
    try:
        extraction = extractor.extract(
            elder_name=payload.elder_name,
            messages=history,
            open_followups=open_followups,
        )
    except Exception as exc:
        if is_transient_llm_error(exc):
            logger.warning(
                "Using fallback extraction for %s after transient LLM error: %s",
                payload.elder_name,
                exc,
            )
            extraction = build_fallback_extraction(
                elder_name=payload.elder_name,
                messages=history,
            )
        else:
            raise HTTPException(status_code=502, detail=f"Extraction failed: {exc}") from exc

    call_id: str | None = None
    saved_to_db = False
    if memory_store is not None:
        try:
            save_kwargs = dict(
                elder_name=payload.elder_name,
                family_contact_name=payload.family_contact_name,
                transcript=[{"role": m.role, "content": m.content} for m in payload.messages],
                duration_seconds=payload.duration_seconds,
                extraction=extraction,
                embedder=embedder,
            )
            if hasattr(memory_store, "_persist_trends_for_elder_id"):
                save_kwargs["notifier"] = notifier
                save_kwargs["fallback_email"] = settings.alert_fallback_email
            call_id = memory_store.save_call_extraction(**save_kwargs)
            saved_to_db = call_id is not None
        except Exception:
            logger.warning("Failed to persist extracted call to Postgres", exc_info=True)

    return CompleteCallResponse(
        call_id=call_id,
        saved_to_db=saved_to_db,
        extraction=extraction,
    )
