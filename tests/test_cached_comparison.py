"""Verify the comparison uses exact scores, fixed budgets and no inference."""

import csv
import shutil
import sqlite3
from unittest.mock import patch

import httpx
import pytest
from PIL import Image
from typer.testing import CliRunner

from evals.selection import qwen
from photo_score import cli
from photo_score.config import get_default_config
from photo_score.inference.local import apple, curator
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.ingestion.discover import discover_images
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.storage import cache
from photo_score.storage.models import (
    ImageMetadata,
    NormalizedAttributes,
    PhotoChangedError,
)
from photo_score.triage.comparison import compare_saved
from photo_score.triage.local import photo_scores, shortlist
from photo_score.triage.reference import collection_id


@pytest.fixture
def saved(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No network or inference is allowed during cache replay.")

    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    monkeypatch.setattr(QuickClient, "analyze_image", forbidden)
    monkeypatch.setattr(curator.Curator, "assess", forbidden)
    monkeypatch.setattr(apple, "assess", forbidden)
    monkeypatch.setattr(cli, "create_inference_client", forbidden)
    folder = tmp_path / "photos"
    folder.mkdir()
    for i in range(10):
        Image.new("RGB", (10, 10), (i, 0, 0)).save(folder / f"{i}.png")
    records = discover_images(folder)
    db = cache.Cache()
    for i, record in enumerate(records):
        key = record.image_id
        db.store_inference(
            key, apple.MODEL, apple.revision(), {"score": i / 10, "utility": False}
        )
        db.store_inference(
            key,
            curator.MODEL,
            curator.REVISION,
            {"score": 1 - i / 10, "embedding": "A" * 4096},
        )
        for model in (QwenLocalClient, QuickClient):
            db.store_attributes(
                NormalizedAttributes(
                    image_id=key,
                    model_name=model.model_name,
                    model_version=model.model_version,
                    composition=i / 10,
                    subject_strength=i / 10,
                    visual_appeal=i / 10,
                    exposure_balance=0.6,
                    sharpness=0.9,
                    noise_level=0.6,
                )
            )
    picks = [records[7].image_id, records[9].image_id]
    db.save_keepers(collection_id(records), picks)
    return db, folder, records, picks


def test_all_saved_orders_have_identical_denominators_and_stable_ties(saved):
    db, _, records, picks = saved
    rows = compare_saved(records, picks, db)
    assert len(rows) == 8
    assert compare_saved(records[::-1], picks, db) == rows
    for row in rows:
        if row.method == "Technical quality":
            # Every technical score ties. A rename cannot select another winner.
            ids = sorted(r.image_id for r in records)
            assert row.hits_at_10 == len(set(picks).intersection(ids[:1]))
            assert row.hits_at_20 == len(set(picks).intersection(ids[:2]))
            assert row.hits_at_30 == len(set(picks).intersection(ids[:3]))
            assert row.min_review_for_90 == max(ids.index(k) + 1 for k in picks)
        elif row.method == "Curator":
            assert (row.hits_at_10, row.hits_at_20, row.hits_at_30) == (0, 0, 0)
            assert row.min_review_for_90 == 10
        else:
            assert (row.hits_at_10, row.hits_at_20, row.hits_at_30) == (1, 1, 2)
            assert row.min_review_for_90 == 3
        assert all(pick not in row.model_dump_json() for pick in picks)


def test_comparison_rejects_stale_input_and_omits_incomplete_models(saved):
    db, folder, records, picks = saved
    with patch.object(apple, "revision", return_value="future"):
        methods = [r.method for r in compare_saved(records, picks, db)]
        assert "Apple Vision" not in methods and "Apple Vision + Curator" not in methods
        assert "Curator" in methods
    Image.new("RGB", (11, 11), "blue").save(folder / "new.png")
    assert compare_saved(discover_images(folder), picks, db) == []
    (folder / "new.png").replace(folder / "0.png")
    with pytest.raises(PhotoChangedError):
        compare_saved(records, picks, db)


def test_comparison_groups_once_and_picks_the_best_in_each_ranking(saved):
    db, _, records, picks = saved
    pair = [r.image_id for r in records[7:10:2]]
    with patch(
        "photo_score.triage.comparison.visual_groups", return_value=[pair]
    ) as group:
        rows = compare_saved(records, picks, db, group_similar=True)
    group.assert_called_once_with(records, db)
    assert len(rows) == 8
    for row in rows:
        if row.method == "Technical quality":
            continue
        assert row.hits_at_30 == int(row.method != "Curator")
        assert row.min_review_for_90 == len(records)


def test_csv_replay_is_aggregate_only_and_marks_a_late_reference(saved, tmp_path):
    _, folder, records, _ = saved
    runner = CliRunner()
    keepers = tmp_path / "secret-picks"
    keepers.mkdir()
    (keepers / "secret.png").write_bytes(records[0].file_path.read_bytes())
    base = ["compare", "-i", str(folder), "--csv"]
    result = runner.invoke(
        cli.app, [*base, "--group-similar", "--keepers", str(keepers)]
    )
    assert result.exit_code == 0, result.output
    rows = list(csv.DictReader(result.stdout.splitlines()))
    assert len(rows) == 8 and all(len(r) == 12 for r in rows)
    for row in rows:
        assert row["group_similar"] == row["exploratory"] == row["keeper_count"] == "1"
        assert row["total_input"] == "10"
        assert [row[f"budget_at_{i}"] for i in [10, 20, 30]] == ["1", "2", "3"]
    assert "secret" not in result.stdout and str(folder) not in result.stdout
    assert not any(photo.image_id in result.stdout for photo in records)
    sealed = runner.invoke(cli.app, [*base, "--check-blind"])
    assert sealed.exit_code == 0
    for row in csv.DictReader(sealed.stdout.splitlines()):
        assert row["group_similar"] == row["exploratory"] == "0"
        assert row["keeper_count"] == "2"


def test_one_damaged_local_rating_only_excludes_its_own_model(saved):
    db, _, records, picks = saved
    with sqlite3.connect(db.db_path) as connection:
        connection.execute(
            "UPDATE normalized_attributes SET sharpness = 9 WHERE image_id = ? AND model_name = ?",
            (picks[0], QwenLocalClient.model_name),
        )
    rows = compare_saved(records, picks, db)
    assert len(rows) == 6
    assert not any(row.method.startswith("Qwen") for row in rows)
    assert next(r.hits_at_30 for r in rows if r.method == "Quick · Portfolio") == 2
    assert db.get_keepers(collection_id(records)) == sorted(picks)


def test_invalid_metadata_cannot_change_shortlist_or_trigger_new_requests(saved):
    db, _, records, picks = saved
    version = f"{QuickClient.model_name}@{QuickClient.model_version}"
    for record in records:
        db.store_metadata(record.image_id, ImageMetadata(description="saved"), version)
    with sqlite3.connect(db.db_path) as connection:
        connection.execute(
            "UPDATE image_metadata SET date_taken = 'bad date', latitude = 'unknown' "
            "WHERE image_id = ?",
            (picks[-1],),
        )
    with patch.object(QuickClient, "analyze_metadata", side_effect=AssertionError):
        pipeline = ScoringPipeline(get_default_config(), db, QuickClient())
        scores = photo_scores(records, pipeline)
    assert len(scores) == pipeline.hits == len(records)
    chosen = {r.image_id for r in shortlist(scores, "standout", 3)}
    row = next(
        r for r in compare_saved(records, picks, db) if r.method == "Quick · Standout"
    )
    assert len(chosen.intersection(picks)) == row.hits_at_30 == 2
    assert db.get_metadata(picks[-1], version) == ImageMetadata(description="saved")
    bulk = db.list_all_metadata_for(picks, version)
    assert bulk == dict.fromkeys(picks, ImageMetadata(description="saved"))
    assert db.get_keepers(collection_id(records)) == sorted(picks)


def test_model_only_diagnostic_keeps_skipped_choices_in_the_denominator(saved):
    db, folder, records, picks = saved
    version = (QwenLocalClient.model_name, QwenLocalClient.model_version)
    assert qwen.orders(records, db)["Model alone"] == []
    for r in records:
        db.store_inference(r.image_id, *version, {"critique": "A model review"})
    before = qwen.orders(records, db)
    assert before["Model alone"] == before["Qwen Standout"]
    # Pixel estimates can happen to invert to whole numbers even when no
    # inference occurred. Do not attribute those judgments to the model.
    db.store_inference(
        picks[0], *version, {"critique": "No detail. Local AI was skipped."}
    )
    bypassed = qwen.orders(records, db)
    assert picks[0] not in bypassed["Model alone"]
    assert bypassed["Qwen Standout"] == before["Qwen Standout"]
    db.store_inference(picks[0], *version, {"critique": "A model review"})
    with sqlite3.connect(db.db_path) as connection:
        connection.execute(
            "UPDATE normalized_attributes SET sharpness = 0.1 WHERE image_id = ? AND model_name = ?",
            (picks[0], QuickClient.model_name),
        )
    after = qwen.orders(records[::-1], db)
    assert after["Qwen Standout"] == before["Qwen Standout"]
    assert after["Model alone"] == [
        key for key in before["Model alone"] if key != picks[0]
    ]
    shutil.copyfile(db.db_path, folder.parent / "eval.db")
    with (
        patch.object(qwen, "inputs", return_value={"album": records}),
        patch.object(qwen, "answers", return_value={"album": picks}),
    ):
        report = qwen.run(folder.parent, "dev")["album"]["Model alone"]
    assert report == {
        "hits": 1,
        "unscored": 1,
        "min_review_for_90": None,
        "keeper_count": 2,
        "budget": 3,
    }


def test_comparison_cli_and_qwen_replay_after_weights_removal(saved, tmp_path):
    _, folder, records, _ = saved
    runner = CliRunner()
    keepers = tmp_path / "picks"
    keepers.mkdir()
    (keepers / "img.png").write_bytes(records[0].file_path.read_bytes())
    base = ["compare", "-i", str(folder)]
    sealed = runner.invoke(cli.app, [*base, "--check-blind"])
    assert sealed.exit_code == 0, sealed.output
    assert "10 distinct photos, 2 keepers" in sealed.output
    assert "Apple Vision + Curator" in sealed.output and "100.0%" in sealed.output
    assert "Qwen · Standout" in sealed.output
    imported = runner.invoke(cli.app, [*base, "--keepers", str(keepers)])
    assert imported.exit_code == 0 and "10 distinct photos, 1 keeper" in imported.output
    for flags in (
        [],
        ["--keepers", str(folder)],
        ["--keepers", str(keepers), "--check-blind"],
    ):
        assert runner.invoke(cli.app, [*base, *flags]).exit_code != 0
    out = tmp_path / "out"
    result = runner.invoke(
        cli.app,
        [
            "triage",
            "-i",
            str(folder),
            "-o",
            str(out),
            "--backend",
            "local",
            "--check-blind",
            "--top",
            "30%",
        ],
    )
    assert result.exit_code == 0, result.output
    assert (
        "Cached reviews: 10" in result.output and "Keeper recall: 2/2" in result.output
    )
    assert {p.resolve() for p in out.iterdir()} == {r.file_path for r in records[7:]}
