"""Exercise blind reviews and exact keeper comparisons through the desktop API."""

import asyncio
import json
import threading
from base64 import b64decode, b64encode
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
from fastapi import BackgroundTasks, HTTPException
from fastapi.testclient import TestClient
from PIL import Image, ImageEnhance

from handlers import review_session, triage
from photo_score.inference.errors import InvalidReview, ModelNotAvailableError
from photo_score.inference.local import (
    apple,
    curator,
    qwen_vision,
    scene_models,
    scene_stages,
    siglip,
)
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.models import CLI_REVISION, DEFAULT_VISION_MODEL
from photo_score.storage import cache
from photo_score.storage.models import NormalizedAttributes
from server import app

BASE = "/api/triage"
REFERENCE = BASE + "/reference"


@pytest.fixture
def client(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A keeper test attempted a network request")

    # The in-process TestClient uses its own transport.
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden)
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setattr(triage, "_triage_jobs", {})
    monkeypatch.setattr(triage, "get_auth_token", lambda: "fixture")
    monkeypatch.setenv("OPENROUTER_API_KEY", "never-used")
    return TestClient(app)


@pytest.fixture
def album(tmp_path):
    folder = tmp_path / "album"
    folder.mkdir()
    scene = Image.effect_mandelbrot((192, 128), (-2, -1, 1, 1), 100).convert("RGB")
    scene.save(folder / "a.png")
    ImageEnhance.Brightness(scene).enhance(0.85).save(folder / "b.png")
    for i in range(4):
        Image.new("RGB", (24, 24), (25 * i, 60, 130)).save(folder / f"flat-{i}.png")
    (folder / "bad.jpg").write_bytes(b"damaged")
    (folder / "duplicate.png").write_bytes((folder / "a.png").read_bytes())
    return folder


def _reference(client, album):
    response = client.get(REFERENCE, params={"directory": str(album)})
    assert response.status_code == 200
    return response.json()


def _run(client, album, **options):
    config = {"directory": str(album), "target": "30%", "group_similar": True}
    start = client.post(BASE + "/start", json={**config, **options})
    assert start.status_code == 200
    assert start.json()["estimated_grids"] == 0
    url = f"{BASE}/{start.json()['job_id']}"
    assert client.get(url + "/status").json()["status"] == "completed"
    return client.get(url + "/results").json()


def _nested_album(album):
    for day, size in enumerate((3, 6, 8), 1):
        child = album / str(day)
        child.mkdir()
        for i in range(size):
            Image.new("RGB", (24, 24), (i, day, 97)).save(child / f"{i}.png")


@pytest.mark.parametrize("weight", [60, 0, 37, 100])
@pytest.mark.parametrize("saved_only", [False, True])
def test_library_uses_only_cached_scores_with_full_slider_precision(
    client, album, weight, monkeypatch, saved_only
):
    (album / "bad.jpg").unlink()
    ref = _reference(client, album)
    keys = sorted(row["image_id"] for row in ref["photos"])
    assert len(keys) == 6  # Exact copies count once.
    cache_db = cache.Cache()
    scores = {}
    for i, key in enumerate(keys):
        # Two scores look identical when displayed, but sort differently.
        visual, technical = (0.25 + i * 0.00001, 0.8 - i * 0.00002)
        cache_db.store_attributes(
            NormalizedAttributes(
                image_id=key,
                composition=visual,
                subject_strength=visual,
                visual_appeal=visual,
                sharpness=technical,
                exposure_balance=technical,
                noise_level=technical,
                model_name=DEFAULT_VISION_MODEL,
                model_version=CLI_REVISION,
            )
        )
        total = weight * visual + (100 - weight) * technical
        scores[key] = round(total, 2) if weight == 60 else total
    expected = sorted(keys, key=scores.get, reverse=True)
    cache_db.save_keepers(ref["collection_id"], [expected[0]])
    monkeypatch.delenv("OPENROUTER_API_KEY")
    library = {"backend": "openrouter", "weight": weight, "scores": scores}
    out = _run(
        client,
        album,
        mode="library",
        library=library,
        saved_only=saved_only,
        check_blind=True,
        group_similar=False,
    )
    label = f"Library · OpenRouter · {weight}% aesthetic"
    assert out["primary_ranking"] == label
    assert out["keeper_report"]["hits"] == 1
    assert [r["method"] for r in out["saved_rankings"]] == [label]
    ordered = out["selected_photos"] + out["remaining_photos"]
    assert [p["image_id"] for p in ordered] == expected
    assert [p["rating"] for p in ordered] == [scores[k] for k in expected]


def test_comparison_survives_reload_without_supplying_the_ranking(client, album):
    (album / "bad.jpg").unlink()
    options = dict(mode="quick", criteria="quality", group_similar=False)
    original = _run(client, album, **options)
    order = original["selected_photos"] + original["remaining_photos"]
    # Give the display snapshot an opposite order. It must not be used by
    # the scorer, or weaken validation when a library ranking is requested.
    snapshot = {
        "backend": "quick",
        "weight": 60,
        "scores": {p["image_id"]: i for i, p in enumerate(order)},
    }
    out = _run(client, album, **options, compare_library=snapshot)
    assert out["selected_photos"] + out["remaining_photos"] == order
    active = client.get(BASE + "/active", params={"resume": out["job_id"]}).json()
    assert active["config"]["compare_library"] == snapshot
    assert active["config"]["library"] is None
    config = {"directory": str(album), "mode": "library", "library": snapshot}
    assert client.post(BASE + "/start", json=config).status_code == 409
    for mode in ("library", "account", "openrouter"):
        response = client.post(
            BASE + "/start",
            json={
                "directory": str(album),
                "mode": mode,
                "library": snapshot if mode == "library" else None,
                "compare_library": snapshot,
            },
        )
        assert response.status_code == 400


def test_library_rejects_stale_incomplete_or_wrong_model_without_rescoring(
    client, album
):
    (album / "bad.jpg").unlink()
    result = _run(
        client, album, mode="quick", criteria="portfolio", group_similar=False
    )
    photos = result["selected_photos"] + result["remaining_photos"]
    scores = {p["image_id"]: p["rating"] for p in photos}
    library = {"backend": "quick", "weight": 60, "scores": scores}
    config = {"directory": str(album), "mode": "library"}

    def start(**changes):
        return client.post(
            BASE + "/start", json={**config, "library": {**library, **changes}}
        )

    assert client.post(BASE + "/start", json=config).status_code == 400
    assert start(backend="local").status_code == 409
    assert start(weight=120).status_code == 422
    key = photos[0]["image_id"]
    assert start(scores={**scores, key: scores[key] - 0.0001}).status_code == 409
    assert (
        start(scores={k: v for k, v in scores.items() if k != key}).status_code == 409
    )
    assert set(triage._triage_jobs) == {result["job_id"]}
    assert start().status_code == 200
    Image.new("RGB", (40, 40)).save(album / "new.png")
    assert start().status_code == 409


def test_travel_edit_preserves_order_on_expansion_and_in_saved_comparisons(
    client, album, monkeypatch
):
    (album / "bad.jpg").unlink()
    ref = _reference(client, album)
    photos = ref["photos"]
    keys = sorted(r["image_id"] for r in photos)
    cache_db = cache.Cache()
    cache_db.save_keepers(ref["collection_id"], [keys[0]])
    for i, key in enumerate(keys):
        vector = [0.0] * 768
        vector[max(0, i - 1)] = 1.0  # The two highest ratings show the same subject.
        scene = apple.Scene(
            embedding=b64encode(apple.FEATURE_PRINT.pack(*vector)),
            people=0,
            second=i * 5,
        )
        cache_db.store_inference(
            key, apple.SCENE_MODEL, apple.revision(), scene.model_dump(mode="json")
        )
        cache_db.store_inference(
            key,
            apple.MODEL,
            apple.revision(),
            {"score": 0.9 - i / 100, "utility": False},
        )
    monkeypatch.setattr(
        apple, "scene", lambda _: pytest.fail("A cached feature was recomputed")
    )
    opts = {"mode": "apple-highlights", "check_blind": True, "group_similar": False}
    first = _run(client, album, **opts, target="2")
    bigger = _run(client, album, **opts, target="5")
    assert first["primary_ranking"] == "Travel highlights"
    assert [r["image_id"] for r in first["alternatives"][keys[0]]] == [keys[1]]
    assert first["reviewed_extras"] == []
    assert first["selected_photos"] == bigger["selected_photos"][:2]
    assert [p["image_id"] for p in first["selected_photos"]] == [keys[0], keys[2]]
    assert all(
        p["rating"] is None
        for p in first["selected_photos"] + first["remaining_photos"]
    )
    assert first["saved_keeper_ranks"][keys[0]] == {
        "Travel highlights": 1,
        "Apple Vision": 1,
    }


@pytest.mark.parametrize(
    ("mode", "title"),
    [("apple-editor", "Travel editor"), ("apple-siglip", "Travel editor · SigLIP")],
)
def test_travel_editor_uses_model_and_vision_features_without_raw_scores(
    client, album, monkeypatch, mode, title
):
    (album / "bad.jpg").unlink()
    ref = _reference(client, album)
    keys = sorted(r["image_id"] for r in ref["photos"])
    db = cache.Cache()
    db.save_keepers(ref["collection_id"], [keys[0]])
    for i, key in enumerate(keys):
        vector = [0.0] * 768
        vector[i] = 1.0
        encoded = b64encode(apple.FEATURE_PRINT.pack(*vector)).decode()
        db.store_inference(
            key,
            apple.SCENE_MODEL,
            apple.revision(),
            {"embedding": encoded, "people": 0.0, "second": None},
        )
        model = curator
        if mode == "apple-siglip":
            encoded = b64encode(
                siglip.CHANNEL.pack(*(vector + [0.0] * 384)) * 3
            ).decode()
            model = siglip
        db.store_inference(
            key, model.MODEL, model.REVISION, {"embedding": encoded, "score": 0.7}
        )
    monkeypatch.setattr(apple, "assess", lambda _: pytest.fail("Unused Apple rating"))
    monkeypatch.setattr(triage.curator, "assess", lambda _: pytest.fail("Cache miss"))
    monkeypatch.setattr(triage.siglip, "assess", lambda _: pytest.fail("Cache miss"))
    opts = {"mode": mode, "check_blind": True, "group_similar": False}
    small = _run(client, album, **opts, target="1")
    large = _run(client, album, **opts, target="3")
    assert small["primary_ranking"] == title
    assert small["selected_photos"] == large["selected_photos"][:1]
    all_photos = small["selected_photos"] + small["remaining_photos"]
    assert sorted(p["image_id"] for p in all_photos) == keys
    assert all(p["rating"] is None for p in all_photos)
    assert small["saved_keeper_ranks"][keys[0]] == {
        **({"Curator": 1} if mode == "apple-editor" else {}),
        title: next(i for i, p in enumerate(all_photos, 1) if p["image_id"] == keys[0]),
    }


