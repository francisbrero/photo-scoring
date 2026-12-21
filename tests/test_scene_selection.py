"""The scene edit is explicit, cacheable and always ranks complete features."""

from base64 import b64encode
from weakref import WeakSet

import httpx
import numpy as np
import pytest
from PIL import Image
from typer.testing import CliRunner

from photo_score.cli import app
from photo_score.inference.errors import InvalidReview, ModelNotAvailableError
from photo_score.inference.local import apple, qwen_vision, scene_models, siglip
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.triage import second_pass
from photo_score.triage.comparison import saved_scores
from photo_score.triage.editor import siglip_priorities
from photo_score.triage.selection import (
    check_visual_cache,
    keeper_ratings,
    saved_rating,
)

MODE = "apple-scenes"
LABEL = "Travel editor · Scene coverage"
SCENE_KEY = (scene_models.MODEL, scene_models.REVISION)


def _vector(path, size):
    vector = np.zeros(size, dtype="<f4")
    vector[int(path.stem)] = 1
    return vector


def _features(path):
    return scene_models.Assessment.from_vectors(_vector(path, 1024), _vector(path, 768))


def _invoke(*args):
    return CliRunner().invoke(app, list(map(str, args)), terminal_width=180)


@pytest.fixture
def album(tmp_path, monkeypatch):
    root = tmp_path / "source"
    for i in range(8):
        folder = root / ("first" if i < 4 else "second")
        folder.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (24, 24), (i, 40, 100)).save(folder / f"{i}.png")
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setattr(httpx.Client, "send", lambda *_: pytest.fail("Network access"))
    calls = []
    active = WeakSet()

    def assess(self, path):
        active.add(self)
        assert len(active) == 1, "Previous encoder is still loaded"
        calls.append((type(self), path))
        if isinstance(self, siglip.Siglip):
            return siglip.Assessment(
                score=0.5,
                embedding=b64encode(_vector(path, 1152).tobytes() * 3).decode(),
            )
        if isinstance(self, qwen_vision.QwenVision):
            return qwen_vision.Assessment.from_vectors(
                np.tile(_vector(path, 2048), (3, 1))
            )
        return _features(path)

    def scene(path):
        return apple.Scene(
            embedding=b64encode(_vector(path, 768)), people=0, second=None
        )

    def rank(
        keys,
        assessments,
        scenes,
        cancelled,
        alternatives,
        qwen,
        *,
        scene_features=None,
        opening=None,
    ):
        assert opening is None
        assert not active
        assert set(keys) == assessments.keys() == scenes.keys()
        if scene_features is None:
            return {k: float(i) for i, k in enumerate(keys)}
        assert set(keys) == scene_features.keys() == qwen.keys()
        return {k: float(np.argmax(scene_features[k].vectors()[0])) for k in keys}

    monkeypatch.setattr(apple, "scene", scene)
    monkeypatch.setattr(second_pass, "priorities", rank)
    for model in (siglip.Siglip, qwen_vision.QwenVision, scene_models.SceneModels):
        monkeypatch.setattr(model, "assess", assess)
    return root, discover_images(root), cache.Cache(), calls


def test_three_sequential_passes_reuse_reviews_and_repair_only_bad_features(album):
    _, records, db, calls = album
    steps = []
    scores, hits = keeper_ratings(
        records, db, mode=MODE, progress=lambda i, n: steps.append((i, n))
    )
    assert scores == {r.image_id: float(r.file_path.stem) for r in records}
    assert not hits
    n = len(records)
    assert steps == [(i, n * 3) for i in range(n * 3)]
    assert calls == [
        (model, record.file_path)
        for model in (siglip.Siglip, qwen_vision.QwenVision, scene_models.SceneModels)
        for record in records
    ]
    calls.clear()
    assert keeper_ratings(records[::-1], db, mode=MODE, saved_only=True) == (scores, n)
    assert dict(saved_scores(records, db))[LABEL] == scores
    check_visual_cache(
        records, db, has_siglip=False, has_qwen=False, has_scene_models=False
    )
    record = records[0]
    assert saved_rating(record.image_id, db, SCENE_KEY) is None
    bad = _features(record.file_path).model_dump()
    bad["aesthetics"] = "A" * len(bad["aesthetics"])
    db.store_inference(record.image_id, *SCENE_KEY, bad)
    assert set(dict(saved_scores(records, db))) == {
        "Travel editor · SigLIP",
        "Travel editor · SigLIP + Qwen",
    }
    with pytest.raises(ModelNotAvailableError, match="missing"):
        keeper_ratings(records, db, mode=MODE, saved_only=True)
    assert not calls
    assert keeper_ratings(records, db, mode=MODE) == (scores, n - 1)
    assert calls == [(scene_models.SceneModels, record.file_path)]


def test_missing_features_cannot_use_another_edit(album):
    _, records, db, _ = album
    failed = records[0]

    def predict(path):
        if path == failed.file_path:
            raise InvalidReview("No scene")
        return _features(path)

    scores, hits = keeper_ratings(records, db, mode=MODE, assess_scene_models=predict)
    assert set(scores) == {r.image_id for r in records[1:]}
    assert not hits and LABEL not in dict(saved_scores(records, db))
    with pytest.raises(ValueError, match="Qwen"):
        siglip_priorities({}, {}, scene_features={})
    with pytest.raises(ValueError, match="scene features"):
        siglip_priorities(
            {}, {}, qwen={}, scene_features={"x": _features(failed.file_path)}
        )


