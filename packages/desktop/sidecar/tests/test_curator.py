"""Exercise the Curator setup, worker protocol and real triage routes offline."""

import json
import sys
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from handlers import local_ai, triage
from photo_score.inference.local.curator import ARTIFACTS, TOTAL_BYTES, Assessment
from photo_score.storage.cache import Cache
from server import app


def test_separate_lifecycle_and_worker(tmp_path, monkeypatch):
    client = TestClient(app)
    engine = local_ai.LocalCurator(tmp_path)
    monkeypatch.setattr(local_ai, "curator", engine)
    qwen = local_ai.LocalAI(tmp_path)
    monkeypatch.setattr(local_ai, "local_ai", qwen)
    qwen.home.mkdir()
    qwen.manager.path.mkdir(parents=True)
    route = "/api/curator"
    assert client.get(route).json()["total"] == TOTAL_BYTES
    assert client.get(route).json()["state"] == "missing"
    calls = []
    spawn = engine._spawn

    def fake(args, offline):
        calls.append((args, offline))
        if "--serve" in args:
            assert offline and args[-1] == "curator"
            return spawn(
                [
                    sys.executable,
                    "-c",
                    (
                        'import sys,json\nfor line in sys.stdin: print(json.dumps({"assessment": '
                        '{"score":0.45,"embedding":"A"*4096}}),flush=True)'
                    ),
                ],
                offline,
            )
        assert not offline
        engine.python.parent.mkdir(parents=True, exist_ok=True)
        engine.python.touch()
        engine.manager.path.mkdir(parents=True, exist_ok=True)
        for file in ARTIFACTS:
            with (engine.manager.path / file.filename).open("wb") as out:
                out.truncate(file.size)
        script = 'print(\'{"device":"cpu"}\')' if "--install" in args else ""
        return spawn([sys.executable, "-c", script], offline)

    monkeypatch.setattr(engine, "_spawn", fake)
    try:
        engine._install()
        assert calls[0][0][calls[0][0].index("--extra") + 1] == "curator"
        assert calls[1][0][-2:] == ["--install", "curator"]
        assert client.get(route).json()["state"] == "ready"
        assert client.get("/api/local-ai").json()["state"] == "missing"
        assert engine.assess(tmp_path / "fake.png").score == 0.45
        assert engine.assess(tmp_path / "again.png").score == 0.45
        assert len(calls) == 3
        assert client.delete(route).status_code == 400
        assert client.delete(route + "?confirm=true").json()["state"] == "missing"
        assert not engine.home.exists() and not engine.manager.path.exists()
        assert qwen.home.exists() and qwen.manager.path.exists()
    finally:
        engine.close()


def test_curator_ranks_and_checks_against_prior_picks(tmp_path, monkeypatch):
    client = TestClient(app)
    engine = local_ai.LocalCurator(tmp_path)
    monkeypatch.setattr(local_ai, "curator", engine)
    monkeypatch.setattr(triage, "curator", engine)
    monkeypatch.setattr(triage, "_triage_jobs", {})
    monkeypatch.setattr(triage, "Cache", lambda: Cache(tmp_path / "db"))
    photos = tmp_path / "photos"
    keepers = tmp_path / "keepers"
    photos.mkdir()
    keepers.mkdir()
    for i in range(1, 11):
        Image.new("RGB", (20, 20), (0, i, 30)).save(photos / f"{i}.png")
    (keepers / "my.png").write_bytes((photos / "9.png").read_bytes())
    args = {
        "directory": str(photos),
        "mode": "curator",
        "target": "30%",
        "keeper_folder": str(keepers),
    }
    start = "/api/triage/start"
    assert client.post(start, json={**args, "criteria": "quality"}).status_code == 400
    assert client.post(start, json={**args, "mode": "account"}).status_code == 400

    def assess(path):
        return Assessment(score=int(path.stem) / 10, embedding="A" * 4096)

    with (
        patch.object(triage.curator, "assess", side_effect=assess) as worker,
        patch.object(triage, "ScoringPipeline", side_effect=AssertionError),
        patch.object(triage, "TriageSelector", side_effect=AssertionError),
        patch.object(triage, "analyze_grid_via_cloud", side_effect=AssertionError),
    ):
        for config in (args, {**args, "criteria": "keepers"}):
            if "criteria" in config:
                # The first pass filled the cache. Unsupported setup must still
                # allow a repeat pass with saved reviews alone.
                monkeypatch.setattr(
                    local_ai, "_unsupported_reason", lambda extra: "Requires macOS 14."
                )
                status = client.get("/api/curator").json()
                assert status["state"] == "missing" and status["unsupported_reason"]
            task = client.post(start, json=config).json()
            assert task["estimated_grids"] == 0
            result = client.get("/api/triage/" + task["job_id"] + "/results").json()
            assert result["criteria"] == "keepers"
            assert result["keeper_report"]["passed"]
            assert result["keeper_report"]["hits"] == 1
            assert [r["filename"] for r in result["selected_photos"]] == [
                "10.png",
                "9.png",
                "8.png",
            ]
            assert "embedding" not in json.dumps(result)
        assert worker.call_count == 10
