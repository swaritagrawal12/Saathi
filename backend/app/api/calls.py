import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.chat import (
    MessageItem,
    get_embedding_dependency,
    get_memory_store_dependency,
)
from app.config import Settings, get_settings
from app.extractor.schema import CallExtraction
from app.extractor.service import SignalExtractor, get_signal_extractor
from app.llm.client import ChatMessage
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
        raise HTTPException(status_code=502, detail=f"Extraction failed: {exc}") from exc

    call_id: str | None = None
    saved_to_db = False
    if memory_store is not None:
        try:
            call_id = memory_store.save_call_extraction(
                elder_name=payload.elder_name,
                family_contact_name=payload.family_contact_name,
                transcript=[{"role": m.role, "content": m.content} for m in payload.messages],
                duration_seconds=payload.duration_seconds,
                extraction=extraction,
                embedder=embedder,
            )
            saved_to_db = call_id is not None
        except Exception:
            logger.warning("Failed to persist extracted call to Postgres", exc_info=True)

    return CompleteCallResponse(
        call_id=call_id,
        saved_to_db=saved_to_db,
        extraction=extraction,
    )
