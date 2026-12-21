"""Real loopback routes and worker protocol, without downloading dependencies."""

import errno
import json
import sqlite3
import sys
import threading
from dataclasses import replace
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import ai_worker
from handlers import inference, local_ai, triage
from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.schemas import PhotoReview
from photo_score.storage.cache import Cache
from server import app

SETUP = "/api/local-ai"
SCORE = "/api/inference/local-score"


def _mac(monkeypatch, arch, version):
    monkeypatch.setattr(
        local_ai,
        "platform",
        SimpleNamespace(
            system=lambda: "Darwin",
            machine=lambda: arch,
            mac_ver=lambda: (version, (), arch),
        ),
    )


@pytest.fixture
def engine(tmp_path, monkeypatch):
    _mac(monkeypatch, "arm64", "14.0")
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


def _installed(engine):
    _files(engine)
    engine.receipt.write_text(
        json.dumps({"identity": engine._identity(), "device": "cpu"})
    )


@pytest.mark.parametrize(
    "arch, version, qwen, curator",
    [
        ("arm64", "13.7.8", "macOS 14", "macOS 14"),
        ("arm64", "14.0", None, None),
        ("x86_64", "12.7", "Apple silicon", "macOS 13"),
        ("x86_64", "13.0", "Apple silicon", None),
        ("x86_64", "15.1", "Apple silicon", None),
    ],
)
def test_locked_mac_setup_requirements(
    engine, monkeypatch, tmp_path, arch, version, qwen, curator
):
    _mac(monkeypatch, arch, version)
    second = local_ai.LocalCurator(tmp_path)
    monkeypatch.setattr(local_ai, "curator", second)
    client = TestClient(app)
    for model, route, reason in (
        (engine, SETUP, qwen),
        (second, "/api/curator", curator),
    ):
        status = client.get(route).json()
        assert status["state"] == "missing"
        if reason is None:
            assert status["unsupported_reason"] is None
        else:
            assert reason in status["unsupported_reason"]
            with patch.object(model, "_install") as install:
                assert client.post(route + "/install").json() == status
                install.assert_not_called()
            assert not model.home.exists()


def test_mac_setup_guard_preserves_existing_installation(engine, monkeypatch):
    _installed(engine)
    _mac(monkeypatch, "arm64", "13.7")
    assert engine.status().state == "ready"
    assert engine.install().unsupported_reason is None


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


def _track_install(engine, monkeypatch):
    finished = threading.Event()
    install = engine._install

    def tracked_install():
        try:
            install()
        finally:
            finished.set()

    monkeypatch.setattr(engine, "_install", tracked_install)
    return finished


def test_cancel_is_idempotent_and_stops_before_downloading(engine, monkeypatch):
    started = threading.Event()
    finished = _track_install(engine, monkeypatch)
    spawn = engine._spawn

    def wait_for_cancel(args, offline):
        assert "--install" not in args
        process = spawn(
            [sys.executable, "-c", "import threading; threading.Event().wait(10)"],
            offline,
        )
        started.set()
        return process

    monkeypatch.setattr(engine, "_spawn", wait_for_cancel)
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


@pytest.mark.parametrize("damaged", ["{", '{"critique":42}'])
def test_corrupt_critique_does_not_hide_cached_scores(engine, tmp_path, damaged):
    photos = tmp_path / "album"
    photos.mkdir()
    photo = photos / "1.png"
    Image.new("RGB", (18, 12), "blue").save(photo)
    client = TestClient(app)
    with patch.object(engine, "_review", return_value=review()) as worker:
        request = {"image_path": str(photo)}
        first = client.post(SCORE, json=request).json()
        with sqlite3.connect(tmp_path / "test.db") as connection:
            connection.execute(
                "UPDATE inference_results SET raw_response = ?", (damaged,)
            )
        replay = client.post(SCORE, json=request).json()
        assert replay["cached"] and replay["final_score"] == first["final_score"]
        assert replay["explanation"] and not replay["improvements"]
        config = {"mode": "local", "directory": str(photos), "target": "1"}
        start = client.post("/api/triage/start", json=config).json()
        result = client.get("/api/triage/" + start["job_id"] + "/results").json()
        assert result["pass1_survivors"] == 1
        assert result["selected_photos"][0]["image_id"] == first["image_id"]
        worker.assert_called_once()