@pytest.mark.parametrize(
    "mode,title",
    [
        ("apple-siglip-qwen", "Travel editor · SigLIP + Qwen"),
        ("apple-scenes", "Travel editor · Scene coverage"),
        ("apple-five", "Travel editor · Five together"),
    ],
)
def test_visual_passes_and_replay_of_the_same_edit(
    client, album, monkeypatch, mode, title
):
    (album / "bad.jpg").unlink()
    with_scenes = mode in ("apple-scenes", "apple-five")
    if with_scenes:
        _nested_album(album)
    ref = _reference(client, album)
    photos = ref["photos"]
    size = len(photos)
    keeper = photos[0]["image_id"]
    db = cache.Cache()
    db.save_keepers(ref["collection_id"], [keeper])
    index = {p["relative_path"]: i for i, p in enumerate(photos)}
    calls = []
    steps = []
    advance = triage.Job.advance

    def progress(job, phase, done, total, message):
        if phase in ("local", "comparison"):
            steps.append((done, total, message))
        advance(job, phase, done, total, message)

    def vector(path, width):
        values = np.zeros(width, dtype="<f4")
        values[index[str(path.relative_to(album))]] = 1
        return values

    def scene(path):
        return apple.Scene(
            embedding=b64encode(vector(path, 768)), people=0, second=None
        )

    def aesthetic(path):
        calls.append(("siglip", path))
        return siglip.Assessment(
            embedding=b64encode(vector(path, 1152).tobytes() * 3), score=0.7
        )

    def vision(path):
        calls.append(("qwen-vision", path))
        return qwen_vision.Assessment.from_vectors(np.tile(vector(path, 2048), (3, 1)))

    def coverage(path):
        calls.append(("scene-models", path))
        return scene_models.Assessment.from_vectors(
            vector(path, 1024), vector(path, 768)
        )

    def with_stages(path):
        assert mode == "apple-five"
        return coverage(path), scene_stages.Assessment.from_vectors(
            np.tile(vector(path, 1024), (scene_stages.PE_SHAPE[0], 1)),
            np.tile(vector(path, 768), (scene_stages.FG_SHAPE[0], 1)),
        )

    monkeypatch.setattr(apple, "scene", scene)
    # Keep one extra comparison on every platform.
    monkeypatch.setattr(apple, "available", lambda: False)
    monkeypatch.setattr(triage.Job, "advance", progress)
    monkeypatch.setattr(triage.siglip, "assess", aesthetic)
    monkeypatch.setattr(triage.qwen_vision, "assess", vision)
    monkeypatch.setattr(triage.scene_models, "assess", coverage)
    monkeypatch.setattr(triage.scene_models, "assess_with_stages", with_stages)
    workers = [triage.siglip, triage.qwen_vision]
    if with_scenes:
        workers.append(triage.scene_models)
    else:
        monkeypatch.setattr(
            triage.scene_models, "status", lambda: pytest.fail("Unused scene models")
        )
    state = {worker.model: "ready" for worker in workers}
    for worker in workers:
        monkeypatch.setattr(
            worker, "status", lambda key=worker.model: SimpleNamespace(state=state[key])
        )
    monkeypatch.setattr(
        triage.local_ai, "_review", lambda _: pytest.fail("Unused Qwen")
    )
    opts = dict(mode=mode, check_blind=True, group_similar=False)
    fresh = _run(client, album, include_builtins=True, **opts)
    paths = [path for _, path in calls[:size]]
    assert calls == [(worker.model, path) for worker in workers for path in paths]
    total = (len(workers) + 1) * size
    assert [(i, n) for i, n, _ in steps] == [(i, total) for i in range(total)]
    for phase, worker in enumerate(workers):
        assert steps[phase * size][2] == f"{worker.label} · photo 1 of {size}"
    assert steps[-size][2] == f"Comparing Quick estimates 1 of {size}"
    combined = "Travel editor · SigLIP + Qwen"
    assert fresh["primary_ranking"] == title
    assert {"Travel editor · SigLIP", combined, title} <= set(
        fresh["saved_keeper_ranks"][keeper]
    )
    if mode == "apple-five":
        assert "Travel editor · Scene coverage" in fresh["saved_keeper_ranks"][keeper]
    assert all(
        p["rating"] is None
        for p in fresh["selected_photos"] + fresh["remaining_photos"]
    )
    assert "embedding" not in str(fresh)
    assert "perception" not in str(fresh)
    calls.clear()
    monkeypatch.setattr(
        apple, "scene", lambda _: pytest.fail("Unexpected scene lookup")
    )
    with monkeypatch.context() as offline:
        for worker in workers:
            offline.setattr(
                worker, "status", lambda: pytest.fail("Unexpected setup check")
            )
        saved = _run(client, album, saved_only=True, **opts)
        comparison = client.post(f"{BASE}/{saved['job_id']}/similar-picks")
        if with_scenes:
            assert comparison.status_code == 200 and comparison.json() == []
        else:
            assert comparison.status_code == 400
        if with_scenes:
            split = _run(
                client,
                album,
                mode=mode,
                saved_only=True,
                check_blind=True,
                per_folder=True,
            )
            assert [row["target"] for row in split["folders"]] == [1, 0, 1, 2]
            row = next(row for row in split["folders"] if keeper in row["image_ids"])
            # Each individual folder is too small to change the opening five.
            assert (
                row["saved_keeper_ranks"][keeper]["Travel editor · Scene coverage"]
                == row["keeper_report"]["keeper_ranks"][keeper]
            )
            assert (
                row["saved_keeper_ranks"][keeper][title]
                == row["keeper_report"]["keeper_ranks"][keeper]
            )
    assert not calls
    assert saved["selected_photos"] == fresh["selected_photos"]
    assert saved["remaining_photos"] == fresh["remaining_photos"]
    assert saved["saved_keeper_ranks"] == fresh["saved_keeper_ranks"]

    # Even if one worker is available, a damaged cache must never start it.
    final = {
        "apple-siglip-qwen": qwen_vision,
        "apple-scenes": scene_models,
        "apple-five": scene_stages,
    }[mode]
    damaged = {}
    if with_scenes:
        damaged = db.get_inference(keeper, final.MODEL, final.REVISION).raw_response
        damaged["aesthetics"] = "A" * len(damaged["aesthetics"])
    db.store_inference(keeper, final.MODEL, final.REVISION, damaged)
    config = {**opts, "directory": str(album), "saved_only": True}
    start = client.post(BASE + "/start", json=config).json()
    status = client.get(f"{BASE}/{start['job_id']}/status").json()
    assert status["status"] == "failed" and "saved reviews" in status["error_message"]
    assert not calls
    for forbidden in (
        {"mode": "openrouter"},
        {"mode": "account"},
        {"include_qwen": True},
    ):
        response = client.post(BASE + "/start", json={**config, **forbidden})
        assert response.status_code == 400

    if mode == "apple-five":
        # None of the individual folders is large enough to rerank the first five.
        state["scene-models"] = "missing"
        small = _run(client, album, mode=mode, per_folder=True, check_blind=True)
        assert small["selected_photos"] == split["selected_photos"]
        assert not calls

    # Validate the absent pass before doing any work with the installed one.
    db.store_inference(keeper, siglip.MODEL, siglip.REVISION, {})
    state[workers[-1].model] = "missing"
    start = client.post(BASE + "/start", json={**config, "saved_only": False}).json()
    status = client.get(f"{BASE}/{start['job_id']}/status").json()
    assert status["status"] == "failed" and workers[-1].label in status["error_message"]
    assert not calls
    # Fill just the missing row in either direction, leaving the other model removed.
    original = album / photos[0]["relative_path"]
    db.store_inference(
        keeper, siglip.MODEL, siglip.REVISION, aesthetic(original).model_dump()
    )
    calls.clear()
    state[workers[-1].model] = "ready"
    state["siglip"] = "missing"
    assert _run(client, album, **opts)["selected_photos"] == fresh["selected_photos"]
    assert [name for name, _ in calls] == [workers[-1].model]
    db.store_inference(keeper, siglip.MODEL, siglip.REVISION, {})
    state.update({worker.model: "missing" for worker in workers[1:]})
    state["siglip"] = "ready"
    calls.clear()
    assert _run(client, album, **opts)["selected_photos"] == fresh["selected_photos"]
    assert [name for name, _ in calls] == ["siglip"]


@pytest.mark.asyncio
async def test_cancel_during_qwen_saves_progress_without_starting_scene_models(
    client, album, monkeypatch
):
    (album / "bad.jpg").unlink()
    entered, finish = threading.Event(), threading.Event()
    calls = []

    def vision(path):
        calls.append(path)
        entered.set()
        assert finish.wait(5)
        return qwen_vision.Assessment.from_vectors(np.tile(np.eye(1, 2048), (3, 1)))

    for worker in (triage.siglip, triage.qwen_vision, triage.scene_models):
        monkeypatch.setattr(worker, "status", lambda: SimpleNamespace(state="ready"))
    scene = apple.Scene(
        embedding=b64encode(np.eye(1, 768, dtype="<f4")), people=0, second=None
    )
    aesthetic = siglip.Assessment(
        embedding=b64encode(np.eye(1, 1152, dtype="<f4").tobytes() * 3), score=0.7
    )
    monkeypatch.setattr(apple, "scene", lambda _: scene)
    monkeypatch.setattr(triage.siglip, "assess", lambda _: aesthetic)
    monkeypatch.setattr(triage.qwen_vision, "assess", vision)
    monkeypatch.setattr(
        triage.scene_models, "assess", lambda _: pytest.fail("Started the third pass")
    )
    tasks = BackgroundTasks()
    config = triage.TriageConfig(directory=str(album), mode="apple-scenes")
    start = await triage.start_triage(config, tasks)
    job = triage._triage_jobs[start.job_id]
    running = asyncio.create_task(tasks())
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        assert job.progress.message == "Qwen Vision · photo 1 of 6"
        await triage.cancel_triage(start.job_id)
    finally:
        finish.set()
        await running
    assert len(calls) == 1
    assert job.status == "cancelled" and not job.picks and not job.primary
    assert not _reference(client, album)["previously_ranked"]
    key = job.records[0].image_id
    assert cache.Cache().get_inference(key, qwen_vision.MODEL, qwen_vision.REVISION)