@pytest.mark.parametrize("stop", [0, 4, 8, 12, 16, 20])
def test_cancellation_keeps_completed_predictions_without_partial_order(album, stop):
    _, records, db, calls = album
    assert keeper_ratings(
        records, db, mode=MODE, cancelled=lambda: len(calls) >= stop
    ) == ({}, 0)
    assert len(calls) == stop
    scores, hits = keeper_ratings(records, db, mode=MODE)
    assert len(scores) == len(records) and hits == max(0, stop - 2 * len(records))
    assert len(calls) == len(records) * 3


def test_cancelled_final_folder_publishes_neither_earlier_order_nor_links(
    album, monkeypatch
):
    _, records, db, _ = album
    alternatives = {}
    folders = []

    def interrupt(keys, assessments, scenes, cancelled, links, qwen, **kwargs):
        folders.append(keys)
        links[keys[1]] = keys[0]
        if len(folders) == 2:
            return {}
        return {key: float(i) for i, key in enumerate(keys)}

    monkeypatch.setattr(second_pass, "priorities", interrupt)
    ratings, _ = keeper_ratings(
        records, db, mode=MODE, per_folder=True, alternatives=alternatives
    )
    assert [len(keys) for keys in folders] == [4, 4]
    assert not ratings and not alternatives


def test_cli_checks_scene_models_before_other_passes_and_only_when_requested(
    album, tmp_path, monkeypatch
):
    root, records, db, calls = album
    for model in (siglip.SiglipManager, qwen_vision.QwenVisionManager):
        monkeypatch.setattr(model, "is_model_available", lambda self: True)
    monkeypatch.setattr(
        scene_models.SceneModelsManager, "is_model_available", lambda self: False
    )
    dest = tmp_path / "out"
    args = ("triage", "-i", root, "-o", dest, "--top", "2", "--backend")
    result = _invoke(*args, MODE)
    assert result.exit_code != 0 and "Set up Scene models" in result.output
    assert not calls and not dest.exists()
    check_visual_cache(records, db, has_siglip=True, has_qwen=True)
    result = _invoke(*args, "apple-siglip-qwen")
    assert result.exit_code == 0, result.output
    assert len(calls) == 2 * len(records)
    calls.clear()
    keeper_ratings(records, db, mode=MODE)
    assert calls == [(scene_models.SceneModels, r.file_path) for r in records]


def test_saved_only_cli_keeps_folder_budgets_grouping_and_comparison_labels(
    album, tmp_path, monkeypatch
):
    root, records, db, calls = album
    keeper_ratings(records, db, mode=MODE)
    calls.clear()
    for model in (siglip.Siglip, qwen_vision.QwenVision, scene_models.SceneModels):
        monkeypatch.setattr(
            model, "__init__", lambda self: pytest.fail("Loaded a model")
        )
    chosen = tmp_path / "keepers"
    chosen.mkdir()
    expected = {root / "first/3.png", root / "second/7.png"}
    for path in expected:
        (chosen / path.name).write_bytes(path.read_bytes())
    dest, summary = tmp_path / "out", tmp_path / "report.txt"
    common = ("-i", root, "--per-folder", "--group-similar", "--keepers", chosen)
    result = _invoke(
        "triage",
        *common,
        "-o",
        dest,
        "--top",
        "30%",
        "--backend",
        MODE,
        "--saved-only",
        "--test-summary",
        summary,
    )
    assert result.exit_code == 0, result.output
    assert {p.resolve() for p in dest.iterdir()} == expected
    assert "API calls: 0" in result.output and "Cached reviews: 8" in result.output
    assert "Folders meeting both targets: 2/2" in result.output
    assert "Using saved reviews only. No models will run." in result.output
    assert "Reviewing " not in result.output
    for model in ("SigLIP", "Qwen Vision", "Scene models"):
        assert result.output.count(f"{model} · Reading saved reviews") == 1
    assert LABEL in summary.read_text()
    result = _invoke("compare", *common)
    assert result.exit_code == 0, result.output
    assert result.output.count(LABEL) == 2 and not calls


def test_models_cli_manages_both_scene_weights_together(tmp_path, monkeypatch):
    manager = scene_models.SceneModelsManager(tmp_path)

    def download():
        manager.path.mkdir()
        return manager.path

    monkeypatch.setattr(scene_models, "SceneModelsManager", lambda: manager)
    monkeypatch.setattr(manager, "is_model_available", manager.path.exists)
    monkeypatch.setattr(manager, "download_model", download)
    flag = "--scene-models"
    monkeypatch.setattr(siglip, "supported", lambda: False)
    assert _invoke("models", "download", flag).exit_code != 0
    monkeypatch.setattr(siglip, "supported", lambda: True)
    assert _invoke("models", "download", flag, "--siglip").exit_code != 0
    assert not manager.path.exists()
    result = _invoke("models", "download", flag)
    assert result.exit_code == 0 and "Scene models (1.87 GB)" in result.output
    assert "Scene models (1868 MB)" in _invoke("models", "list", flag).output
    assert _invoke("models", "delete", flag).exit_code == 0
    assert not manager.path.exists()