@pytest.mark.parametrize("failure", [None, OSError(errno.ENOEXEC, "private")])
def test_failed_launch_offers_explicit_repair_and_reuses_weights(
    engine, monkeypatch, tmp_path, failure
):
    _installed(engine)
    (engine.home / "python").mkdir()
    weights = engine.manager.path / "model.safetensors"
    original = weights.stat().st_mtime_ns
    # The unmocked case launches the empty, non-executable test file.
    with (
        patch.object(engine, "_spawn", wraps=engine._spawn, side_effect=failure),
        pytest.raises(ModelNotAvailableError, match="Repair Local AI setup") as exc,
    ):
        engine.analyze_photo("a", tmp_path / "a.png", engine.model_version)
    assert "private" not in str(exc.value)
    client = TestClient(app)
    status = client.get(SETUP).json()
    assert status["state"] == "missing" and status["repair_required"]
    # A restart must not make a broken runtime look ready again.
    assert local_ai.LocalAI(tmp_path).status().repair_required
    assert engine.python.exists() and (engine.home / "python").exists()
    spawn = engine._spawn

    def fake_setup(args, offline):
        assert not offline
        if "--install" in args:
            script = 'print(\'{"device":"cpu"}\')'
        else:
            assert "sync" in args
            assert not engine.python.exists() and not (engine.home / "python").exists()
            engine.python.parent.mkdir(parents=True)
            engine.python.touch()
            script = ""
        return spawn([sys.executable, "-c", script], offline)

    monkeypatch.setattr(engine, "_spawn", fake_setup)
    finished = _track_install(engine, monkeypatch)
    assert client.post(SETUP + "/install").json()["state"] == "installing"
    assert finished.wait(5)
    assert client.get(SETUP).json()["state"] == "ready"
    assert not local_ai.LocalAI(tmp_path).status().repair_required
    assert weights.stat().st_mtime_ns == original
    assert weights.read_text() == "{}"


def test_memory_pressure_during_launch_leaves_installation_ready(engine, tmp_path):
    _installed(engine)
    with (
        patch.object(engine, "_spawn", side_effect=OSError(errno.ENOMEM, "private")),
        pytest.raises(LocalInferenceError, match="memory"),
    ):
        engine.analyze_photo("a", tmp_path / "a.png", engine.model_version)
    assert engine.status().state == "ready"
    assert not engine.status().repair_required
    assert engine.receipt.is_file()


def test_worker_reuses_process_recovers_and_releases(engine, monkeypatch, tmp_path):
    _installed(engine)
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
    assert engine.status().state == "ready"
    process = engine._worker
    _, response = engine.analyze_photo(
        "ok", tmp_path / "é\n space.png", engine.model_version
    )
    assert response == review() and engine._worker is process
    with pytest.raises(LocalInferenceError, match="stopped"):
        engine.analyze_photo("fail", tmp_path / "stop.png", engine.model_version)
    assert engine._worker is None and process.poll() is not None
    assert engine.status().state == "ready"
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


