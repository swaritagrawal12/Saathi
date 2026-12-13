import asyncio
import base64
from collections.abc import AsyncIterator
import json
import logging
import time
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agent.prompt import ElderProfile, MemoryPack, build_system_prompt
from app.agent.safety import evaluate_call_ending, evaluate_live_safety
from app.alerts.email import (
    AlertNotifier,
    EmailAlertPayload,
    ResendEmailNotifier,
)
from app.api.tts import get_tts_dependency
from app.config import Settings, get_settings
from app.llm.client import ChatMessage, LLMClient, get_llm_client
from app.memory.embeddings import EmbeddingClient, GeminiEmbeddingClient
from app.memory.store import MemoryStore, PostgresMemoryStore
from app.speech.tts import TTSClient, split_complete_sentences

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
    include_audio: bool = True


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


def _prepare_chat_context(
    payload: ChatRequest,
    memory_store: MemoryStore | None,
    embedder: EmbeddingClient | None,
    notifier: AlertNotifier,
    settings: Settings,
) -> tuple[str, MemoryPack, bool, LiveSafetyAlert | None, bool, list[ChatMessage]]:
    """Load MemoryPack, verify consent, evaluate live safety, and build system prompt."""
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
    return system_prompt, memory_pack, memory_loaded, safety_alert, should_end_call, history


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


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
    (
        system_prompt,
        memory_pack,
        memory_loaded,
        safety_alert,
        should_end_call,
        history,
    ) = _prepare_chat_context(payload, memory_store, embedder, notifier, settings)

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


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    llm: LLMClient = Depends(get_llm_dependency),
    tts: TTSClient = Depends(get_tts_dependency),
    memory_store: MemoryStore | None = Depends(get_memory_store_dependency),
    embedder: EmbeddingClient | None = Depends(get_embedding_dependency),
    notifier: AlertNotifier = Depends(get_alert_notifier_dependency),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Stream Noor's reply tokens + pipelined sentence audio clips via Server-Sent Events."""
    (
        system_prompt,
        memory_pack,
        memory_loaded,
        safety_alert,
        should_end_call,
        history,
    ) = _prepare_chat_context(payload, memory_store, embedder, notifier, settings)

    async def _synth_sentence(idx: int, sentence_text: str) -> dict[str, Any]:
        try:
            tts_res = await tts.synthesize(text=sentence_text, language_code="hi-IN")
            return {
                "ok": True,
                "index": idx,
                "text": sentence_text,
                "mime_type": tts_res.mime_type,
                "model": tts_res.model,
                "latency_ms": tts_res.latency_ms,
                "audio_b64": base64.b64encode(tts_res.audio_bytes).decode("ascii"),
            }
        except Exception as exc:
            logger.warning("Pipelined TTS failed for sentence %d: %s", idx, exc)
            return {
                "ok": False,
                "index": idx,
                "text": sentence_text,
                "detail": str(exc),
            }

    async def _event_stream() -> AsyncIterator[str]:
        started = time.perf_counter()
        loop = asyncio.get_running_loop()
        chunk_queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
        audio_tasks: dict[int, asyncio.Task[dict[str, Any]]] = {}
        next_sentence_idx = 0
        next_audio_emit_idx = 0
        first_audio_ms: int | None = None

        yield _sse_event(
            "meta",
            {
                "memory_loaded": memory_loaded,
                "followups_count": len(memory_pack.open_followups),
                "safety_alert": safety_alert.model_dump() if safety_alert else None,
                "should_end_call": should_end_call,
            },
        )

        def _produce_tokens() -> None:
            try:
                if hasattr(llm, "stream_reply"):
                    for token in llm.stream_reply(system_prompt=system_prompt, messages=history):
                        if token:
                            loop.call_soon_threadsafe(chunk_queue.put_nowait, ("delta", token))
                else:
                    res = llm.generate_reply(system_prompt=system_prompt, messages=history)
                    if res.text:
                        loop.call_soon_threadsafe(chunk_queue.put_nowait, ("delta", res.text))
                loop.call_soon_threadsafe(chunk_queue.put_nowait, ("eof", None))
            except Exception as exc:
                loop.call_soon_threadsafe(chunk_queue.put_nowait, ("error", str(exc)))

        producer_task = asyncio.create_task(asyncio.to_thread(_produce_tokens))
        full_chunks: list[str] = []
        sentence_buf = ""

        def _schedule_sentences(sentences: list[str]) -> list[str]:
            nonlocal next_sentence_idx
            events: list[str] = []
            for sent in sentences:
                idx = next_sentence_idx
                next_sentence_idx += 1
                events.append(_sse_event("sentence", {"index": idx, "text": sent}))
                if payload.include_audio:
                    audio_tasks[idx] = asyncio.create_task(_synth_sentence(idx, sent))
            return events

        def _drain_ready_audio() -> list[str]:
            nonlocal next_audio_emit_idx, first_audio_ms
            events: list[str] = []
            while next_audio_emit_idx in audio_tasks and audio_tasks[next_audio_emit_idx].done():
                task = audio_tasks.pop(next_audio_emit_idx)
                res = task.result()
                if res.get("ok"):
                    if first_audio_ms is None:
                        first_audio_ms = int((time.perf_counter() - started) * 1000)
                    events.append(_sse_event("audio", res))
                else:
                    events.append(_sse_event("tts_error", res))
                next_audio_emit_idx += 1
            return events

        try:
            while True:
                kind, value = await chunk_queue.get()
                if kind == "error":
                    yield _sse_event("error", {"detail": value})
                    return
                if kind == "eof":
                    break

                token = str(value)
                full_chunks.append(token)
                sentence_buf += token
                yield _sse_event("delta", {"text": token})

                ready_sentences, sentence_buf = split_complete_sentences(sentence_buf)
                for ev in _schedule_sentences(ready_sentences):
                    yield ev
                for ev in _drain_ready_audio():
                    yield ev

            tail_sentences, _ = split_complete_sentences(sentence_buf, flush=True)
            for ev in _schedule_sentences(tail_sentences):
                yield ev

            while next_audio_emit_idx in audio_tasks:
                pending_task = audio_tasks.pop(next_audio_emit_idx)
                try:
                    res = await asyncio.wait_for(pending_task, timeout=14.0)
                except asyncio.TimeoutError:
                    res = {
                        "ok": False,
                        "index": next_audio_emit_idx,
                        "text": "",
                        "detail": "Audio synthesis timed out",
                    }
                if res.get("ok"):
                    if first_audio_ms is None:
                        first_audio_ms = int((time.perf_counter() - started) * 1000)
                    yield _sse_event("audio", res)
                else:
                    yield _sse_event("tts_error", res)
                next_audio_emit_idx += 1

            await producer_task
            full_reply = "".join(full_chunks).strip()
            total_ms = int((time.perf_counter() - started) * 1000)
            yield _sse_event(
                "done",
                {
                    "reply": full_reply,
                    "latency_ms": total_ms,
                    "first_audio_ms": first_audio_ms,
                    "memory_loaded": memory_loaded,
                    "followups_count": len(memory_pack.open_followups),
                    "safety_alert": safety_alert.model_dump() if safety_alert else None,
                    "should_end_call": should_end_call,
                },
            )
        finally:
            for pending in audio_tasks.values():
                if not pending.done():
                    pending.cancel()
            if not producer_task.done():
                producer_task.cancel()

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
