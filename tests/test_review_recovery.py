"""An interrupted normalization must never trigger a second review."""

import csv
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
from threading import Barrier
from unittest.mock import Mock, patch

import pytest
from PIL import Image
from typer.testing import CliRunner

from photo_score.cli import app
from photo_score.config import get_default_config
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.inference.schemas import PhotoReview
from photo_score.ingestion.discover import discover_images
from photo_score.models import CLI_REVISION, DEFAULT_VISION_MODEL
from photo_score.scoring.pipeline import ScoringPipeline, saved_attributes
from photo_score.storage import cache

REVIEW = PhotoReview(
    composition=0.8,
    subject_strength=0.9,
    visual_appeal=0.75,
    sharpness=0.76,
    exposure_balance=0.67,
    noise_level=0.74,
    description="A grey square.",
    critique="Deep shadows.",
    tip="Lift the shadows.",
)


@pytest.fixture
def saved(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "test.db")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    folder = tmp_path / "photos"
    folder.mkdir()
    Image.new("RGB", (28, 28), "gray").save(folder / "frame.png")
    return cache.Cache(), discover_images(folder)[0]


def test_retry_recovers_original_ratings_and_time_after_interruption(saved):
    db, image = saved
    config = get_default_config()
    key = image.image_id, DEFAULT_VISION_MODEL, CLI_REVISION
    client = Mock(model_name=key[1], model_version=key[2])
    client.analyze_photo.return_value = REVIEW.attributes(*key), REVIEW
    with (
        patch.object(db, "store_attributes", side_effect=OSError("interrupted")),
        pytest.raises(OSError, match="interrupted"),
    ):
        ScoringPipeline(config, db, client).process(image)
    original = db.get_inference(*key)
    assert original and not db.has_attributes(*key)

    # Read-only export and changed model identities must leave the rows alone.
    result = ScoringPipeline(config, db).process(image)
    assert result.critique == REVIEW.critique
    assert result.attributes.scored_at == original.created_at.astimezone(timezone.utc)
    assert saved_attributes(db, *key[:2], "next") is None
    assert saved_attributes(db, key[0], "other", key[2]) is None
    assert not db.has_attributes(*key)

    retry = ScoringPipeline(config, cache.Cache(), client)
    assert retry.process(image) == result
    assert retry.hits == 1 and retry.misses == 0
    assert db.get_attributes(*key) == result.attributes
    assert db.get_inference(*key) == original
    client.analyze_photo.assert_called_once()


def test_two_cold_lookups_share_one_review_and_leave_other_cache_writes_free(saved):
    db, image = saved
    cold = Barrier(2, timeout=5)

    class ConcurrentCache(cache.Cache):
        first = True

        def get_attributes(self, *key):
            stored = super().get_attributes(*key)
            if self.first:
                self.first = False
                assert stored is None
                cold.wait()
            return stored

    def analyze(image_id, path, version):
        db.store_inference("other", "other", "other", {})
        return REVIEW.attributes(image_id, DEFAULT_VISION_MODEL, version), REVIEW

    client = Mock(model_name=DEFAULT_VISION_MODEL, model_version=CLI_REVISION)
    client.analyze_photo.side_effect = analyze
    pipelines = [
        ScoringPipeline(get_default_config(), ConcurrentCache(db.db_path), client)
        for _ in range(2)
    ]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda p: p.process(image), pipelines))
    assert results[0] == results[1]
    client.analyze_photo.assert_called_once()
    assert sorted((p.hits, p.misses) for p in pipelines) == [(0, 1), (1, 0)]
    assert db.get_inference("other", "other", "other")
    with patch.object(cache.Cache, "review_slot", side_effect=AssertionError):
        assert pipelines[0].process(image) == results[0]


def test_failed_attempt_releases_the_review_lock(saved):
    db, image = saved
    key = image.image_id, DEFAULT_VISION_MODEL, CLI_REVISION
    client = Mock(model_name=key[1], model_version=key[2])
    client.analyze_photo.side_effect = [
        OSError("no response"),
        (REVIEW.attributes(*key), REVIEW),
    ]
    pipeline = ScoringPipeline(get_default_config(), db, client)
    with pytest.raises(OSError, match="no response"):
        pipeline.process(image)
    assert not db.get_inference(*key)
    assert pipeline.process(image).critique == REVIEW.critique
    assert pipeline.process(image).critique == REVIEW.critique
    assert client.analyze_photo.call_count == 2