@pytest.mark.parametrize(
    ("arch", "version", "supported"),
    [
        ("arm64", "14.8", False),
        ("x86_64", "15.0", False),
        ("arm64", "15.0", True),
        ("arm64", "26.0", True),
    ],
)
@pytest.mark.parametrize(
    ("name", "worker", "total"),
    [
        ("siglip", local_ai.LocalSiglip, local_ai.siglip_model.CHECKPOINT.size),
        (
            "qwen-vision",
            local_ai.LocalQwenVision,
            local_ai.qwen_vision_model.CHECKPOINT.size,
        ),
        ("scene-models", local_ai.LocalSceneModels, 1_867_871_142),
    ],
)
def test_mlx_setup_requirements(
    tmp_path, monkeypatch, arch, version, supported, name, worker, total
):
    _mac(monkeypatch, arch, version)
    monkeypatch.setattr(local_ai.siglip_model, "platform", local_ai.platform)
    engine = worker(tmp_path)
    monkeypatch.setattr(local_ai, name.replace("-", "_"), engine)
    client = TestClient(app)
    route = f"/api/{name}"
    snapshot = client.get(route).json()
    assert snapshot["state"] == "missing"
    assert snapshot["total"] == total
    assert (snapshot["unsupported_reason"] is None) is supported
    assert engine._python_command("--serve")[-2:] == ["--serve", name]
    if not supported:
        with patch.object(engine, "_install") as install:
            status = client.post(route + "/install").json()
        assert engine.label in status["unsupported_reason"]
        assert "macOS 15" in status["unsupported_reason"]
        install.assert_not_called()


def test_mlx_extra_keeps_offline_qwen_and_curator_installations(engine, tmp_path):
    _files(engine)
    second = local_ai.LocalCurator(tmp_path)
    visual = (
        local_ai.LocalSiglip(tmp_path),
        local_ai.LocalQwenVision(tmp_path),
        local_ai.LocalSceneModels(tmp_path),
    )
    for model in (second, *visual):
        model.manager.path.mkdir(parents=True)
        for item in model.manager.artifacts:
            (model.manager.path / item.filename).touch()
    assert engine._identity()["packages"] == local_ai.LOCK_04
    assert second._identity()["packages"] == local_ai.LOCK_05
    for model in visual:
        assert model._identity()["packages"] == local_ai.LOCK_06
    models = (engine, second, *visual)
    assert len({model.home for model in models}) == len(models)
    assert len({model.manager.path for model in models}) == len(models)


@pytest.mark.parametrize("model_id", ["qwen-vision", "scene-models"])
def test_visual_setup_repair_and_removal_are_isolated(
    engine, tmp_path, monkeypatch, model_id
):
    _installed(engine)
    if model_id == "scene-models":
        model = local_ai.scene_model
        tiny = tuple(replace(item, size=2) for item in model.CHECKPOINTS)
        monkeypatch.setattr(model, "CHECKPOINTS", tiny)
        vision = local_ai.LocalSceneModels(tmp_path)
    else:
        model = local_ai.qwen_vision_model
        monkeypatch.setattr(model, "CHECKPOINT", replace(model.CHECKPOINT, size=2))
        vision = local_ai.LocalQwenVision(tmp_path)
    monkeypatch.setattr(local_ai.siglip_model, "supported", lambda: True)
    siglip = local_ai.LocalSiglip(tmp_path)
    siglip.home.mkdir()
    siglip.manager.path.mkdir(parents=True)
    monkeypatch.setattr(local_ai, "siglip", siglip)
    monkeypatch.setattr(local_ai, model_id.replace("-", "_"), vision)
    assert vision.home == tmp_path / model_id
    weights = [vision.manager.path / item.filename for item in vision.manager.artifacts]
    client = TestClient(app)
    route = "/api/" + model_id
    vision.manager.path.mkdir(parents=True)
    for weight in weights[:-1]:
        weight.write_bytes(b"ok")
    partial = weights[-1].with_suffix(".part")
    partial.write_bytes(b"x")
    status = client.get(route).json()
    assert status["state"] == "missing" and status["downloaded"] == status["total"] - 1
    spawn = vision._spawn
    calls = []

    def fake_setup(args, offline):
        assert not offline
        calls.append(args)
        if "--install" in args:
            assert args[-2:] == ["--install", model_id]
            if partial.exists():
                partial.write_bytes(b"ok")
                partial.replace(weights[-1])
            script = 'print(\'{"stage":"checking"}\\n{"device":"mps"}\')'
        else:
            assert args[args.index("--extra") + 1] == "siglip"
            assert not vision.python.exists()
            vision.python.parent.mkdir(parents=True)
            vision.python.touch()
            script = ""
        return spawn([sys.executable, "-c", script], offline)

    monkeypatch.setattr(vision, "_spawn", fake_setup)
    finished = _track_install(vision, monkeypatch)
    for repair in (False, True):
        finished.clear()
        assert client.get(route).json()["repair_required"] == repair
        assert client.post(route + "/install").json()["state"] == "installing"
        assert finished.wait(5)
        assert client.get(route).json()["state"] == "ready"
        assert client.post(route + "/cancel").json()["device"] == "mps"
        if not repair:
            original = [weight.stat().st_mtime_ns for weight in weights]
            with (
                patch.object(vision, "_spawn", side_effect=PermissionError),
                pytest.raises(
                    ModelNotAvailableError, match=f"Repair {vision.label} setup"
                ),
            ):
                vision.assess(tmp_path / "test.png")
    assert len(calls) == 4
    assert [weight.stat().st_mtime_ns for weight in weights] == original
    for weight in weights:
        weight.rename(partial)
        assert client.get(route).json()["state"] == "missing"
        partial.rename(weight)
        assert client.get(route).json()["state"] == "ready"
    assert client.delete(route).status_code == 400
    assert client.delete(route + "?confirm=true").json()["state"] == "missing"
    assert not vision.home.exists() and not vision.manager.path.exists()
    assert siglip.home.exists() and siglip.manager.path.exists()
    assert engine.status().state == "ready"