@pytest.mark.parametrize(
    "mode,model", [("quick", QuickClient), ("local", QwenLocalClient)]
)
def test_saved_only_never_fills_missing_reviews(
    client, album, monkeypatch, mode, model
):
    (album / "bad.jpg").unlink()
    rows = _reference(client, album)["photos"]
    monkeypatch.setattr(
        triage.local_ai, "_review", lambda _: pytest.fail("No inference")
    )
    request = {"mode": mode, "saved_only": True, "directory": str(album)}
    response = client.post(BASE + "/start", json=request)
    state = client.get(f"{BASE}/{response.json()['job_id']}/status").json()
    assert state["status"] == "failed" and "saved reviews" in state["error_message"]
    db = cache.Cache()
    for photo in rows:
        key = photo["image_id"]
        row = QuickClient().analyze_image(
            key, album / photo["filename"], QuickClient.model_version
        )
        db.store_attributes(
            row.model_copy(
                update={
                    "model_name": model.model_name,
                    "model_version": model.model_version,
                }
            )
        )
    assert _run(client, album, mode=mode, saved_only=True)["pass1_survivors"] == len(
        rows
    )
    response = client.post(BASE + "/start", json={**request, "include_builtins": True})
    assert response.status_code == 400


@pytest.mark.parametrize("per_folder", [False, True])
def test_restart_recovers_measured_summary_and_counts_extras_once(
    client, album, monkeypatch, per_folder
):
    if per_folder:
        _nested_album(album)
    ref = _reference(client, album)
    keeper = ref["photos"][0]["image_id"]
    cache.Cache().save_keepers(ref["collection_id"], [keeper])
    opts = dict(check_blind=True, per_folder=per_folder)
    result = _run(client, album, **opts)
    url = f"{BASE}/{result['job_id']}"
    receipt = result["review_receipt"]
    assert receipt and str(album).encode() not in b64decode(receipt)
    photo = result["remaining_photos"][0]["image_id"]
    initial = result["selected_photos"][0]["image_id"]
    state = {"loaded": [0], "failed": [], "extras": []}
    original = client.post(url + "/summary", json=state).json()
    triage._triage_jobs.clear()
    assert client.post(url + "/summary", json=state).status_code == 404
    state["receipt"] = receipt
    assert client.post(url + "/summary", json=state).json() == original
    assert (
        client.post(url + "/extras", json={**state, "extras": [initial]}).status_code
        == 400
    )
    for _ in range(2):
        response = client.post(url + "/extras", json={**state, "extras": [photo]})
        assert response.json() == [photo]
    restored = client.post(url + "/summary", json=state).json()["text"]
    assert "Extra photos 1." in restored and restored != original["text"]
    assert not triage._triage_jobs
    # A receipt is bound to the delivered trial and the current desktop launch.
    assert client.post(BASE + "/other/summary", json=state).status_code == 409
    bad = b64encode(b64decode(receipt)[:-1] + b"!").decode()
    assert (
        client.post(url + "/summary", json={**state, "receipt": bad}).status_code == 409
    )
    monkeypatch.setattr(review_session, "_KEY", b"new session")
    assert client.post(url + "/summary", json=state).status_code == 409
    assert _run(client, album, **opts)["reviewed_extras"] == [photo]


def test_folder_layout_is_only_a_preview_and_rejects_stale_membership(client, album):
    _nested_album(album)
    source = {"directory": str(album)}
    preview = client.get(BASE + "/folders", params=source).json()
    assert set(preview) == {"layout_id", "folders"}
    assert preview["folders"] == [
        {"name": name, "total": n}
        for name, n in zip([".", "1", "2", "3"], [7, 3, 6, 8], strict=True)
    ]
    assert not _reference(client, album)["previously_ranked"]
    config = {**source, "per_folder": True, "layout_id": preview["layout_id"]}
    assert (
        client.post(BASE + "/start", json={**config, "mode": "openrouter"}).status_code
        == 400
    )
    assert (
        client.post(BASE + "/start", json={**config, "per_folder": False}).status_code
        == 400
    )
    (album / "1/0.png").rename(album / "3/new.png")
    assert client.post(BASE + "/start", json=config).status_code == 409
    (album / "2/new.png").write_bytes((album / "3/new.png").read_bytes())
    assert client.get(BASE + "/folders", params=source).status_code == 400
    assert client.post(BASE + "/start", json=config).status_code == 400
    assert not _reference(client, album)["previously_ranked"]


def test_one_blind_review_separate_budgets_grouping_and_exposures(client, album):
    _nested_album(album)
    reference = _reference(client, album)
    ids = {p["relative_path"]: p["image_id"] for p in reference["photos"]}
    keepers = [ids[k] for k in ("bad.jpg", "1/0.png", "3/3.png")]
    assert (
        client.post(
            REFERENCE,
            json={
                "directory": str(album),
                "collection_id": reference["collection_id"],
                "keeper_ids": keepers,
                "passed_ids": sorted(set(ids.values()) - set(keepers)),
            },
        ).status_code
        == 200
    )
    result = _run(client, album, check_blind=True, per_folder=True)
    assert result["total_input"] == 24 and result["final_selected"] == 5
    assert result["keeper_report"] is None and not result["exploratory"]
    assert result["primary_ranking"] == "Quick · Standout"
    assert not result["saved_rankings"] and not result["saved_keeper_ranks"]
    initial = {photo["image_id"] for photo in result["selected_photos"]}
    rows = result["folders"]
    assert [row["target"] for row in rows] == [2, 0, 1, 2]
    assert [len(initial.intersection(row["image_ids"])) for row in rows] == [2, 0, 1, 2]
    for row in rows:
        for photo_id in row["image_ids"]:
            assert all(
                p["image_id"] in row["image_ids"]
                for p in result["alternatives"].get(photo_id, [])
            )
    assert rows[0]["keeper_report"]["unscored"] == 1
    assert rows[0]["keeper_report"]["keeper_ranks"] == {ids["bad.jpg"]: None}
    assert rows[1]["keeper_report"]["feasible"] is False
    assert rows[2]["keeper_report"] is None
    assert set(rows[3]["saved_keeper_ranks"]) == {ids["3/3.png"]}
    url = f"{BASE}/{result['job_id']}"
    assert client.get(url + "/comparison").status_code == 400
    assert client.get(url + "/comparison?folder=-1").status_code == 400
    assert client.get(url + "/comparison?folder=3").json() == rows[3]["saved_rankings"]
    progress = {"extras": [ids["bad.jpg"]] * 2, "loaded": [0], "failed": [3]}
    assert result["reviewed_extras"] == []
    assert (
        client.post(url + "/extras", json={"extras": list(initial)}).status_code == 400
    )
    for _ in range(2):
        assert client.post(
            url + "/extras", json={"extras": progress["extras"]}
        ).json() == [ids["bad.jpg"]]
    # A stale tab cannot suppress the already opened original.
    progress["extras"] = []
    text = client.post(url + "/summary", json=progress).json()["text"]
    assert "Folder 1  Over 30% budget" in text and "Review  3/7" in text
    assert "Missed keepers  1, including 1 unscored." in text
    assert "Folder 2  Too many keepers" in text
    assert "Folder 3  Unmeasured" in text
    assert "Folder 4  Previews unavailable" in text
    assert str(album) not in text and not any(k in text for k in (*ids, *ids.values()))
    for invalid in [
        {"loaded": [-1]},
        {"failed": [4]},
        {"extras": list(initial)},
        {"extras": ["unknown"]},
    ]:
        assert (
            client.post(url + "/summary", json={**progress, **invalid}).status_code
            == 400
        )
    (album / "3").rename(album / "new")
    resumed = client.get(url + "/results?thumbnails=false").json()
    assert resumed["folders"][3] == {**rows[3], "name": "new"}
    repeated = _run(client, album, check_blind=True, per_folder=True)
    assert not repeated["exploratory"]
    assert repeated["reviewed_extras"] == [ids["bad.jpg"]]
    # Moving one photo changes the test even when the top-level set is unchanged.
    (album / "1/0.png").rename(album / "new/moved.png")
    assert client.get(f"{BASE}/{repeated['job_id']}/results").status_code == 409
    assert (
        _run(client, album, check_blind=True, per_folder=True)["test_issue"]
        == "ranking"
    )
    assert _run(client, album, check_blind=True)["test_issue"] == "ranking"


def test_empty_review_limits_still_count_missed_keepers(client, album, tmp_path):
    keepers = tmp_path / "chosen"
    keepers.mkdir()
    (keepers / "chosen.png").write_bytes((album / "a.png").read_bytes())
    trial = _run(
        client, album, target="1%", per_folder=True, keeper_folder=str(keepers)
    )
    assert trial["selected_photos"] == []
    assert len(trial["remaining_photos"]) == 6
    report = trial["folders"][0]["keeper_report"]
    assert report["reviewed"] == report["hits"] == 0
    assert report["recall"] == 0 and not report["passed"]


