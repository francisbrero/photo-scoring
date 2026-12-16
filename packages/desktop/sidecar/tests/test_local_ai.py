"""Real loopback routes and worker protocol, without downloading dependencies."""

import json
import sys
import threading
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from handlers import inference, local_ai, triage
from photo_score.inference.errors import InvalidReview, LocalInferenceError
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.schemas import PhotoReview
from photo_score.storage.cache import Cache
from server import app

SETUP = "/api/local-ai"
SCORE = "/api/inference/local-score"


@pytest.fixture
def engine(tmp_path, monkeypatch):
    engine = local_ai.LocalAI(tmp_path)
    for module in (local_ai, inference, triage):
        monkeypatch.setattr(module, "local_ai", engine)
    for module in (inference, triage):
        monkeypatch.setattr(module, "Cache", lambda: Cache(tmp_path / "test.db"))
    monkeypatch.setattr(triage, "_triage_jobs", {})
    monkeypatch.setenv("OPENROUTER_API_KEY", "never-send")
    monkeypatch.setenv("HF_TOKEN", "private")
    monkeypatch.setenv("PYTHONPATH", "/ignored")
    yield engine
    engine.close()


def _files(engine):
    engine.python.parent.mkdir(parents=True, exist_ok=True)
    engine.python.touch()
    engine.manager.path.mkdir(parents=True, exist_ok=True)
    for filename in (
        "config.json",
        "tokenizer_config.json",
        "tokenizer.json",
        "preprocessor_config.json",
        "chat_template.json",
        "model.safetensors",
    ):
        (engine.manager.path / filename).write_text("{}")


def test_install_download_check_and_confirm_removal(engine, tmp_path, monkeypatch):
    client = TestClient(app)
    assert client.get(SETUP).json()["state"] == "missing"
    pending = engine.manager.path / ".cache/huggingface/download"
    pending.mkdir(parents=True)
    (pending / "large.incomplete").write_bytes(b"partial")
    assert client.get(SETUP).json()["downloaded"] == 7
    calls = []
    spawn = engine._spawn

    def fake_setup(args, offline):
        assert not offline
        calls.append(args)
        _files(engine)
        output = (
            ['{"stage":"checking"}', '{"device":"mps"}'] if "--install" in args else []
        )
        script = "\n".join(f"print({s!r})" for s in output)
        return spawn([sys.executable, "-c", script], offline)

    monkeypatch.setattr(engine, "_spawn", fake_setup)
    engine._install()
    assert len(calls) == 2
    assert "--frozen" in calls[0] and "--no-build" in calls[0]
    assert "--install" in calls[1]
    result = client.get(SETUP).json()
    assert result["state"] == "ready" and result["device"] == "mps"
    # Already installed. No network or new install.
    assert client.post(SETUP + "/install").json()["state"] == "ready"
    assert len(calls) == 2
    engine.receipt.write_text("invalid")
    assert client.get(SETUP).json()["state"] == "missing"
    assert client.delete(SETUP).status_code == 400
    with engine._request:
        assert client.delete(SETUP + "?confirm=true").status_code == 409
    other = engine.manager.model_dir / "other"
    other.mkdir()
    cache = tmp_path / "cache.db"
    cache.write_text("preserved")
    assert client.delete(SETUP + "?confirm=true").json()["state"] == "missing"
    assert not engine.home.exists() and not engine.manager.path.exists()
    assert other.is_dir() and cache.read_text() == "preserved"


def test_cancel_is_idempotent_and_stops_before_downloading(engine, monkeypatch):
    started = threading.Event()
    finished = threading.Event()
    spawn = engine._spawn
    install = engine._install

    def wait_for_cancel(args, offline):
        assert "--install" not in args
        process = spawn(
            [sys.executable, "-c", "import threading; threading.Event().wait(10)"],
            offline,
        )
        started.set()
        return process

    def tracked_install():
        try:
            install()
        finally:
            finished.set()

    monkeypatch.setattr(engine, "_spawn", wait_for_cancel)
    monkeypatch.setattr(engine, "_install", tracked_install)
    assert engine.install().state == "installing"
    assert started.wait(5)
    assert engine.install().state == "installing"
    assert engine.cancel().stage == "stopping"
    assert finished.wait(5)
    assert engine.cancel().state == "missing"
    assert not engine.status().error and not engine.receipt.exists()


def test_setup_error_is_actionable_and_does_not_expose_secrets(engine):
    with patch.object(engine, "_spawn", side_effect=OSError("private")):
        engine._install()
    assert engine.status().state == "error"
    assert (
        "libraries" in engine.status().error and "private" not in engine.status().error
    )
    for offline in (False, True):
        env = engine._environment(offline)
        assert not {"HF_TOKEN", "OPENROUTER_API_KEY", "PYTHONPATH"} & env.keys()
        assert env["HF_HUB_OFFLINE"] == str(int(offline))