def test_mlx_workers_release_only_the_idle_peer(tmp_path, monkeypatch):
    siglip = local_ai.LocalSiglip(tmp_path)
    vision = local_ai.LocalQwenVision(tmp_path)
    scenes = local_ai.LocalSceneModels(tmp_path)
    workers = (siglip, vision, scenes)
    monkeypatch.setattr(local_ai, "siglip", siglip)
    monkeypatch.setattr(local_ai, "qwen_vision", vision)
    monkeypatch.setattr(local_ai, "scene_models", scenes)

    def fake_worker(worker, assessment):
        worker.home.mkdir()
        monkeypatch.setattr(worker, "_device", lambda: "mps")
        spawn = worker._spawn

        def serve(args, offline):
            assert offline and args[-2:] == ["--serve", worker.model]
            assert all(
                other._worker is None for other in workers if other is not worker
            )
            payload = json.dumps({"assessment": assessment})
            script = f"import sys\nfor _ in sys.stdin: print({payload!r}, flush=True)"
            return spawn([sys.executable, "-c", script], offline)

        monkeypatch.setattr(worker, "_spawn", serve)

    fake_worker(siglip, {"score": 0.6, "embedding": "A" * 18432})
    fake_worker(vision, {"embedding": "A" * 16384})
    pair = local_ai.scene_model.Assessment.from_vectors(
        np.eye(1, 1024)[0], np.eye(1, 768)[0]
    )
    fake_worker(scenes, pair.model_dump())
    photo = tmp_path / "test.png"
    try:
        siglip.assess(photo)
        first = siglip._worker
        with siglip._request:
            siglip.release_if_unused()
            assert first.poll() is None
        assert isinstance(vision.assess(photo), local_ai.qwen_vision_model.Assessment)
        assert first.poll() is not None
        second = vision._worker
        vision.assess(photo)
        assert vision._worker is second
        assert scenes.assess(photo) == pair
        assert second.poll() is not None
        third = scenes._worker
        siglip.assess(photo)
        assert third.poll() is not None
        # A cached pass can skip either earlier worker entirely.
        scenes.assess(photo)
        vision.assess(photo)
        siglip.assess(photo)
        vision._stage = "model"
        siglip.assess(photo)
        assert vision._stage == "model" and not vision._cancel.is_set()
    finally:
        siglip.close()
        vision.close()
        scenes.close()