def test_summary_requires_results_and_cannot_turn_pending_previews_into_a_pass(
    client, album, tmp_path, monkeypatch
):
    keepers = tmp_path / "choices"
    keepers.mkdir()
    (keepers / "kept.png").write_bytes((album / "a.png").read_bytes())
    monkeypatch.setattr(
        apple,
        "assess",
        lambda p: apple.VisionRating(score=float(p.name == "a.png"), utility=False),
    )
    data = {
        "directory": str(album),
        "mode": "apple",
        "target": "30%",
        "keeper_folder": str(keepers),
    }
    response = client.post(BASE + "/start", json=data)
    url = f"{BASE}/{response.json()['job_id']}"
    progress = {"extras": [], "loaded": [], "failed": []}
    assert client.post(url + "/summary", json=progress).status_code == 400
    assert client.post(url + "/extras", json={"extras": []}).status_code == 400
    assert client.get(url + "/results?thumbnails=false").status_code == 200

    def summary(**flags):
        return client.post(url + "/summary", json={**progress, **flags}).json()["text"]

    assert "Check all previews to confirm" in summary()
    assert "Collection  Target met" in summary(loaded=[0])
    assert "Collection  Previews unavailable" in summary(loaded=[0], failed=[0])
    results = client.get(url + "/results?thumbnails=false").json()
    extra = results["remaining_photos"][0]["image_id"]
    assert "Collection  Over 30% budget" in summary(loaded=[0], extras=[extra])
    # Simulate closing the engine: only the persistent SQLite state remains.
    triage._triage_jobs.clear()
    response = client.post(BASE + "/start", json=data)
    url = f"{BASE}/{response.json()['job_id']}"
    reopened = client.get(url + "/results?thumbnails=false").json()
    assert reopened["reviewed_extras"] == [extra]
    assert reopened["keeper_report"]["hits"] == 1
    assert "Collection  Over 30% budget" in summary(loaded=[0])
    repeat = _run(client, album, keeper_folder=str(keepers))
    assert repeat["reviewed_extras"] == []
    url = f"{BASE}/{repeat['job_id']}"
    assert repeat["test_issue"] == "ranking"
    with monkeypatch.context() as context:
        context.setattr(
            triage.Job, "record_exposure", lambda _: pytest.fail("Changed trial")
        )
        assert "Collection  Exploratory comparison" in summary(loaded=[0])
        assert (
            client.get(url + "/results?thumbnails=false").json()["test_issue"]
            == "ranking"
        )
    ordinary = _run(client, album)
    assert (
        client.post(f"{BASE}/{ordinary['job_id']}/summary", json=progress).status_code
        == 400
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("valid", [True, False])
async def test_reload_during_discovery_waits_for_the_original_start(
    client, album, monkeypatch, valid
):
    discover = triage._records
    entered, finish = threading.Event(), threading.Event()

    def scan(*args, **kwargs):
        entered.set()
        assert finish.wait(5)
        return discover(*args, **kwargs)

    monkeypatch.setattr(triage, "_records", scan)
    tasks = BackgroundTasks()
    config = triage.TriageConfig(
        directory=str(album), target="30%" if valid else "invalid"
    )
    start = asyncio.create_task(triage.start_triage(config, tasks))
    assert await asyncio.to_thread(entered.wait, 5)
    reloaded = asyncio.create_task(triage.active_triage())
    try:
        await asyncio.sleep(0)
        assert not reloaded.done()
        with pytest.raises(HTTPException) as second:
            await triage.start_triage(config, BackgroundTasks())
        assert second.value.status_code == 409
    finally:
        finish.set()
        await asyncio.gather(start, reloaded, return_exceptions=True)
    if valid:
        assert reloaded.result()["job_id"] == start.result().job_id
        assert len(tasks.tasks) == 1
    else:
        assert isinstance(start.exception(), HTTPException)
        assert start.exception().status_code == 400
        assert reloaded.result() is None and not tasks.tasks
        assert _run(client, album)["final_selected"] == 2


@pytest.mark.parametrize("grouped", [False, True])
def test_offline_continuation_keeps_original_order_and_cutoff(
    client, album, tmp_path, grouped
):
    short = _run(client, album, group_similar=grouped)
    remaining = short["remaining_photos"]
    assert short["final_selected"] == len(short["selected_photos"]) == 2
    assert len(remaining) == 4
    assert all(p["thumbnail"] is None for p in remaining)
    assert len(short["unscored_photos"]) == 1
    route = f"{BASE}/{short['job_id']}/copy-selected"
    initial = tmp_path / "initial"
    assert (
        client.post(route, params={"destination": str(initial)}).json()["copied"] == 2
    )
    assert {p.name for p in initial.iterdir()} == {
        p["filename"] for p in short["selected_photos"]
    }
    checked = tmp_path / "extra"
    ids = [remaining[0]["image_id"], "unknown"]
    result = client.post(route, params={"destination": str(checked)}, json=ids)
    assert result.json()["copied"] == 1
    name = remaining[0]["filename"]
    assert (checked / name).read_bytes() == (album / name).read_bytes()
    full = _run(client, album, target="100%", group_similar=grouped)
    assert full["remaining_photos"] == []
    assert len(full["selected_photos"]) == 6
    assert [{**r, "thumbnail": None} for r in short["selected_photos"] + remaining] == [
        {**r, "thumbnail": None} for r in full["selected_photos"]
    ]


@pytest.mark.parametrize("cached", [True, False])
def test_library_scores_mark_later_picks_exploratory(client, album, tmp_path, cached):
    before = _reference(client, album)
    ids = {p["file_path"]: p["image_id"] for p in before["photos"]}
    ids[str(album / "duplicate.png")] = ids[str(album / "a.png")]
    request = {"image_paths": list(ids), "image_ids": ids, "backend": "quick"}
    endpoint = "/api/inference/cached-scores"
    assert not any(client.post(endpoint, json=request).json()["scores"].values())
    assert not _reference(client, album)["previously_ranked"]
    first = album / "a.png"
    first_id = ids[str(first)]
    score = "/api/inference/quick-score"
    if cached:
        # A cache write alone doesn't reveal anything to the photographer.
        cache.Cache().store_attributes(
            QuickClient().analyze_image(first_id, first, QuickClient.model_version)
        )
        assert not _reference(client, album)["previously_ranked"]
        assert any(client.post(endpoint, json=request).json()["scores"].values())
    else:
        assert (
            client.post(
                score, json={"image_path": str(first), "image_id": first_id}
            ).status_code
            == 200
        )
    assert _reference(client, album)["previously_ranked"]

    # Score All sends later photos separately. Opening a test directly on
    # another folder can bypass any further cached-scores request.
    later = album / "b.png"
    shared = tmp_path / "overlap"
    shared.mkdir()
    (shared / "renamed.png").write_bytes(later.read_bytes())
    assert not _reference(client, shared)["previously_ranked"]
    assert client.post(score, json={"image_path": str(later)}).status_code == 200
    assert _reference(client, shared)["previously_ranked"]

    cache.Cache().save_keepers(
        before["collection_id"], [first_id], image_ids=ids.values()
    )
    assert _run(client, album, mode="quick", check_blind=True)["exploratory"]


def test_exposing_only_cached_attributes_also_counts(client, album):
    task = _reference(client, album)
    record = task["photos"][0]
    cache.Cache().store_attributes(
        QuickClient().analyze_image(
            record["image_id"], album / record["filename"], QuickClient.model_version
        )
    )
    endpoint = "/api/inference/attributes"
    query = {"path": record["file_path"]}
    assert client.get(endpoint, params=query).json() is None
    assert not _reference(client, album)["previously_ranked"]
    response = client.get(endpoint, params={**query, "backend": "quick"})
    assert response.json()["image_id"] == record["image_id"]
    assert _reference(client, album)["previously_ranked"]


@pytest.mark.parametrize(
    "route", ["quick-score", "local-score", "openrouter-score", "score", "rescore"]
)
def test_replaced_library_photo_is_rejected_before_review(client, album, route):
    task = _reference(client, album)
    original = task["photos"][0]
    (album / original["filename"]).write_bytes((album / "b.png").read_bytes())
    response = client.post(
        "/api/inference/" + route,
        json={"image_path": original["file_path"], "image_id": original["image_id"]},
    )
    assert response.status_code == 409
    assert "changed" in response.json()["detail"]
    assert cache.Cache().get_stats()["total_entries"] == 0
    assert not _reference(client, album)["previously_ranked"]


def test_blind_review_exposes_no_predictions_and_seals_one_content_set(client, album):
    reference = _reference(client, album)
    assert reference["saved_count"] is None and len(reference["photos"]) == 7
    ids = {p["filename"]: p["image_id"] for p in reference["photos"]}
    assert list(ids) == sorted(ids) and "duplicate.png" not in ids
    assert cache.Cache().get_stats()["total_entries"] == 0
    body = {"directory": str(album), "collection_id": reference["collection_id"]}

    def seal(keepers):
        return client.post(
            REFERENCE,
            json={
                **body,
                "keeper_ids": keepers,
                "passed_ids": [key for key in ids.values() if key not in keepers],
            },
        )

    a, b = ids["a.png"], ids["b.png"]
    for invalid in ([], [a, a], [b, "unknown"]):
        assert seal(invalid).status_code == 400
    assert client.post(REFERENCE, json={**body, "keeper_ids": [a]}).status_code == 422
    for passes in ([], [a], [b] * 6, [a, *list(ids.values())[2:]]):
        incomplete = {**body, "keeper_ids": [a], "passed_ids": passes}
        assert client.post(REFERENCE, json=incomplete).status_code == 400
    assert seal([a, b]).json()["saved_count"] == 2
    assert seal([b, a]).status_code == 200
    assert seal([a]).status_code == 400
    _run(client, album)
    (album / "b.png").rename(album / "renamed.png")
    saved = _reference(client, album)
    assert saved["collection_id"] == body["collection_id"] and saved["saved_count"] == 2
    assert "keeper_ids" not in saved
    for photo in saved["photos"]:
        assert not {"rating", "score", "favorite", "keeper"}.intersection(photo)

    (album / "renamed.png").write_bytes(b"changed")
    assert seal([a, b]).status_code == 409
    assert _reference(client, album)["saved_count"] is None


def test_copy_blind_choices_before_scoring_and_after_renaming(client, album, tmp_path):
    collection = _reference(client, album)
    key = collection["collection_id"]
    target = tmp_path / "blind"

    def copy(folder):
        body = {
            "directory": str(album),
            "collection_id": key,
            "destination": str(folder),
        }
        return client.post(REFERENCE + "/copy", json=body)

    assert copy(target).status_code == 400
    assert not target.exists()
    keepers = [
        p for p in collection["photos"] if p["filename"] in {"a.png", "flat-3.png"}
    ]
    cache.Cache().save_keepers(key, [p["image_id"] for p in keepers])
    assert copy(album / "answers").status_code == 400
    assert copy(tmp_path).status_code == 400
    assert not (album / "answers").exists()
    (album / "flat-3.png").rename(album / "renamed.png")
    assert copy(target).json()["copied"] == 2
    assert {p.name for p in target.iterdir()} == {"a.png", "renamed.png"}
    for path in target.iterdir():
        assert path.read_bytes() == (album / path.name).read_bytes()
    assert cache.Cache().get_stats()["total_entries"] == 0
    result = _run(client, album, check_blind=True)
    assert result["keeper_report"]["misses"] >= 1
    assert not result["exploratory"]
    assert copy(target).json()["copied"] == 2
    assert (target / "renamed_1.png").read_bytes() == (
        target / "renamed.png"
    ).read_bytes()
    (album / "flat-1.png").write_bytes(b"changed")
    assert copy(tmp_path / "stale").status_code == 409
    assert not (tmp_path / "stale").exists()


def test_changed_folder_cannot_silently_substitute_another_sealed_review(client, album):
    first = _reference(client, album)
    db = cache.Cache()
    db.save_keepers(first["collection_id"], [first["photos"][0]["image_id"]])
    (album / "flat-1.png").unlink()
    other = _reference(client, album)
    db.save_keepers(other["collection_id"], [other["photos"][1]["image_id"]])
    config = {
        "directory": str(album),
        "check_blind": True,
        "blind_collection_id": first["collection_id"],
    }
    assert client.post(BASE + "/start", json=config).status_code == 409
    assert not triage._triage_jobs
    assert db.get_stats()["total_entries"] == 0
    result = _run(
        client, album, check_blind=True, blind_collection_id=other["collection_id"]
    )
    assert result["total_input"] == 6 and not result["exploratory"]


def test_comparison_requires_a_completed_keeper_test_and_complete_cache(
    client, album, tmp_path
):
    keepers = tmp_path / "picks"
    keepers.mkdir()
    (keepers / "a.png").write_bytes((album / "a.png").read_bytes())

    def compare(**options):
        run = _run(client, album, **options)
        return f"{BASE}/{run['job_id']}/comparison"

    assert client.get(compare()).status_code == 400
    skipped = compare(keeper_folder=str(keepers))
    assert client.get(skipped).json() == []
    (album / "bad.jpg").unlink()
    checked = compare(keeper_folder=str(keepers))
    rows = client.get(checked).json()
    assert {r["method"] for r in rows} == {
        "Quick · Standout",
        "Quick · Portfolio",
        "Technical quality",
    }
    for row in rows:
        assert row["hits_at_10"] == 0
        assert row["hits_at_30"] == int(row["min_review_for_90"] == 1)
        assert not {"image_id", "missed_ids", "file_path"}.intersection(row)
    (album / "b.png").unlink()
    assert client.get(checked).status_code == 409


@pytest.mark.parametrize("include_builtins", [True, False])
def test_invalid_critique_cannot_remove_a_technical_winner(
    client, album, monkeypatch, include_builtins
):
    (album / "bad.jpg").unlink()
    monkeypatch.setattr(apple, "available", lambda: False)
    task = _reference(client, album)
    expected = _run(client, album, criteria="quality")
    winner = expected["selected_photos"][0]["image_id"]
    # Start with a new cache. Require the technical order to agree even if
    # neither Qwen nor Quick has a complete set of visual reviews.
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", album.parent / "isolated.db")
    db = cache.Cache()
    db.save_keepers(task["collection_id"], [winner])

    class FakeQwen(triage.QuickClient):
        model_name = QwenLocalClient.model_name
        model_version = QwenLocalClient.model_version

        def analyze_image(self, image_id, *args):
            if image_id == winner:
                raise InvalidReview("missing critique")
            return super().analyze_image(image_id, *args)

    monkeypatch.setattr(triage, "local_ai", FakeQwen())
    actual = _run(
        client,
        album,
        check_blind=True,
        mode="local",
        criteria="quality",
        include_builtins=include_builtins,
    )
    assert actual["selected_photos"] == expected["selected_photos"]
    assert actual["remaining_photos"] == expected["remaining_photos"]
    assert actual["unscored_photos"] == []
    assert actual["keeper_report"]["passed"]
    assert actual["primary_ranking"] == "Technical quality"
    assert "Qwen" in actual["comparison_notes"][0]
    saved = {row["method"]: row for row in actual["saved_rankings"]}
    assert saved["Technical quality"]["hits_at_30"] == 1
    assert actual["saved_keeper_ranks"][winner]["Technical quality"] == 1
    assert not any(name.startswith("Qwen") for name in saved)
    assert ("Quick · Portfolio" in saved) == include_builtins
    assert (
        db.get_attributes(winner, FakeQwen.model_name, FakeQwen.model_version) is None
    )

    # A missing aesthetic review is still a miss on either visual ranking.
    for criteria in ("standout", "portfolio"):
        run = _run(client, album, check_blind=True, mode="local", criteria=criteria)
        assert run["keeper_report"]["unscored_ids"] == [winner]
        assert run["keeper_report"]["hits"] == 0


def test_reloading_keeps_the_original_comparison_after_a_separate_retry(
    client, album, monkeypatch
):
    (album / "bad.jpg").unlink()
    task = _reference(client, album)
    db = cache.Cache()
    keeper = next(p["image_id"] for p in task["photos"] if p["filename"] == "a.png")
    db.save_keepers(task["collection_id"], [keeper])
    monkeypatch.setattr(apple, "available", lambda: False)

    class FakeQwen(triage.QuickClient):
        model_name = QwenLocalClient.model_name
        model_version = QwenLocalClient.model_version

        def analyze_image(self, image_id, *args):
            if image_id == keeper:
                raise InvalidReview("missing review")
            return super().analyze_image(image_id, *args)

    monkeypatch.setattr(triage, "local_ai", FakeQwen())
    options = {"mode": "local", "check_blind": True, "include_builtins": True}
    result = _run(client, album, **options)
    assert result["primary_ranking"] == "Qwen · Standout"
    assert result["keeper_report"]["unscored_ids"] == [keeper]
    saved = result["saved_rankings"]
    assert saved and not any(row["method"].startswith("Qwen") for row in saved)

    # A CLI retry completes the cache without changing this job's shortlist.
    db.store_attributes(
        triage.QuickClient.analyze_image(
            FakeQwen(), keeper, album / "a.png", FakeQwen.model_version
        )
    )
    url = f"{BASE}/{result['job_id']}"
    assert client.get(url + "/results").json() == result
    assert client.get(url + "/comparison").json() == saved
    rerun = _run(client, album, **options)
    assert rerun["keeper_report"]["unscored_ids"] == []
    assert "Qwen · Standout" in rerun["saved_keeper_ranks"][keeper]


@pytest.mark.parametrize("fail", [False, True])
def test_optional_comparisons_keep_the_same_shortlist_and_report_failures(
    client, album, monkeypatch, fail
):
    (album / "bad.jpg").unlink()
    task = _reference(client, album)
    cache.Cache().save_keepers(task["collection_id"], [task["photos"][0]["image_id"]])
    calls = []

    def assess(path):
        calls.append("curator")
        if fail and path.name == "a.png":
            raise InvalidReview("missing review")
        return curator.Assessment(score=0.25, embedding="A" * 4096)

    class FakeQwen(triage.QuickClient):
        model_name = QwenLocalClient.model_name
        model_version = QwenLocalClient.model_version

        def analyze_image(self, *args):
            calls.append("qwen")
            if fail:
                raise ModelNotAvailableError("runtime unavailable")
            return super().analyze_image(*args)

    monkeypatch.setattr(triage.curator, "assess", assess)
    monkeypatch.setattr(triage, "local_ai", FakeQwen())
    options = {"include_curator": True, "include_qwen": True}
    assert (
        client.post(
            BASE + "/start", json={"directory": str(album), **options}
        ).status_code
        == 400
    )
    before = _run(client, album, check_blind=True)
    assert not calls
    after = _run(client, album, check_blind=True, **options)
    assert before["selected_photos"] == after["selected_photos"]
    assert before["keeper_report"] == after["keeper_report"]
    rows = client.get(f"{BASE}/{after['job_id']}/comparison").json()
    assert after["saved_rankings"] == rows
    names = {row["method"] for row in rows}
    if fail:
        assert after["comparison_notes"] == [
            "Curator incomplete. Missing 1 of 6 reviews.",
            "Qwen unavailable. Check the model and retry.",
        ]
        assert names == {"Quick · Standout", "Quick · Portfolio", "Technical quality"}
    else:
        assert after["comparison_notes"] == []
        assert {"Curator", "Qwen · Standout", "Qwen · Portfolio"} <= names
        _run(client, album, check_blind=True, **options)
        assert calls == ["curator"] * 6 + ["qwen"] * 6


@pytest.mark.asyncio
async def test_stop_extra_reviews_keeps_the_primary_shortlist_and_allows_resume(
    client, album, monkeypatch
):
    (album / "bad.jpg").unlink()
    reference = _reference(client, album)
    key = reference["collection_id"]
    cache.Cache().save_keepers(key, [reference["photos"][0]["image_id"]])
    entered, finish = threading.Event(), threading.Event()
    requests = []

    def assess(path):
        requests.append(path)
        entered.set()
        assert finish.wait(5)
        return curator.Assessment(score=0.25, embedding="A" * 4096)

    class UnexpectedQwen(triage.QuickClient):
        model_name = QwenLocalClient.model_name
        model_version = QwenLocalClient.model_version

        def analyze_image(self, *args):
            pytest.fail("Started another optional ranking after stopping")

    monkeypatch.setattr(triage.curator, "assess", assess)
    monkeypatch.setattr(triage, "local_ai", UnexpectedQwen())
    tasks = BackgroundTasks()
    config = triage.TriageConfig(
        directory=str(album),
        check_blind=True,
        group_similar=True,
        target="30%",
        include_curator=True,
        include_qwen=True,
    )
    response = await triage.start_triage(config, tasks)
    url = f"{BASE}/{response.job_id}"
    skip = url + "/skip-comparisons"
    assert client.post(skip).status_code == 409
    runner = asyncio.create_task(tasks())
    try:
        assert await asyncio.to_thread(entered.wait, 5)
        assert client.get(url + "/status").json()["progress"]["phase"] == "comparison"
        assert client.post(skip).json() == {"skipped": True}
        assert client.get(url + "/status").json()["progress"]["phase"] == "finishing"
        assert client.get(url + "/results").status_code == 400
    finally:
        finish.set()
        await runner

    assert len(requests) == 1
    assert client.post(skip).json() == {"skipped": False}
    result = client.get(url + "/results").json()
    assert len(result["comparison_notes"]) == 1
    assert "stopped extra comparisons" in result["comparison_notes"][0]
    assert all(row["method"] != "Curator" for row in result["saved_rankings"])
    # Resume in a fresh job. Do not rank the interrupted, partial Curator set.
    rerun = _run(client, album, check_blind=True, include_curator=True)
    assert len(requests) == len(set(requests)) == 6
    assert "Curator" in {r["method"] for r in rerun["saved_rankings"]}
    assert result["selected_photos"] == rerun["selected_photos"]
    assert result["keeper_report"] == rerun["keeper_report"]


@pytest.mark.parametrize("from_shortlist", [True, False])
def test_checked_results_copy_after_engine_restart_protects_the_answer_key(
    client, album, tmp_path, from_shortlist
):
    keepers = tmp_path / "chosen"
    keepers.mkdir()
    (keepers / "first.png").write_bytes((album / "a.png").read_bytes())
    reviewed = _run(client, album, keeper_folder=str(keepers))
    selected = reviewed["selected_photos"][:1] + reviewed["remaining_photos"][-1:]
    route = (
        f"{BASE}/{reviewed['job_id']}/copy-reviewed"
        if from_shortlist
        else "/api/photos/copy"
    )
    triage._triage_jobs.clear()
    body = {
        "directory": str(album),
        "keeper_folder": str(keepers),
        "selected": {p["relative_path"]: p["image_id"] for p in selected},
    }
    for path in (keepers, keepers / "nested"):
        response = client.post(route, json={**body, "destination": str(path)})
        assert response.status_code == 400
    assert len(list(keepers.iterdir())) == 1
    destination = tmp_path / "checked"
    response = client.post(route, json={**body, "destination": str(destination)})
    assert response.json()["copied"] == 2
    for photo in selected:
        assert (destination / photo["filename"]).read_bytes() == (
            album / photo["relative_path"]
        ).read_bytes()


def test_builtins_fill_a_fresh_comparison_without_changing_picks(
    client, album, monkeypatch
):
    (album / "bad.jpg").unlink()
    rejected = client.post(
        BASE + "/start", json={"directory": str(album), "include_builtins": True}
    )
    assert rejected.status_code == 400
    task = _reference(client, album)
    db = cache.Cache()
    db.save_keepers(task["collection_id"], [task["photos"][0]["image_id"]])
    monkeypatch.setattr(apple, "available", lambda: True)
    monkeypatch.setattr(
        apple, "assess", lambda path: apple.VisionRating(score=0.6, utility=False)
    )
    options = {"mode": "apple", "check_blind": True}
    original = _run(client, album, **options)

    def methods(results):
        response = client.get(f"{BASE}/{results['job_id']}/comparison")
        return {r["method"] for r in response.json()}

    assert methods(original) == {"Apple Vision"}
    filled = _run(client, album, include_builtins=True, **options)
    assert filled["selected_photos"] == original["selected_photos"]
    assert filled["keeper_report"] == original["keeper_report"]
    assert not filled["exploratory"]
    assert methods(filled) == {
        "Apple Vision",
        "Quick · Standout",
        "Quick · Portfolio",
        "Technical quality",
    }


@pytest.mark.parametrize("sealed_first", [True, False])
def test_shared_photos_are_only_independent_if_sealed_before_suggestions(
    client, album, tmp_path, sealed_first
):
    shared = tmp_path / "other"
    shared.mkdir()
    (shared / "renamed.png").write_bytes((album / "a.png").read_bytes())
    for i in range(5):
        Image.new("RGB", (29, 22), (25 * i, 120, 110)).save(shared / f"{i}.png")
    task = _reference(client, shared)
    assert not task["previously_ranked"]
    # Include the overlapping photo among the passes to catch checks that
    # only consider the positive labels.
    keepers = [task["photos"][0]["image_id"]]
    choices = {
        "directory": str(shared),
        "collection_id": task["collection_id"],
        "keeper_ids": keepers,
        "passed_ids": [p["image_id"] for p in task["photos"][1:]],
    }
    if sealed_first:
        assert client.post(REFERENCE, json=choices).status_code == 200
        assert not _reference(client, album)["previously_ranked"]
    _run(client, album)
    if not sealed_first:
        assert _reference(client, shared)["previously_ranked"]
        assert client.post(REFERENCE, json=choices).status_code == 200
    assert _run(client, shared, check_blind=True)["exploratory"] is not sealed_first
    assert _run(client, shared, check_blind=True)["exploratory"] is not sealed_first


def test_prior_suggestions_make_a_late_review_exploratory(client, album):
    assert not _reference(client, album)["previously_ranked"]
    prior = _run(client, album)
    review = _reference(client, album)
    assert review["previously_ranked"]
    keepers = [p["image_id"] for p in prior["selected_photos"]]
    saved = client.post(
        REFERENCE,
        json={
            "directory": str(album),
            "collection_id": review["collection_id"],
            "keeper_ids": keepers,
            "passed_ids": [
                p["image_id"] for p in review["photos"] if p["image_id"] not in keepers
            ],
        },
    )
    assert saved.status_code == 200
    result = _run(client, album, check_blind=True)
    assert result["exploratory"] and result["keeper_report"]["recall"] == 1


def test_export_before_results_prevents_reusing_suggestions_as_a_blind_test(
    client, album, tmp_path
):
    dest = tmp_path / "shortlist"
    start = client.post(
        BASE + "/start", json={"directory": str(album), "target": "30%"}
    )
    route = f"{BASE}/{start.json()['job_id']}/copy-selected"
    failed = client.post(route, params={"destination": str(album / "a.png")})
    assert failed.status_code == 409
    assert not _reference(client, album)["previously_ranked"]
    response = client.post(route, params={"destination": str(dest)})
    assert response.json()["copied"] == 2
    assert _reference(client, album)["previously_ranked"]
    replay = _run(client, album, keeper_folder=str(dest), group_similar=False)
    assert replay["exploratory"] and replay["keeper_report"]["recall"] == 1


def test_comparison_before_results_records_the_original_answer_key(
    client, album, tmp_path
):
    (album / "bad.jpg").unlink()
    keepers = tmp_path / "previous"
    keepers.mkdir()
    (keepers / "a.png").write_bytes((album / "a.png").read_bytes())
    start = client.post(
        BASE + "/start", json={"directory": str(album), "keeper_folder": str(keepers)}
    )
    assert not _reference(client, album)["previously_ranked"]
    response = client.get(f"{BASE}/{start.json()['job_id']}/comparison")
    assert response.status_code == 200 and len(response.json()) == 3
    assert _reference(client, album)["previously_ranked"]
    # This first request used the API defaults of 10% and grouping off.
    replay = _run(
        client, album, target="10%", group_similar=False, keeper_folder=str(keepers)
    )
    assert not replay["exploratory"] and replay["test_issue"] is None
    changed = _run(client, album, keeper_folder=str(keepers))
    assert changed["exploratory"] and changed["test_issue"] == "ranking"
    (keepers / "a.png").write_bytes((album / "b.png").read_bytes())
    replaced = _run(client, album, keeper_folder=str(keepers))
    assert replaced["exploratory"] and replaced["test_issue"] == "reference"


def test_saved_comparison_replays_the_jobs_burst_setting(client, album):
    (album / "bad.jpg").unlink()
    collection = _reference(client, album)
    keepers = [
        p["image_id"]
        for p in collection["photos"]
        if p["filename"] in {"a.png", "b.png"}
    ]
    cache.Cache().save_keepers(collection["collection_id"], keepers)
    for grouped in (False, True):
        trial = _run(client, album, group_similar=grouped, check_blind=True)
        comparison = client.get(f"{BASE}/{trial['job_id']}/comparison").json()
        row = next(r for r in comparison if r["method"] == "Quick · Standout")
        positions = trial["saved_keeper_ranks"]
        assert set(positions) == set(keepers)
        coverage = trial["combined_at_30"]
        missed = {key for key, scores in positions.items() if min(scores.values()) > 1}
        assert set(coverage["missed_ids"]) == missed
        assert coverage["hits"] == len(keepers) - len(missed)
        assert 1 <= coverage["reviewed"] <= len(comparison)
        for key, scores in positions.items():
            assert scores[row["method"]] == trial["keeper_report"]["keeper_ranks"][key]
            assert key not in str(comparison)
        # A and B are the two strongest frames and near duplicates. The second
        # one moves to the very end only if grouping is enabled.
        assert row["min_review_for_90"] == (6 if grouped else 2)
        assert row["min_review_for_90"] == trial["keeper_report"]["min_review_for_90"]
        assert sorted(trial["keeper_report"]["keeper_ranks"].values()) == [
            1,
            row["min_review_for_90"],
        ]
        effect = trial["keeper_report"]["grouping"]
        if grouped:
            assert effect == {"replaced": 0, "gained": {}, "lost": {}}
        else:
            assert effect is None
    two = _run(client, album, group_similar=True, check_blind=True, target="2")
    report = two["keeper_report"]
    last = next(key for key in keepers if report["keeper_ranks"][key] == 6)
    assert report["grouping"] == {"replaced": 1, "gained": {}, "lost": {last: 2}}


def test_zero_usable_photos_still_reports_every_missed_keeper(client, tmp_path):
    album, keepers = tmp_path / "broken", tmp_path / "chosen"
    album.mkdir()
    keepers.mkdir()
    for i in range(5):
        (album / f"{i}.jpg").write_bytes(bytes([i]))
    (keepers / "selected.jpg").write_bytes(bytes([0]))
    plain = _run(client, album)
    assert not plain["selected_photos"] and plain["keeper_report"] is None
    assert plain["saved_keeper_ranks"] == {}
    assert plain["combined_at_30"] is None
    assert len(plain["unscored_photos"]) == 5
    assert not _reference(client, album)["previously_ranked"]
    copied = client.post(
        f"{BASE}/{plain['job_id']}/copy-selected",
        params={"destination": str(tmp_path / "inspect")},
        json=[plain["unscored_photos"][0]["image_id"]],
    )
    assert copied.json()["copied"] == 1
    assert not _reference(client, album)["previously_ranked"]
    result = _run(client, album, keeper_folder=str(keepers))
    assert not result["exploratory"]
    report = result["keeper_report"]
    assert not result["selected_photos"]
    assert len(result["unscored_photos"]) == 5
    assert report["hits"] == 0 and report["unscored"] == 5
    assert report["precision"] is None and report["recall"] == 0
    assert report["passed"] is False


def test_blind_and_imported_reviews_reject_incomplete_folders(client, album, tmp_path):
    keepers = tmp_path / "previous"
    keepers.mkdir()
    (keepers / "a.png").write_bytes((album / "a.png").read_bytes())
    config = {"directory": str(album), "keeper_folder": str(keepers)}
    for folder in (album, keepers):
        broken = folder / "missing.png"
        broken.symlink_to(tmp_path / "unavailable.png")
        if folder == album:
            response = client.get(REFERENCE, params={"directory": str(album)})
            assert response.status_code == 400
        result = client.post(BASE + "/start", json=config)
        assert result.status_code == 400 and "missing.png" in result.json()["detail"]
        broken.unlink()
    assert not triage._triage_jobs


def test_reloading_moves_checked_paths_by_content_without_reranking(
    client, album, tmp_path, monkeypatch
):
    (album / "duplicate.png").unlink()
    collection = _reference(client, album)
    photos = collection["photos"]
    cache.Cache().save_keepers(
        collection["collection_id"], [photo["image_id"] for photo in photos]
    )
    initial = _run(client, album, check_blind=True)
    url = f"{BASE}/{initial['job_id']}"
    names = {}
    for photo in photos:
        original = album / photo["filename"]
        name = "new-" + str(len(names)) + original.suffix
        original.rename(album / name)
        names[photo["image_id"]] = name
    monkeypatch.setattr(
        triage, "rank_collections", lambda *_, **__: pytest.fail("Reranked")
    )

    response = client.get(url + "/results?thumbnails=false")
    assert response.status_code == 200
    result = response.json()
    assert not result["exploratory"]
    for field in ("job_id", "keeper_report", "saved_rankings", "combined_at_30"):
        assert result[field] == initial[field]
    for field in (
        "selected_photos",
        "remaining_photos",
        "missed_keepers",
        "unscored_photos",
    ):
        assert [p["image_id"] for p in result[field]] == [
            p["image_id"] for p in initial[field]
        ]
        for photo in result[field]:
            assert photo["filename"] == names[photo["image_id"]]
            assert photo["file_path"] == str(album / photo["filename"])
    assert result["alternatives"]
    for group in result["alternatives"].values():
        assert all(p["filename"] == names[p["image_id"]] for p in group)
    checked = result["remaining_photos"][0]
    destination = tmp_path / "copied"
    copied = client.post(
        url + "/copy-reviewed",
        json={
            "directory": str(album),
            "selected": {checked["relative_path"]: checked["image_id"]},
            "destination": str(destination),
        },
    )
    assert copied.status_code == 200 and copied.json()["copied"] == 1
    name = checked["filename"]
    assert (destination / name).read_bytes() == (album / name).read_bytes()


def test_lazy_results_and_previews_never_show_a_replaced_original(client, album):
    initial = _run(client, album)
    url = f"{BASE}/{initial['job_id']}/results?thumbnails=false"
    response = client.get(url)
    assert response.status_code == 200
    assert all(p["thumbnail"] is None for p in response.json()["selected_photos"])
    first = initial["selected_photos"][0]
    params = {"path": first["file_path"], "image_id": first["image_id"]}
    assert client.get("/api/photos/preview", params=params).status_code == 200
    (album / first["filename"]).write_bytes((album / "flat-1.png").read_bytes())
    assert client.get(url).status_code == 409
    assert client.get("/api/photos/preview", params=params).status_code == 409


@pytest.mark.parametrize("shuffle", [False, True])
def test_separate_editor_reply_becomes_a_verified_folder(
    client, album, tmp_path, shuffle
):
    (album / "bad.jpg").unlink()
    photos = {p.name: p.read_bytes() for p in album.iterdir()}
    args = {"directory": str(album), "count": 6}
    make = {**args, "destination": str(tmp_path), "shuffle": shuffle}
    response = client.post(REFERENCE + "/sheets", json=make)
    assert response.status_code == 200
    packet = Path(response.json()["packet"])
    brief = Path(response.json()["brief"])
    assert packet.parent == tmp_path
    assert brief == packet / "sheets" / "BRIEF.md"
    code = brief.read_text().split("Reply with ")[1].split()[0]
    assert json.loads((packet / "manifest.json").read_text())["shuffle"] is shuffle
    assert not _reference(client, album)["previously_ranked"]
    seal = REFERENCE + "/sheets/seal"
    answer = {**args, "packet": str(brief.parent if shuffle else packet)}
    open_test = REFERENCE + "/sheets/open"
    reopened = client.post(open_test, json=answer)
    assert reopened.json() == {"packet": str(packet), "brief": str(brief)}
    for error in ["wrong 2", f"{code} 2 2", f"{code} 7", ""]:
        response = client.post(seal, json={**answer, "reply": error})
        assert response.status_code == 400
        assert not (packet / "edit").exists()
    actual = {**answer, "reply": f" {code}\n2 "}
    response = client.post(seal, json=actual)
    assert response.status_code == 200
    saved = response.json()
    assert saved["total_input"] == 6 and saved["keeper_count"] == 1
    assert Path(saved["keeper_folder"]) == packet / "edit" / "keepers"
    assert client.post(open_test, json=answer).json() == saved
    assert client.post(seal, json=actual).status_code == 400
    assert _reference(client, album)["saved_count"] is None
    assert not _reference(client, album)["previously_ranked"]
    result = _run(
        client,
        album,
        mode="quick",
        keeper_folder=saved["keeper_folder"],
        keeper_folder_id=saved["keeper_folder_id"],
    )
    assert result["keeper_report"]["keeper_count"] == 1
    assert photos == {p.name: p.read_bytes() for p in album.iterdir()}
    (packet / "edit" / "edit.json").write_text("{}")
    assert client.post(open_test, json=answer).status_code == 400


def test_sheet_preparation_rejects_bad_sources_and_destinations(
    client, album, tmp_path
):
    url = REFERENCE + "/sheets"
    make = {"directory": str(album), "count": 7, "destination": str(tmp_path)}
    assert client.post(url, json=make).status_code == 400  # damaged photo
    (album / "bad.jpg").unlink()
    assert client.post(url, json=make).status_code == 400  # count changed
    for target in [album, tmp_path / "missing"]:
        req = {**make, "count": 6, "destination": str(target)}
        assert client.post(url, json=req).status_code == 400
    assert not list(tmp_path.rglob("Blind edit *"))


@pytest.mark.parametrize("changed", ["input", "keeper"])
def test_folder_preview_requires_the_same_picks_before_reveal(
    client, album, tmp_path, changed
):
    keepers = tmp_path / "chosen"
    keepers.mkdir()
    pick = keepers / "first.jfif"
    pick.write_bytes((album / "a.png").read_bytes())
    (keepers / "another").write_bytes(pick.read_bytes())
    (keepers / "notes.xmp").write_text("sidecar")
    config = {"directory": str(album), "keeper_folder": str(keepers)}
    response = client.post(REFERENCE + "/folder", json=config)
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"total_input", "keeper_count", "keeper_folder_id"}
    assert (data["total_input"], data["keeper_count"]) == (7, 1)
    assert not _reference(client, album)["previously_ranked"]
    wrong = {"keeper_folder_id": data["keeper_folder_id"], "directory": str(album)}
    assert client.post(BASE + "/start", json=wrong).status_code == 400
    (keepers / "another").unlink()
    if changed == "input":
        (album / "flat-1.png").write_bytes(b"replaced")
    else:
        pick.write_bytes((album / "b.png").read_bytes())
    stale = client.post(BASE + "/start", json={**config, **wrong})
    assert stale.status_code == 409 and "changed" in stale.json()["detail"]
    assert not _reference(client, album)["previously_ranked"]
    assert cache.Cache().get_stats()["total_entries"] == 0
    refreshed = client.post(REFERENCE + "/folder", json=config).json()
    assert refreshed["keeper_count"] == 1
    assert refreshed["keeper_folder_id"] != data["keeper_folder_id"]
    pick.rename(keepers / "renamed")
    result = _run(
        client,
        album,
        keeper_folder=str(keepers),
        keeper_folder_id=refreshed["keeper_folder_id"],
    )
    assert not result["exploratory"]
    assert result["keeper_report"]["keeper_count"] == 1


