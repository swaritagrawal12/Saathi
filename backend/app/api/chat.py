import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt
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


class ChatResponse(BaseModel):
    reply: str
    model: str
    latency_ms: int
    memory_loaded: bool = False
    followups_count: int = 0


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


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    llm: LLMClient = Depends(get_llm_dependency),
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
    embedder: EmbeddingClient | None = Depends(get_embedding_dependency),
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

    todays_goals = list(memory_pack.open_followups) if memory_pack.open_followups else None
    system_prompt = build_system_prompt(
        memory_pack=memory_pack,
        todays_goals=todays_goals,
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
    )
