"""An interrupted normalization must never trigger a second review."""

import sqlite3
from datetime import timezone
from unittest.mock import Mock, patch

import pytest
from PIL import Image
from typer.testing import CliRunner

from photo_score.cli import app
from photo_score.config import get_default_config
from photo_score.inference.local.qwen_client import QwenLocalClient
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


def test_only_the_original_response_survived(saved):
    db, image = saved
    key = image.image_id, DEFAULT_VISION_MODEL, CLI_REVISION
    db.store_inference(*key, REVIEW.model_dump())
    with patch("photo_score.scoring.pipeline.extract_exif", side_effect=AssertionError):
        score = ScoringPipeline(get_default_config(), db).process(image)
    assert score.metadata.description == REVIEW.description
    assert score.tip == REVIEW.tip
    assert not db.has_attributes(*key)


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
