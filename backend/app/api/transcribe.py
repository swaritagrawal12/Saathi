from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.speech.stt import STTClient, get_stt_client

router = APIRouter()

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB cap per push-to-talk clip


class TranscribeResponse(BaseModel):
    transcript: str
    model: str
    latency_ms: int


def get_stt_dependency(settings: Settings = Depends(get_settings)) -> STTClient:
    """FastAPI dependency providing the configured STTClient."""
    try:
        return get_stt_client(settings)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_audio(
    file: UploadFile = File(...),
    language_hint: str = Form(default="hi-IN"),
    stt: STTClient = Depends(get_stt_dependency),
) -> TranscribeResponse:
    """Transcribe an uploaded push-to-talk audio clip into text."""
    try:
        audio_bytes = await file.read()
    finally:
        await file.close()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio clip exceeds 10 MB limit.")

    mime_type = file.content_type or "audio/webm"
    try:
        result = stt.transcribe(
            audio_bytes=audio_bytes,
            mime_type=mime_type,
            language_hint=language_hint,
        )
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"STT call failed: {exc}") from exc

    return TranscribeResponse(
        transcript=result.text,
        model=result.model,
        latency_ms=result.latency_ms,
    )
