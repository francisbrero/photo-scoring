"""Curator installation and offline selection without network or model dependencies."""

import hashlib
import sqlite3
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from PIL import Image
from typer.testing import CliRunner

from photo_score.cli import app
from photo_score.inference.errors import InvalidReview, ModelNotAvailableError
from photo_score.inference.local import artifacts, curator
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.storage.models import PhotoChangedError
from photo_score.triage.selection import keeper_ratings


@pytest.fixture
def manager(tmp_path, monkeypatch):
    weights = curator.Artifact(
        "test.onnx",
        "https://example.test/weights",
        5,
        hashlib.sha256(b"model").hexdigest(),
    )
    monkeypatch.setattr(curator, "ARTIFACTS", (weights,))
    model = curator.CuratorManager(tmp_path)
    model.path.mkdir()
    return model


@pytest.mark.parametrize("supports_range", [True, False])
def test_resume_verifies_before_publishing_and_reuses_weights(manager, supports_range):
    weights = curator.ARTIFACTS[0]
    dest = manager.path / weights.filename
    part = dest.with_suffix(".part")
    part.write_bytes(b"mo")
    assert manager.downloaded() == 2 and not manager.is_model_available()

    def handle(request):
        assert request.headers["range"] == "bytes=2-"
        if supports_range:
            return httpx.Response(
                206, headers={"content-range": "bytes 2-4/5"}, content=b"del"
            )
        return httpx.Response(200, content=b"model")

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        artifacts._download(client, weights, manager.path)
        assert not part.exists() and dest.read_bytes() == b"model"
        assert manager.is_model_available() and manager.downloaded() == 5
    with patch.object(httpx.Client, "stream", side_effect=AssertionError):
        assert manager.download_model() == manager.path
    manager.delete_model()
    assert manager.downloaded() == 0


@pytest.mark.parametrize("body", [b"bad!!", b"too large", b"mo"])
def test_bad_download_never_becomes_a_working_model(body, manager):
    weights = curator.ARTIFACTS[0]
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body))
        ) as client,
        pytest.raises(OSError),
    ):
        artifacts._download(client, weights, manager.path)
    assert not manager.is_model_available()
    with pytest.raises(ModelNotAvailableError, match="Install"):
        curator.Curator(manager).load()
    (manager.path / weights.filename).write_bytes(b"wrong")
    with pytest.raises(ModelNotAvailableError, match="changed"):
        curator.Curator(manager).load()


def test_wrong_range_preserves_partial_file(manager):
    item = curator.ARTIFACTS[0]
    partial = (manager.path / item.filename).with_suffix(".part")
    partial.write_bytes(b"mo")

    def wrong(_):
        return httpx.Response(
            206, headers={"content-range": "bytes 3-4/5"}, content=b"el"
        )

    with (
        httpx.Client(transport=httpx.MockTransport(wrong)) as client,
        pytest.raises(OSError, match="range"),
    ):
        artifacts._download(client, item, manager.path)
    assert partial.read_bytes() == b"mo"


def _assess(path: Path):
    if path.stem == "0":
        raise InvalidReview("Unusable")
    return curator.Assessment(score=float(path.stem) / 10, embedding="A" * 4096)


@pytest.fixture
def photos(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "test.db")
    directory = tmp_path / "photos"
    directory.mkdir()
    (directory / "0.png").write_bytes(b"broken")
    for number in range(1, 5):
        Image.new("RGB", (20, 20), (number, 0, 0)).save(directory / f"{number}.png")
    return directory


def test_cancel_keeps_partial_progress_and_skips_failed_decodes(photos):
    rows = sorted(discover_images(photos), key=lambda r: r.file_path.name)
    database = cache.Cache()
    seen = []
    ratings, hits = keeper_ratings(
        rows,
        database,
        _assess,
        progress=lambda i, n: seen.append((i, n)),
        cancelled=lambda: len(seen) == 3,
    )
    assert hits == 0 and seen == [(0, 5), (1, 5), (2, 5)]
    assert list(ratings.values()) == [10, 20]
    ratings, hits = keeper_ratings(rows, database, _assess)
    assert hits == 2 and list(ratings.values()) == [10, 20, 30, 40]


def test_source_replaced_mid_review_cannot_poison_cache(photos):
    row = discover_images(photos)[1]
    original = row.file_path.read_bytes()
    database = cache.Cache()

    def replace(path):
        path.write_bytes(b"edited")
        return _assess(path)

    with pytest.raises(PhotoChangedError):
        keeper_ratings([row], database, replace)
    assert database.get_inference(row.image_id, curator.MODEL, curator.REVISION) is None
    with pytest.raises(PhotoChangedError):
        keeper_ratings([row], database, lambda _: pytest.fail("stale input"))
    row.file_path.write_bytes(original)
    fresh = discover_images(photos)[1]
    assert fresh.image_id == row.image_id
    assert keeper_ratings([fresh], database, _assess) == ({row.image_id: 10}, 0)


def test_recompute_only_a_damaged_prediction_and_keep_personal_choices(photos):
    rows = discover_images(photos)[1:]
    database = cache.Cache()
    database.save_keepers("saved", [rows[0].image_id])
    expected, _ = keeper_ratings(rows, database, _assess)
    database.store_inference(
        rows[1].image_id, curator.MODEL, curator.REVISION, {"score": 0.9}
    )
    with patch.object(curator.Curator, "assess", side_effect=_assess) as recover:
        assert keeper_ratings(rows, database) == (expected, 3)
        recover.assert_called_once_with(rows[1].file_path)
        assert keeper_ratings(rows, database) == (expected, 4)
        assert recover.call_count == 1
    assert database.get_keepers("saved") == [rows[0].image_id]
    with (
        patch.object(database, "get_inference", side_effect=sqlite3.OperationalError),
        pytest.raises(sqlite3.OperationalError),
    ):
        keeper_ratings(rows, database, _assess)


def test_cli_curator_with_matching_keepers_never_uses_cloud(photos, tmp_path):
    runner = CliRunner()
    keepers = tmp_path / "keepers"
    keepers.mkdir()
    (keepers / "renamed.png").write_bytes((photos / "4.png").read_bytes())
    picks = tmp_path / "picks"
    args = [
        "triage",
        "-i",
        str(photos),
        "-o",
        str(picks),
        "--top",
        "30%",
        "--backend",
        "curator",
        "--keepers",
        str(keepers),
        "--overwrite",
    ]
    with (
        patch.object(curator.Curator, "assess", side_effect=_assess) as method,
        patch.object(httpx.Client, "send", side_effect=AssertionError),
    ):
        for hits in (0, 4):
            result = runner.invoke(app, args)
            assert result.exit_code == 0, result.output
            assert f"Cached reviews: {hits}" in result.output
            assert "100.0%" in result.output
            assert [item.resolve() for item in picks.iterdir()] == [photos / "4.png"]
        assert method.call_count == 6
        assert runner.invoke(app, args + ["--criteria", "quality"]).exit_code == 2