def test_changed_strongest_group_invalidates_preview_without_scoring(
    client, album, tmp_path
):
    from photo_score.triage.reference import STRONGEST_FILE, write_strongest

    folder = tmp_path / "answer"
    folder.mkdir()
    for name in ("a.png", "b.png"):
        (folder / name).write_bytes((album / name).read_bytes())
    records = triage._records(album, strict=True)
    ids = triage.folder_keepers(records, folder)
    write_strongest(folder, records, ids, ids[:1])
    payload = {"directory": str(album), "keeper_folder": str(folder)}
    checked = client.post(REFERENCE + "/folder", json=payload)
    assert checked.status_code == 200 and "strongest" not in checked.json()
    (folder / STRONGEST_FILE).unlink()
    write_strongest(folder, records, ids, ids[1:])
    request = dict(payload, keeper_folder_id=checked.json()["keeper_folder_id"])
    assert client.post(BASE + "/start", json=request).status_code == 409
    assert cache.Cache().get_stats()["total_entries"] == 0
    assert not _reference(client, album)["previously_ranked"]
    (folder / STRONGEST_FILE).write_text("{}")
    assert client.post(REFERENCE + "/folder", json=payload).status_code == 400


def test_comparison_returns_strongest_ids_only_after_ranking(client, album, tmp_path):
    from photo_score.triage.reference import write_strongest

    folder = tmp_path / "edit"
    folder.mkdir()
    for name in ("a.png", "flat-2.png"):
        (folder / name).write_bytes((album / name).read_bytes())
    records = triage._records(album, strict=True)
    ids = triage.folder_keepers(records, folder)
    write_strongest(folder, records, ids, ids[1:])
    request = {"directory": str(album), "keeper_folder": str(folder)}
    checked = client.post(REFERENCE + "/folder", json=request).json()
    assert "strongest_ids" not in checked
    result = _run(
        client,
        album,
        keeper_folder=str(folder),
        keeper_folder_id=checked["keeper_folder_id"],
    )
    assert result["strongest_ids"] == list(ids[1:])
    assert set(result["keeper_report"]["keeper_ranks"]) == set(ids)
    first = result["selected_photos"][0]["image_id"]
    assert result["keeper_report"]["strongest"]["same_size_hits"] == (first in ids[1:])


