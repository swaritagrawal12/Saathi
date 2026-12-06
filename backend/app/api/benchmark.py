import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

router = APIRouter(prefix="/benchmark", tags=["benchmark"])

ALLOWED_EXTENSIONS = {
    "audio/webm": ".webm",
    "audio/mp4": ".mp4",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
}
MAX_CLIP_BYTES = 10 * 1024 * 1024


class PromptItem(BaseModel):
    id: str
    category: str
    prompt: str
    keywords: list[str]
    recorded: bool = False
    filename: str | None = None


class SaveClipResponse(BaseModel):
    id: str
    filename: str
    bytes_saved: int


def get_clips_dir() -> Path:
    """Return the directory storing STT benchmark prompts and recorded audio clips."""
    return Path(__file__).resolve().parents[3] / "eval" / "stt_clips"


def _load_prompts(clips_dir: Path) -> list[dict]:
    manifest = clips_dir / "prompts.json"
    if not manifest.exists():
        raise HTTPException(status_code=500, detail="Benchmark prompts.json not found.")
    return json.loads(manifest.read_text(encoding="utf-8"))


def _find_existing_clip(clips_dir: Path, clip_id: str) -> str | None:
    for ext in (".webm", ".wav", ".mp4", ".ogg", ".mp3"):
        candidate = clips_dir / f"{clip_id}{ext}"
        if candidate.exists():
            return candidate.name
    return None


@router.get("/prompts", response_model=list[PromptItem])
def list_benchmark_prompts(
    clips_dir: Path = Depends(get_clips_dir),
) -> list[PromptItem]:
    """List the 20 STT benchmark sentences and whether each clip has been recorded."""
    prompts = _load_prompts(clips_dir)
    items: list[PromptItem] = []
    for entry in prompts:
        existing = _find_existing_clip(clips_dir, entry["id"])
        items.append(
            PromptItem(
                id=entry["id"],
                category=entry["category"],
                prompt=entry["prompt"],
                keywords=entry.get("keywords", []),
                recorded=existing is not None,
                filename=existing,
            )
        )
    return items


@router.post("/clips/{clip_id}", response_model=SaveClipResponse)
async def save_benchmark_clip(
    clip_id: str,
    file: UploadFile = File(...),
    clips_dir: Path = Depends(get_clips_dir),
) -> SaveClipResponse:
    """Save a recorded audio clip for a known benchmark prompt ID."""
    prompts = _load_prompts(clips_dir)
    valid_ids = {entry["id"] for entry in prompts}
    if clip_id not in valid_ids:
        raise HTTPException(status_code=404, detail=f"Unknown clip ID: {clip_id}")

    try:
        audio_bytes = await file.read()
    finally:
        await file.close()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Uploaded clip is empty.")
    if len(audio_bytes) > MAX_CLIP_BYTES:
        raise HTTPException(status_code=413, detail="Clip exceeds 10 MB limit.")

    base_mime = (file.content_type or "audio/webm").split(";", 1)[0].strip().lower()
    ext = ALLOWED_EXTENSIONS.get(base_mime, ".webm")

    clips_dir.mkdir(parents=True, exist_ok=True)
    for old_ext in (".webm", ".wav", ".mp4", ".ogg", ".mp3"):
        old_path = clips_dir / f"{clip_id}{old_ext}"
        if old_path.exists():
            old_path.unlink()

    target = clips_dir / f"{clip_id}{ext}"
    target.write_bytes(audio_bytes)

    return SaveClipResponse(
        id=clip_id,
        filename=target.name,
        bytes_saved=len(audio_bytes),
    )
