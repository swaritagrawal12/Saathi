from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt
from app.config import Settings, get_settings
from app.llm.client import ChatMessage, LLMClient, get_llm_client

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


def get_llm_dependency(settings: Settings = Depends(get_settings)) -> LLMClient:
    """FastAPI dependency that provides the configured LLMClient (easy to override in tests)."""
    try:
        return get_llm_client(settings)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    llm: LLMClient = Depends(get_llm_dependency),
) -> ChatResponse:
    """Run one conversational turn with Saathi using the 3-part system prompt."""
    memory_pack = MemoryPack(
        profile=ElderProfile(
            name=payload.elder_name,
            family_contact_name=payload.family_contact_name,
        )
    )
    system_prompt = build_system_prompt(memory_pack=memory_pack)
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
    )
