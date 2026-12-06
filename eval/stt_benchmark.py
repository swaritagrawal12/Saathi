"""Compare STT models on recorded Hindi/Hinglish clips.

Usage:
    backend/.venv/bin/python eval/stt_benchmark.py
    backend/.venv/bin/python eval/stt_benchmark.py --models whisper-base,whisper-small
"""

import argparse
import json
from pathlib import Path
import statistics
import sys
import time

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.speech.metrics import compute_wer, keyword_recall  # noqa: E402
from app.speech.stt import GeminiSTTClient, LocalWhisperSTTClient, STTClient  # noqa: E402

CLIPS_DIR = ROOT_DIR / "eval" / "stt_clips"
RESULTS_PATH = ROOT_DIR / "eval" / "results" / "stt_benchmark.json"
AUDIO_EXTS = (".webm", ".wav", ".mp4", ".ogg", ".mp3")
MIME_BY_EXT = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
}


def find_recorded_clips() -> list[tuple[dict, Path]]:
    manifest = CLIPS_DIR / "prompts.json"
    prompts = json.loads(manifest.read_text(encoding="utf-8"))
    found: list[tuple[dict, Path]] = []
    for entry in prompts:
        for ext in AUDIO_EXTS:
            path = CLIPS_DIR / f"{entry['id']}{ext}"
            if path.exists():
                found.append((entry, path))
                break
    return found


def build_stt_client(model_spec: str) -> STTClient:
    if model_spec.startswith("whisper-"):
        size = model_spec.split("whisper-", 1)[1]
        return LocalWhisperSTTClient(model_size=size)
    settings = get_settings()
    return GeminiSTTClient(api_key=settings.gemini_api_key, model=model_spec)


def evaluate_model(
    model_spec: str,
    clips: list[tuple[dict, Path]],
    delay_seconds: float = 0.0,
) -> dict:
    try:
        client = build_stt_client(model_spec)
    except Exception as exc:
        return {"model": model_spec, "error": str(exc), "clips": []}

    per_clip: list[dict] = []
    for idx, (entry, path) in enumerate(clips):
        if idx > 0 and delay_seconds > 0:
            time.sleep(delay_seconds)
        audio_bytes = path.read_bytes()
        mime_type = MIME_BY_EXT.get(path.suffix.lower(), "audio/webm")
        try:
            res = client.transcribe(
                audio_bytes=audio_bytes,
                mime_type=mime_type,
                language_hint="hi-IN",
            )
            wer = compute_wer(entry["prompt"], res.text)
            kw_rec = keyword_recall(entry.get("keywords", []), res.text)
            per_clip.append(
                {
                    "id": entry["id"],
                    "reference": entry["prompt"],
                    "hypothesis": res.text,
                    "wer": round(wer, 4),
                    "keyword_recall": round(kw_rec, 4),
                    "latency_ms": res.latency_ms,
                }
            )
        except Exception as exc:
            per_clip.append(
                {
                    "id": entry["id"],
                    "reference": entry["prompt"],
                    "error": str(exc),
                }
            )

    scored = [c for c in per_clip if "error" not in c]
    summary = {
        "model": model_spec,
        "clips_scored": len(scored),
        "clips_failed": len(per_clip) - len(scored),
        "avg_wer": round(statistics.mean(c["wer"] for c in scored), 4) if scored else None,
        "avg_keyword_recall": (
            round(statistics.mean(c["keyword_recall"] for c in scored), 4) if scored else None
        ),
        "median_latency_ms": (
            int(statistics.median(c["latency_ms"] for c in scored)) if scored else None
        ),
        "clips": per_clip,
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Saathi STT benchmark.")
    parser.add_argument(
        "--models",
        default="whisper-base,whisper-small,gemini-3.5-flash-lite",
        help="Comma-separated STT models to compare.",
    )
    args = parser.parse_args()
    models = [m.strip() for m in args.models.split(",") if m.strip()]

    clips = find_recorded_clips()
    if not clips:
        print(f"No recorded clips found in {CLIPS_DIR}.")
        print("Open http://localhost:3000/benchmark to record the 20 clips first.")
        sys.exit(1)

    print(f"Found {len(clips)} recorded clip(s). Evaluating: {', '.join(models)}\n")
    reports = [
        evaluate_model(
            model,
            clips,
            delay_seconds=0.0 if model.startswith("whisper-") else 4.3,
        )
        for model in models
    ]

    print(f"{'Model':<24} {'Scored':>6} {'Avg WER':>9} {'KW Recall':>10} {'Median ms':>10}")
    print("-" * 64)
    for rep in reports:
        if rep.get("error"):
            print(f"{rep['model']:<24} SKIPPED ({rep['error']})")
            continue
        wer_str = f"{rep['avg_wer'] * 100:.1f}%" if rep["avg_wer"] is not None else "n/a"
        kw_str = (
            f"{rep['avg_keyword_recall'] * 100:.1f}%"
            if rep["avg_keyword_recall"] is not None
            else "n/a"
        )
        lat_str = f"{rep['median_latency_ms']} ms" if rep["median_latency_ms"] is not None else "n/a"
        print(
            f"{rep['model']:<24} {rep['clips_scored']:>6} {wer_str:>9} {kw_str:>10} {lat_str:>10}"
        )

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps({"results": reports}, indent=2), encoding="utf-8")
    print(f"\nSaved full results to {RESULTS_PATH}")


if __name__ == "__main__":
    main()
