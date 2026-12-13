from collections.abc import AsyncIterator
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.speech.tts import EdgeTTSClient, TTSClient, get_tts_client, select_edge_voice

logger = logging.getLogger(__name__)
router = APIRouter()


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    language_code: str = Field(default="hi-IN", min_length=2, max_length=16)


def get_tts_dependency(settings: Settings = Depends(get_settings)) -> TTSClient:
    """FastAPI dependency providing the configured TTSClient."""
    try:
        return get_tts_client(settings)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/tts")
async def synthesize_speech(
    payload: TTSRequest,
    tts: TTSClient = Depends(get_tts_dependency),
) -> Response:
    """Convert Saathi's reply text into natural Indian Hinglish audio."""
    try:
        result = await tts.synthesize(
            text=payload.text,
            language_code=payload.language_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("TTS synthesis failed")
        raise HTTPException(status_code=502, detail=f"TTS call failed: {exc}") from exc

    return Response(
        content=result.audio_bytes,
        media_type=result.mime_type,
        headers={
            "X-TTS-Model": result.model,
            "X-TTS-Latency-Ms": str(result.latency_ms),
            "X-TTS-Cache": "HIT" if result.latency_ms == 0 else "MISS",
        },
    )


@router.post("/tts/stream")
async def stream_speech(
    payload: TTSRequest,
    tts: TTSClient = Depends(get_tts_dependency),
) -> StreamingResponse:
    """Stream MP3 audio bytes progressively as TTS chunks become available."""
    cleaned = payload.text.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Cannot synthesize empty text.")

    if isinstance(tts, EdgeTTSClient):
        async def _chunk_gen() -> AsyncIterator[bytes]:
            async for chunk in tts.stream_chunks(
                text=cleaned,
                language_code=payload.language_code,
            ):
                yield chunk

        return StreamingResponse(
            _chunk_gen(),
            media_type="audio/mpeg",
            headers={
                "X-TTS-Model": select_edge_voice(cleaned, tts._voice_name),
                "Cache-Control": "no-store",
            },
        )

    result = await tts.synthesize(text=cleaned, language_code=payload.language_code)
    return StreamingResponse(
        iter([result.audio_bytes]),
        media_type=result.mime_type,
        headers={
            "X-TTS-Model": result.model,
            "X-TTS-Latency-Ms": str(result.latency_ms),
        },
    )
