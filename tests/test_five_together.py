"""A short edit can reuse Scene coverage safely across the CLI and app."""

import hashlib
from base64 import b64encode
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image
from typer.testing import CliRunner

from evals.selection import joint_audit
from photo_score.cli import app
from photo_score.inference.errors import InvalidReview, ModelNotAvailableError
from photo_score.inference.local import (
    apple,
    qwen_vision,
    scene_models,
    scene_stages,
    siglip,
)
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.triage import (
    opening_ensemble as ensemble,
    opening_reviews,
    repeats,
    selection,
)
from photo_score.triage.comparison import saved_scores, ranking_name


SCENES = (scene_models.MODEL, scene_models.REVISION)
STAGES = (scene_stages.MODEL, scene_stages.REVISION)


def test_published_model_is_the_prospective_one():
    with ensemble.WEIGHTS.open("rb") as f:
        assert (
            hashlib.file_digest(f, "sha256").hexdigest()
            == joint_audit.MODEL_SHA256
            == ensemble.SHA256
        )


def test_reject_damaged_package(tmp_path, monkeypatch):
    file = tmp_path / "weights.npz"
    monkeypatch.setattr(ensemble, "WEIGHTS", file)
    for _ in range(2):
        with pytest.raises(ModelNotAvailableError, match="damaged"):
            ensemble.load(file)
        file.write_bytes(b"corrupt")


def _unit(shape, seed):
    vectors = np.random.default_rng(seed).standard_normal(shape, dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def _both(path):
    seed = int(path.stem)
    return (
        scene_models.Assessment.from_vectors(_unit(1024, seed), _unit(768, seed)),
        scene_stages.Assessment.from_vectors(
            _unit(scene_stages.PE_SHAPE, seed), _unit(scene_stages.FG_SHAPE, seed)
        ),
    )


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    root = tmp_path / "input"
    for i in range(24):
        d = root / ("large" if i < 20 else "small")
        d.mkdir(exist_ok=True, parents=True)
        Image.new("RGB", (4, 3), (10, i, 200)).save(d / f"{i}.png")
    records = discover_images(root, strict=True)
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "check.db")
    store = cache.Cache()
    for p in records:
        seed = int(p.file_path.stem)
        visual = siglip.Assessment(
            score=0.5, embedding=b64encode(_unit((3, 1152), seed)).decode()
        )
        scene = apple.Scene(
            embedding=b64encode(_unit(768, seed)), people=0, second=None
        )
        qwen = qwen_vision.Assessment.from_vectors(_unit((3, 2048), seed))
        for model, version, value in [
            (siglip.MODEL, siglip.REVISION, visual),
            (apple.SCENE_MODEL, apple.revision(), scene),
            (qwen_vision.MODEL, qwen_vision.REVISION, qwen),
        ]:
            store.store_inference(
                p.image_id, model, version, value.model_dump(mode="json")
            )
    for module in (siglip.Siglip, qwen_vision.QwenVision, scene_models.SceneModels):
        monkeypatch.setattr(
            module, "assess", lambda *_: pytest.fail("Unexpected ordinary inference")
        )
    monkeypatch.setattr(
        apple, "scene", lambda *_: pytest.fail("Unexpected Vision inference")
    )
    monkeypatch.setattr(
        scene_models.SceneModels,
        "assess_with_stages",
        lambda *_: pytest.fail("Unexpected details"),
    )
    return root, records, store


def test_one_pass_covers_both_orders_without_changing_later_reviews(prepared, tmp_path):
    root, records, db = prepared
    assert len(records) == 24
    calls = Mock(side_effect=_both)
    chosen, hits = selection.keeper_ratings(
        records, db, mode="apple-five", assess_scene_stages=calls
    )
    assert hits == 0 and calls.call_count == 24
    expected = list(chosen)
    base, hits = selection.keeper_ratings(
        records, db, mode="apple-scenes", saved_only=True
    )
    assert hits == 24 and list(base)[7:] == expected[7:] and set(base) == set(expected)
    assert selection.keeper_ratings(
        records[::-1], db, mode="apple-five", saved_only=True
    ) == (chosen, 24)
    assert (
        dict(saved_scores(records, db))[ranking_name("apple-five", "keepers")] == chosen
    )
    selection.check_visual_cache(
        records,
        db,
        has_siglip=False,
        has_qwen=False,
        has_scene_models=False,
        joint=True,
    )
    out = tmp_path / "picks"
    result = CliRunner().invoke(
        app,
        [
            "triage",
            "-i",
            str(root),
            "-o",
            str(out),
            "--top",
            "5",
            "--backend",
            "apple-five",
            "--saved-only",
            "--compare-similar",
        ],
    )
    assert result.exit_code == 0, (result.exception, result.output)
    assert "Using saved reviews only. No models will run." in result.output
    assert "Cached reviews: 24" in result.output
    assert {
        hashlib.sha256(f.read_bytes()).hexdigest() for f in out.rglob("*.png")
    } == set(expected[:5])
    assert repeats.RULES["apple-five"] is repeats.RULES["apple-scenes"]