def test_travel_test_loads_an_independent_edit_without_scoring(
    client, tmp_path, monkeypatch
):
    root = tmp_path / "example"
    monkeypatch.setattr(triage.travel, "sample_directory", lambda: root)
    endpoint = REFERENCE + "/travel"
    assert client.post(endpoint, json={}).status_code == 400
    assert client.post(endpoint, json={"edit": "../Photos"}).status_code == 422
    photos = root / "Photos" / "Trip 1"
    photos.mkdir(parents=True)
    for name in triage.travel.EDIT_FOLDERS.values():
        (root / name).mkdir()
    for i in range(100):
        image = photos / f"{i}.png"
        Image.new("RGB", (25, 30), (i, 1, 0)).save(image)
        if i < 30:
            edit = ("AI picks", "Second edit", "Shuffled edit")[i // 10]
            (root / edit / f"pick-{i}.png").write_bytes(image.read_bytes())
    primary = client.post(endpoint, json={})
    assert primary.status_code == 200
    data = primary.json()
    assert data["directory"] == str(root / "Photos")
    assert data["keeper_folder"] == str(root / "AI picks")
    assert (data["trips"], data["total_input"], data["keeper_count"]) == (1, 100, 10)
    assert set(data) == {
        "directory",
        "keeper_folder",
        "trips",
        "total_input",
        "keeper_count",
        "keeper_folder_id",
        "layout_id",
    }
    stamps = {data["keeper_folder_id"]}
    for edit in ("same", "shuffled"):
        alternate = client.post(endpoint, json={"directory": str(root), "edit": edit})
        assert alternate.status_code == 200
        assert alternate.json()["layout_id"] == data["layout_id"]
        stamps.add(alternate.json()["keeper_folder_id"])
    assert len(stamps) == 3
    (root / "AI picks" / "pick-1.png").unlink()
    invalid = client.post(endpoint, json={})
    assert invalid.status_code == 400
    assert "10 matching picks" in invalid.json()["detail"]
    assert cache.Cache().get_stats()["total_entries"] == 0


def test_travel_all_keeps_first_edit_and_checks_the_others_before_start(
    client, tmp_path
):
    root = tmp_path / "example"
    endpoint = REFERENCE + "/travel"
    photos = root / "Photos" / "Trip 1"
    photos.mkdir(parents=True)
    edit_ids = [set(range(10)), set(range(3, 13)), set(range(6, 16))]
    for folder in triage.travel.EDIT_FOLDERS.values():
        (root / folder).mkdir()
    for i in range(100):
        image = photos / f"{i}.png"
        Image.new("RGB", (25, 30), (i, i, 127)).save(image)
        for folder, picked in zip(
            triage.travel.EDIT_FOLDERS.values(), edit_ids, strict=True
        ):
            if i in picked:
                (root / folder / image.name).write_bytes(image.read_bytes())

    def prepare(edit):
        response = client.post(endpoint, json={"directory": str(root), "edit": edit})
        assert response.status_code == 200
        data = response.json()
        assert "unanimous_ids" not in response.text
        return {
            key: value
            for key, value in data.items()
            if key.endswith("_id") or key == "keeper_folder"
        }

    group = prepare("all")
    primary = prepare("primary")
    assert group["keeper_folder_id"] == primary["keeper_folder_id"]
    config = {"directory": str(photos.parent), **group}
    assert client.post(BASE + "/start", json=config).status_code == 400
    config["per_folder"] = True
    # Replace one choice with a different original. Both edits still contain ten.
    replacement = root / "Second edit" / "3.png"
    replacement.write_bytes((photos / "83.png").read_bytes())
    assert client.post(BASE + "/start", json=config).status_code == 409
    assert cache.Cache().get_stats()["total_entries"] == 0
    replacement.write_bytes((photos / "3.png").read_bytes())
    base = _run(client, photos.parent, per_folder=True, group_similar=False, **primary)
    full = _run(client, photos.parent, per_folder=True, group_similar=False, **group)
    assert base["selected_photos"] == full["selected_photos"]
    report = full["folders"][0]["keeper_report"]
    edits = report.pop("other_edits")
    original = base["folders"][0]["keeper_report"]
    assert original.pop("other_edits") is None
    assert original == report
    selected = {int(Path(p["filename"]).stem) for p in full["selected_photos"]}
    assert len(selected) == 30
    assert edits["second_hits"] == len(selected & edit_ids[1])
    assert edits["shuffled_hits"] == len(selected & edit_ids[2])
    common = set.intersection(*edit_ids)
    assert len(edits["unanimous_ids"]) == len(common) == 4
    assert set(edits["unanimous_ids"]) <= set(report["keeper_ranks"])
    assert edits["unanimous_hits"] == len(selected & common)

    url = f"{BASE}/{full['job_id']}"
    alias = tmp_path / "answer-alias"
    alias.symlink_to(root / "Second edit", target_is_directory=True)
    for folder in (photos, alias, root / "Shuffled edit"):
        dest = folder / "export"
        assert (
            client.post(
                url + "/copy-selected", params={"destination": str(dest)}
            ).status_code
            == 400
        )
        assert not dest.exists()

    # A restarted engine must still export the comparison that was shown.
    triage._triage_jobs.clear()
    replacement.unlink()
    response = client.post(
        f"{BASE}/{full['job_id']}/summary",
        json={
            "receipt": full["review_receipt"],
            "loaded": [0],
            "failed": [],
            "extras": [],
        },
    )
    assert response.status_code == 200
    text = response.json()["text"]
    assert f"Unanimous picks found {len(selected & common)}/4." in text
    assert ".png" not in text and not any(i in text for i in edits["unanimous_ids"])
    item = full["selected_photos"][0]
    copy = {
        "directory": str(photos.parent),
        "keeper_folder": primary["keeper_folder"],
        "selected": {item["relative_path"]: item["image_id"]},
    }
    for folder in (photos, alias, root / "Shuffled edit", root / "AI picks"):
        dest = folder / "export"
        assert (
            client.post(
                url + "/copy-reviewed", json={**copy, "destination": str(dest)}
            ).status_code
            == 400
        )
        assert not dest.exists()
    assert (
        client.post(
            url + "/copy-reviewed", json={**copy, "destination": str(root / "out")}
        ).status_code
        == 200
    )


def test_copy_cannot_change_a_keeper_folder_or_its_subfolders(client, album, tmp_path):
    keepers = tmp_path / "previous"
    keepers.mkdir()
    first = keepers / "a.png"
    first.write_bytes((album / "a.png").read_bytes())
    alias = tmp_path / "alias"
    alias.symlink_to(keepers, target_is_directory=True)
    result = _run(client, album, keeper_folder=str(keepers))
    copy = f"{BASE}/{result['job_id']}/copy-selected"
    for dest in (keepers, keepers / "nested", alias / "new"):
        assert client.post(copy, params={"destination": str(dest)}).status_code == 400
        assert list(keepers.iterdir()) == [first]
    assert (
        client.post(copy, params={"destination": str(tmp_path / "safe")}).status_code
        == 200
    )


def test_references_change_only_the_report_and_extra_copies_are_explicit(
    client, album, tmp_path
):
    reference = _reference(client, album)
    ids = {p["filename"]: p["image_id"] for p in reference["photos"]}
    missed = [ids["bad.jpg"], ids["flat-3.png"]]
    saved = client.post(
        REFERENCE,
        json={
            "directory": str(album),
            "collection_id": reference["collection_id"],
            "keeper_ids": missed,
            "passed_ids": [key for key in ids.values() if key not in missed],
        },
    )
    assert saved.status_code == 200
    keepers = tmp_path / "previous"
    keepers.mkdir()
    (keepers / "renamed.png").write_bytes((album / "flat-0.png").read_bytes())

    plain = _run(client, album)
    saved = tmp_path / "saved-unscored"
    copied = client.post(
        f"{BASE}/{plain['job_id']}/copy-selected",
        params={"destination": str(saved)},
        json=[ids["bad.jpg"]],
    )
    assert copied.status_code == 200 and copied.json()["copied"] == 1
    assert (saved / "bad.jpg").read_bytes() == (album / "bad.jpg").read_bytes()

    imported = _run(client, album, keeper_folder=str(keepers))
    blind = _run(client, album, check_blind=True)
    assert plain["keeper_report"] is None and plain["missed_keepers"] == []
    assert imported["keeper_report"]["passed"]
    assert imported["exploratory"] and not blind["exploratory"]
    for result in (plain, imported, blind):
        assert result["selected_photos"] == plain["selected_photos"]
        assert [p["image_id"] for p in result["unscored_photos"]] == [ids["bad.jpg"]]
    report = blind["keeper_report"]
    assert report["total_input"] == 7 and report["reviewed"] == report["budget"] == 2
    assert not report["passed"] and report["hits"] == 0
    assert report["unscored_ids"] == [ids["bad.jpg"]]
    assert report["keeper_ranks"][ids["bad.jpg"]] is None
    assert report["keeper_ranks"][ids["flat-3.png"]] > report["reviewed"]
    assert report["min_review_for_90"] is None
    assert [p["image_id"] for p in blind["missed_keepers"]] == missed[::-1]

    first, second = blind["selected_photos"]
    assert second["image_id"] == ids["flat-0.png"]
    (alternate,) = blind["alternatives"][first["image_id"]]
    assert {first["image_id"], alternate["image_id"]} == {ids["a.png"], ids["b.png"]}
    copy = f"{BASE}/{blind['job_id']}/copy-selected"
    dest = tmp_path / "picks"
    assert client.post(copy, params={"destination": str(dest)}).json()["copied"] == 2
    assert {p.name for p in dest.iterdir()} == {first["filename"], second["filename"]}
    extras = tmp_path / "extras"
    requested = [alternate["image_id"], ids["flat-3.png"]]
    result = client.post(copy, params={"destination": str(extras)}, json=requested)
    assert result.json()["copied"] == 2
    assert {p.name for p in extras.iterdir()} == {alternate["filename"], "flat-3.png"}
    for photo in extras.iterdir():
        assert photo.read_bytes() == (album / photo.name).read_bytes()
    (album / alternate["filename"]).write_bytes(b"replaced after review")
    stale = client.post(
        copy, params={"destination": str(dest)}, json=[alternate["image_id"]]
    )
    assert stale.status_code == 409
    assert not (dest / alternate["filename"]).exists()


def test_invalid_or_overlapping_references_never_start_a_job(client, album, tmp_path):
    nested = album / "answers"
    nested.mkdir()
    (nested / "copy.png").write_bytes((album / "a.png").read_bytes())
    wrong = tmp_path / "wrong"
    wrong.mkdir()
    (wrong / "a.png").write_bytes(b"different")
    for options in (
        {"keeper_folder": str(nested)},
        {"keeper_folder": str(wrong)},
        {"check_blind": True},
        {"keeper_folder": str(wrong), "check_blind": True},
    ):
        response = client.post(
            BASE + "/start", json={"directory": str(album), **options}
        )
        assert response.status_code == 400
    assert not triage._triage_jobs


@pytest.mark.parametrize("mode", ["account", "openrouter"])
def test_keeper_features_never_permit_a_cloud_job(client, album, tmp_path, mode):
    keepers = tmp_path / "keepers"
    keepers.mkdir()
    (keepers / "a.png").write_bytes((album / "a.png").read_bytes())
    config = {"directory": str(album), "mode": mode}
    for options in (
        {"include_builtins": True},
        {"include_qwen": True, "keeper_folder": str(keepers)},
        {"include_curator": True, "check_blind": True},
        {"include_builtins": True, "keeper_folder": str(keepers)},
        {"keeper_folder": str(keepers)},
        {"check_blind": True},
        {"group_similar": True},
    ):
        response = client.post(BASE + "/start", json={**config, **options})
        assert response.status_code == 400
    assert not triage._triage_jobs


def test_compare_only_delivered_picks_in_one_folder(client, album, monkeypatch):
    _nested_album(album)
    calls = []

    def scene(path):
        calls.append(path)
        return apple.Scene(
            embedding=b64encode(apple.FEATURE_PRINT.pack(*([1.0] * 768))),
            people=0,
            second=None,
        )

    monkeypatch.setattr(apple, "scene", scene)
    monkeypatch.setattr(
        apple, "assess", lambda _: apple.VisionRating(score=0.7, utility=False)
    )
    config = {
        "mode": "apple",
        "directory": str(album),
        "target": "2",
        "per_folder": True,
    }
    job = client.post(BASE + "/start", json=config).json()["job_id"]
    url = f"{BASE}/{job}"
    compare = url + "/similar-picks"
    assert client.post(compare, params={"folder": 0}).status_code == 409
    before = client.get(url + "/results").json()
    assert len(before["folders"]) == 4
    for suffix in ["", "?folder=-1", "?folder=4"]:
        assert client.post(compare + suffix).status_code == 400
    assert not calls
    for i, folder in enumerate(before["folders"]):
        picks = [
            p for p in before["selected_photos"] if p["image_id"] in folder["image_ids"]
        ]
        expected = [[p["image_id"] for p in picks]]
        assert len(picks) == 2
        for _ in range(2):
            assert client.post(compare, params={"folder": i}).json() == expected
        assert calls[-2:] == [Path(p["file_path"]) for p in picks]
    assert len(calls) == 8
    after = client.get(url + "/results").json()
    for field in ("selected_photos", "remaining_photos", "folders", "alternatives"):
        assert after[field] == before[field]
    Path(before["selected_photos"][0]["file_path"]).write_bytes(b"changed")
    assert client.post(compare, params={"folder": 0}).status_code == 409
    client.delete(url)
    assert client.post(compare, params={"folder": 0}).status_code == 404


def test_comparison_respects_saved_only_and_cancellation(client, album, monkeypatch):
    monkeypatch.setattr(
        apple, "assess", lambda _: apple.VisionRating(score=0.7, utility=False)
    )
    monkeypatch.setattr(
        apple, "scene", lambda _: pytest.fail("No scene inference expected")
    )

    def run(**kwargs):
        data = _run(client, album, target="3", group_similar=False, **kwargs)
        return f"{BASE}/{data['job_id']}/similar-picks"

    assert client.post(run(mode="quick")).status_code == 400
    url = run(mode="apple")
    assert client.post(url + "?folder=0").status_code == 400
    url = run(mode="apple", saved_only=True)
    missing = client.post(url)
    assert missing.status_code == 409 and "scene details" in missing.json()["detail"]

    def cancel(*args, **kwargs):
        triage._triage_jobs.clear()
        return []

    monkeypatch.setattr(triage.repeats, "compare_picks", cancel)
    assert client.post(url).status_code == 404