@pytest.mark.parametrize("model_id", ["qwen-vision", "scene-models"])
def test_visual_worker_downloads_only_during_setup(capsys, model_id):
    manager, client, _ = ai_worker.EDITORS[model_id]
    if model_id == "scene-models":
        result = local_ai.scene_model.Assessment.from_vectors(
            np.eye(1, 1024)[0], np.eye(1, 768)[0]
        )
    else:
        result = local_ai.qwen_vision_model.Assessment(embedding="A" * 16384)
    with (
        patch.object(manager, "download_model") as download,
        patch.object(client, "load") as load,
        patch.object(client, "assess", side_effect=[InvalidReview(), result]),
        patch.object(sys, "stdin", StringIO('"bad.png"\n"ok.png"\n')),
    ):
        ai_worker.run_editor(True, model_id)
        download.assert_called_once()
        ai_worker.run_editor(False, model_id)
        download.assert_called_once()
        assert load.call_count == 2
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [
        {"stage": "checking"},
        {"device": "mps"},
        {"invalid": True},
        {"assessment": result.model_dump()},
    ]


def test_scene_worker_can_switch_edits_in_one_process(tmp_path, capsys, monkeypatch):
    photo = (tmp_path / "é\n photo.png").resolve()
    normal = local_ai.scene_model.Assessment.from_vectors(
        np.eye(1, 1024)[0], np.eye(1, 768)[0]
    )
    stages = local_ai.scene_stages.Assessment.from_vectors(
        np.eye(*local_ai.scene_stages.PE_SHAPE), np.eye(*local_ai.scene_stages.FG_SHAPE)
    )
    requests = [str(photo), {"path": str(photo), "with_stages": True}]
    lines = "".join(json.dumps(request) + "\n" for request in requests)
    with (
        patch.object(sys, "stdin", StringIO(lines)),
        patch.object(ai_worker.SceneModels, "load") as load,
        patch.object(ai_worker.SceneModels, "assess", return_value=normal) as assess,
        patch.object(
            ai_worker.SceneModels, "assess_with_stages", return_value=(normal, stages)
        ) as both,
    ):
        ai_worker.run_editor(False, "scene-models")
    load.assert_called_once()
    assess.assert_called_once_with(photo)
    both.assert_called_once_with(photo)

    # Feed the exact worker responses back through the desktop pipe reader.
    process = Mock(stdin=StringIO(), stdout=StringIO(capsys.readouterr().out))
    process.poll.return_value = None
    worker = local_ai.LocalSceneModels(tmp_path)
    monkeypatch.setattr(worker, "_device", lambda: "mps")
    monkeypatch.setattr(worker, "_spawn", Mock(return_value=process))
    try:
        assert worker.assess(photo) == normal
        assert worker.assess_with_stages(photo) == (normal, stages)
        worker._spawn.assert_called_once_with(
            worker._python_command("--serve"), offline=True
        )
        assert [
            json.loads(line) for line in process.stdin.getvalue().splitlines()
        ] == requests
    finally:
        worker.close()


def test_joint_scene_response_requires_both_valid_assessments(tmp_path):
    worker = local_ai.LocalSceneModels(tmp_path)
    normal = local_ai.scene_model.Assessment.from_vectors(
        np.eye(1, 1024)[0], np.eye(1, 768)[0]
    ).model_dump()
    for reply in ({"assessment": normal}, {"assessment": normal, "stages": normal}):
        with (
            patch.object(worker, "_call", return_value=reply),
            pytest.raises(LocalInferenceError, match="stopped"),
        ):
            worker.assess_with_stages(tmp_path / "photo.png")