def test_only_the_original_response_survived(saved):
    db, image = saved
    key = image.image_id, DEFAULT_VISION_MODEL, CLI_REVISION
    db.store_inference(*key, REVIEW.model_dump())
    with patch("photo_score.scoring.pipeline.extract_exif", side_effect=AssertionError):
        score = ScoringPipeline(get_default_config(), db).process(image)
    assert score.metadata.description == REVIEW.description
    assert score.tip == REVIEW.tip
    assert not db.has_attributes(*key)


@pytest.mark.parametrize(
    "backend,name,version",
    [
        ("quick", QuickClient.model_name, QuickClient.model_version),
        ("local", QwenLocalClient.model_name, QwenLocalClient.model_version),
        ("cloud", DEFAULT_VISION_MODEL, CLI_REVISION),
    ],
)
def test_saved_only_export_is_complete_or_leaves_output_alone(
    saved, tmp_path, backend, name, version
):
    db, image = saved
    key = image.image_id, name, version
    if backend == "quick":
        db.store_attributes(REVIEW.attributes(*key))
    else:
        db.store_inference(*key, REVIEW.model_dump())
    output = tmp_path / "out.csv"
    args = [
        "run",
        "-i",
        str(image.file_path.parent),
        "-o",
        str(output),
        "--saved-only",
        "--overwrite",
        "-b",
        backend,
    ]
    with patch("photo_score.cli.create_inference_client", side_effect=AssertionError):
        run = CliRunner().invoke(app, args)
        assert run.exit_code == 0, run.output
        assert "Cache hits: 1, Cache misses: 0" in run.output
        before = output.read_bytes()
        with output.open() as stream:
            (row,) = csv.DictReader(stream)
        if backend != "quick":
            assert row["critique"] == REVIEW.critique
            assert not db.has_attributes(*key)
        Image.new("RGB", (43, 42), "red").save(image.file_path.parent / "new.png")
        for mode, error in [(backend, "1 of 2"), ("auto", "Choose quick")]:
            run = CliRunner().invoke(app, [*args[:-1], mode])
            assert run.exit_code and error in run.output
            assert output.read_bytes() == before


def test_damaged_paid_ratings_need_a_complete_review_to_recover(saved):
    db, image = saved
    key = image.image_id, DEFAULT_VISION_MODEL, CLI_REVISION
    db.store_attributes(REVIEW.attributes(*key))
    with sqlite3.connect(db.db_path) as connection:
        connection.execute("UPDATE normalized_attributes SET sharpness = 5")
    with pytest.raises(ValueError, match="No new review requested"):
        saved_attributes(db, *key)
    db.store_inference(*key, REVIEW.model_dump())
    assert saved_attributes(db, *key).sharpness == REVIEW.sharpness
    with pytest.raises(ValueError):
        db.get_attributes(*key)
    assert saved_attributes(db, *key, repair=True) == db.get_attributes(*key)


def test_damaged_paid_response_never_turns_into_a_request(saved):
    db, image = saved
    key = image.image_id, DEFAULT_VISION_MODEL, CLI_REVISION
    db.store_inference(*key, {"tip": "Partial"})
    client = Mock(model_name=key[1], model_version=key[2])
    pipeline = ScoringPipeline(get_default_config(), db, client)
    with pytest.raises(ValueError, match="No new review requested"):
        pipeline.process(image)
    # Valid ratings are authoritative even if the feedback has been damaged.
    db.store_attributes(REVIEW.attributes(*key))
    score = pipeline.process(image)
    assert score.attributes == REVIEW.attributes(*key)
    client.analyze_photo.assert_not_called()


def test_saved_only_local_triage_accepts_complete_raw_review(saved, tmp_path):
    db, image = saved
    key = image.image_id, QwenLocalClient.model_name, QwenLocalClient.model_version
    db.store_inference(*key, REVIEW.model_dump())
    args = [
        "triage",
        "-i",
        str(image.file_path.parent),
        "-o",
        str(tmp_path / "picks"),
        "--top",
        "1",
        "--backend",
        "local",
        "--saved-only",
    ]
    with patch("photo_score.cli.create_inference_client", side_effect=AssertionError):
        result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "Cached reviews: 1" in result.output
    assert not db.has_attributes(*key)
    assert (tmp_path / "picks" / image.filename).resolve() == image.file_path
