import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.benchmark import get_clips_dir
from app.main import app


def _seed_prompts(tmp_path: Path) -> None:
    prompts = [
        {
            "id": "clip_01",
            "category": "greeting",
            "prompt": "Namaste beta.",
            "keywords": ["namaste", "beta"],
        }
    ]
    (tmp_path / "prompts.json").write_text(json.dumps(prompts), encoding="utf-8")


def test_benchmark_prompts_and_clip_upload(tmp_path: Path) -> None:
    _seed_prompts(tmp_path)
    app.dependency_overrides[get_clips_dir] = lambda: tmp_path
    try:
        client = TestClient(app)

        initial = client.get("/benchmark/prompts")
        assert initial.status_code == 200
        assert initial.json()[0]["recorded"] is False

        upload = client.post(
            "/benchmark/clips/clip_01",
            files={"file": ("take1.webm", b"webm-audio-data", "audio/webm;codecs=opus")},
        )
        assert upload.status_code == 200
        assert upload.json()["filename"] == "clip_01.webm"
        assert (tmp_path / "clip_01.webm").read_bytes() == b"webm-audio-data"

        after = client.get("/benchmark/prompts")
        assert after.status_code == 200
        assert after.json()[0]["recorded"] is True
        assert after.json()[0]["filename"] == "clip_01.webm"
    finally:
        app.dependency_overrides.clear()


def test_benchmark_rejects_unknown_clip_id(tmp_path: Path) -> None:
    _seed_prompts(tmp_path)
    app.dependency_overrides[get_clips_dir] = lambda: tmp_path
    try:
        client = TestClient(app)
        res = client.post(
            "/benchmark/clips/../../evil",
            files={"file": ("clip.webm", b"123", "audio/webm")},
        )
        assert res.status_code == 404
    finally:
        app.dependency_overrides.clear()