def test_missing_details_stop_a_saved_only_run_before_export(prepared, tmp_path):
    root, records, db = prepared
    selection.keeper_ratings(
        records, db, mode="apple-scenes", assess_scene_models=lambda p: _both(p)[0]
    )
    out = tmp_path / "picks"
    result = CliRunner().invoke(
        app,
        [
            "triage",
            "-i",
            str(root),
            "-o",
            str(out),
            "--top",
            "5",
            "--backend",
            "apple-five",
            "--saved-only",
        ],
    )
    assert result.exit_code == 1, result.output
    assert "missing scene details for Five together" in result.output
    assert "No models will run" in result.output
    assert "Traceback" not in result.output
    assert not out.exists()


def test_warm_upgrade_reuses_prior_scores_repairs_only_bad_rows_and_skips_tiny_folders(
    prepared,
):
    _, records, db = prepared
    original, _ = selection.keeper_ratings(
        records,
        db,
        mode="apple-scenes",
        assess_scene_models=lambda p: _both(p)[0],
        per_folder=True,
    )
    with pytest.raises(ModelNotAvailableError, match="Five together"):
        selection.check_visual_cache(
            records,
            db,
            has_siglip=True,
            has_qwen=True,
            has_scene_models=False,
            joint=True,
        )
    with pytest.raises(ModelNotAvailableError, match="missing scene details"):
        selection.keeper_ratings(records, db, mode="apple-five", saved_only=True)
    before = [db.get_inference(p.image_id, *SCENES) for p in records]
    assert ranking_name("apple-five", "keepers") not in dict(saved_scores(records, db))
    calls = Mock(side_effect=_both)

    def score(**kwargs):
        return selection.keeper_ratings(
            records,
            db,
            mode="apple-five",
            assess_scene_stages=calls,
            per_folder=True,
            **kwargs,
        )

    chosen, hits = score()
    assert hits == 4 and calls.call_count == 20
    assert all(call.args[0].parent.name == "large" for call in calls.call_args_list)
    assert [db.get_inference(p.image_id, *SCENES) for p in records] == before
    assert list(chosen)[6:] == list(original)[6:]
    assert score(saved_only=True) == (chosen, 24)
    selection.check_visual_cache(
        records,
        db,
        has_siglip=False,
        has_qwen=False,
        has_scene_models=False,
        joint=True,
        per_folder=True,
    )
    db.store_inference(records[0].image_id, *STAGES, {})
    with pytest.raises(ModelNotAvailableError, match="saved reviews"):
        score(saved_only=True)
    assert calls.call_count == 20
    assert score() == (chosen, 23) and calls.call_count == 21
    assert selection.keeper_ratings(
        records, db, mode="apple-scenes", per_folder=True, saved_only=True
    ) == (original, 24)


def test_cancel_and_retry_do_not_publish_incomplete_folders(prepared):
    _, records, db = prepared
    calls = Mock(side_effect=_both)
    links = {"before": "linked"}
    assert selection.keeper_ratings(
        records,
        db,
        mode="apple-five",
        assess_scene_stages=calls,
        alternatives=links,
        cancelled=lambda: calls.call_count == 21,
    ) == ({}, 0)
    assert calls.call_count == 21 and links == {"before": "linked"}
    values, hits = selection.keeper_ratings(
        records, db, mode="apple-five", assess_scene_stages=calls
    )
    assert hits == 21 and len(values) == 24 and calls.call_count == 24
    assert opening_reviews.saved(db, records[-1].image_id) is not None


def test_scene_encoder_uses_both_outputs_and_translates_invalid_review(tmp_path):
    path = tmp_path / "4.jpg"
    Image.new("RGB", (6, 5)).save(path)
    client = scene_models.SceneModels()
    client.encoder = Mock()
    a, b = _both(path)
    client.encoder.encode_with_stages.return_value = (*a.vectors(), *b.vectors())
    first, second = client.assess_with_stages(path)
    for v, w in zip(first.vectors(), a.vectors(), strict=True):
        np.testing.assert_allclose(v, w, atol=0.0002)
    assert second == b
    client.encoder.encode.assert_not_called()
    with pytest.raises(InvalidReview):
        client.assess_with_stages(Path(tmp_path / "absent.jpg"))