def review(score=0.8):
    return PhotoReview(
        composition=score,
        subject_strength=score,
        visual_appeal=score,
        sharpness=0.8,
        exposure_balance=0.8,
        noise_level=0.7,
        description="A field of flowers.",
        critique="The red flowers stand out.",
        tip="Crop the left edge.",
    )


def test_worker_reuses_process_recovers_and_releases(engine, monkeypatch, tmp_path):
    engine.home.mkdir()
    monkeypatch.setattr(engine, "_device", lambda: "cpu")
    # Use a small subprocess to check the actual pipe framing and lifecycle.
    payload = json.dumps({"review": review().model_dump()})
    script = f"""
import json,sys,os
assert os.environ["HF_HUB_OFFLINE"] == "1"
for line in sys.stdin:
    name = json.loads(line)
    if "broken" in name:
        print(json.dumps({{"invalid": True}}),flush=True)
    elif "stop" in name:
        break
    else:
        print({payload!r},flush=True)
"""
    monkeypatch.setattr(
        engine, "_python_command", lambda arg: [sys.executable, "-I", "-c", script]
    )
    with pytest.raises(InvalidReview):
        engine.analyze_photo("broken", tmp_path / "broken.png", engine.model_version)
    process = engine._worker
    _, response = engine.analyze_photo(
        "ok", tmp_path / "é\n space.png", engine.model_version
    )
    assert response == review() and engine._worker is process
    with pytest.raises(LocalInferenceError, match="stopped"):
        engine.analyze_photo("fail", tmp_path / "stop.png", engine.model_version)
    assert engine._worker is None and process.poll() is not None
    engine.analyze_photo("ok", tmp_path / "another.png", engine.model_version)
    engine.close()
    assert engine._worker is None and engine._idle is None


def test_local_triage_and_individual_reviews_share_cli_cache(
    engine, tmp_path, monkeypatch
):
    photos = tmp_path / "pictures"
    photos.mkdir()
    damaged = photos / "0.png"
    damaged.write_bytes(b"bad")
    for n in (1, 2, 3):
        Image.new("RGB", (45, 32), (20, n, 64)).save(photos / f"{n}.png")
    (photos / "copy.png").write_bytes((photos / "1.png").read_bytes())
    client = TestClient(app)
    first = {"image_path": str(photos / "1.png")}
    assert client.post(SCORE, json=first).status_code == 409
    cache = Cache(tmp_path / "test.db")
    assert (
        engine.model_name == QwenLocalClient.model_name
        and engine.model_version == QwenLocalClient.model_version
    )

    def predict(path: Path):
        if path == damaged:
            raise InvalidReview("Bad input")
        return review(int(path.stem) * 0.3)

    monkeypatch.setattr(triage, "get_auth_token", lambda: "already-logged-in")
    with (
        patch.object(engine, "_review", side_effect=predict) as worker,
        patch.object(inference, "cloud_score_image", side_effect=AssertionError),
        patch.object(triage, "analyze_grid_via_cloud", side_effect=AssertionError),
        patch.object(triage, "TriageSelector", side_effect=AssertionError),
    ):
        assert client.post(SCORE, json={"image_path": str(damaged)}).status_code == 422
        initial = client.post(SCORE, json=first).json()
        assert initial["description"] == review().description
        assert initial["explanation"] == review().critique
        assert initial["improvements"] == [review().tip]
        assert not initial["cached"]
        assert cache.get_attributes(
            initial["image_id"], engine.model_name, engine.model_version
        )
        assert client.post(SCORE, json=first).json()["cached"]
        request = {
            "mode": "local",
            "directory": str(photos),
            "target": "2",
            "criteria": "standout",
        }
        start = client.post("/api/triage/start", json=request).json()
        assert start["estimated_grids"] == 0 and start["photo_count"] == 4
        picks = client.get("/api/triage/" + start["job_id"] + "/results").json()
        assert picks["pass1_survivors"] == 3
        assert [
            (row["filename"], row["rating"]) for row in picks["selected_photos"]
        ] == [("3.png", 90), ("2.png", 60)]
        assert worker.call_count == 5  # Three photos and two attempts at the bad input.
    assert client.post(SCORE, json={"image_path": str(photos / "3.png")}).json()[
        "cached"
    ]
    assert (
        client.post(
            "/api/triage/start", json={**request, "criteria": "custom"}
        ).status_code
        == 400
    )
