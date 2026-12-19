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
from photo_score.inference.errors import InvalidReview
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
from photo_score.triage.comparison import compare_saved, comparison_details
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


@pytest.mark.parametrize("grouped", [False, True])
def test_positions_only_cover_keepers_and_reproduce_aggregate_rows(saved, grouped):
    db, _, records, picks = saved
    with patch("photo_score.triage.comparison.visual_groups", return_value=[picks]):
        rows, positions, combined = comparison_details(
            records, picks, db, group_similar=grouped
        )
    assert set(positions) == set(picks)
    assert positions[picks[0]]["Apple Vision"] == (10 if grouped else 3)
    assert positions[picks[1]]["Apple Vision"] == 1
    assert positions[picks[1]]["Curator"] == 10
    assert combined.hits == sum(min(r.values()) <= 3 for r in positions.values())
    for row in rows:
        ranks = [positions[key][row.method] for key in picks]
        assert [sum(rank <= n for rank in ranks) for n in (1, 2, 3)] == [
            row.hits_at_10,
            row.hits_at_20,
            row.hits_at_30,
        ]
        assert max(ranks) == row.min_review_for_90


def test_combining_lists_counts_each_photo_once_and_keeps_misses_private(saved):
    db, folder, records, _ = saved
    ids = [r.image_id for r in records]
    orders = [ids, ids[1:] + ids[:1], ids]
    picks = [ids[i] for i in [3, 0, 9, 4]]
    scores = [
        (f"Ranking {i}", {key: -j for j, key in enumerate(order)})
        for i, order in enumerate(orders)
    ]
    with patch("photo_score.triage.comparison.saved_scores", return_value=scores):
        complete = comparison_details(records, picks, db)
        assert complete.combined_at_30.model_dump() == {
            "reviewed": 4,
            "hits": 2,
            "missed_ids": [ids[4], ids[9]],
        }
        changed = comparison_details(
            records, picks, db, primary_order=("Ranking 1", ids)
        )
        assert changed.combined_at_30.reviewed == 3
        assert changed.combined_at_30.hits == 1
        result = CliRunner().invoke(
            cli.app, ["compare", "-i", str(folder), "--check-blind"]
        )
        assert result.exit_code == 0
        assert (
            "4/10 photos (budget 3) and find 0/2 keepers. 2 would still be missed."
            in result.output
        )
        assert ".png" not in result.output and not any(i in result.output for i in ids)
    with patch("photo_score.triage.comparison.saved_scores", return_value=scores[:1]):
        assert comparison_details(records, picks, db).combined_at_30 is None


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


def test_repaired_cache_cannot_replace_the_actual_primary_order(saved):
    db, _, records, picks = saved
    order = [r.image_id for r in records[::-1]]
    name = "Qwen · Standout"
    for prior in (order, order[1:], order[::-1]):
        rows, positions, _ = comparison_details(
            records, picks, db, primary_order=(name, prior)
        )
        assert (name in {r.method for r in rows}) == (prior == order)
        for key in picks:
            assert (name in positions[key]) == (prior == order)
            assert "Quick · Standout" in positions[key]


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
    assert len(rows) == 8 and all(len(r) == 14 for r in rows)
    for row in rows:
        assert row["group_similar"] == row["exploratory"] == row["keeper_count"] == "1"
        assert row["total_input"] == "10"
        assert row["budget_at_5"] == row["hits_at_5"] == "0"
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


def test_technical_ranking_survives_an_unusable_local_critique(saved, tmp_path):
    db, folder, records, _ = saved
    expected = sorted(records, key=lambda r: r.image_id)
    winner = expected[0]
    keepers = tmp_path / "chosen"
    keepers.mkdir()
    shutil.copyfile(winner.file_path, keepers / "keeper.png")
    # Neither visual model is complete, but all technical measurements exist.
    with sqlite3.connect(db.db_path) as connection:
        connection.executemany(
            "DELETE FROM normalized_attributes WHERE image_id = ? AND model_name = ?",
            [
                (winner.image_id, QwenLocalClient.model_name),
                (expected[1].image_id, QuickClient.model_name),
            ],
        )

    class FailedCritique(QuickClient):
        model_name = QwenLocalClient.model_name
        model_version = QwenLocalClient.model_version

        def analyze_image(self, image_id, *args):
            assert image_id == winner.image_id
            raise InvalidReview("missing critique")

    out = tmp_path / "shortlist"
    with patch.object(cli, "create_inference_client", return_value=FailedCritique()):
        result = CliRunner().invoke(
            cli.app,
            [
                "triage",
                "-i",
                str(folder),
                "-o",
                str(out),
                "--backend",
                "local",
                "--criteria",
                "quality",
                "--keepers",
                str(keepers),
                "--top",
                "30%",
            ],
        )
    assert result.exit_code == 0, result.output
    assert "Qwen could not critique 1 photo" in result.output
    assert "Keeper recall: 1/1" in result.output
    assert {p.resolve() for p in out.iterdir()} == {r.file_path for r in expected[:3]}
    rows = {r.method: r for r in compare_saved(records, [winner.image_id], db)}
    assert rows["Technical quality"].min_review_for_90 == 1
    assert not any(m.startswith(("Qwen", "Quick")) for m in rows)

    # Remove the last measurement for the winner. The comparison must omit
    # the incomplete technical method as well as both incomplete visual sets.
    with sqlite3.connect(db.db_path) as connection:
        connection.execute(
            "DELETE FROM normalized_attributes WHERE image_id = ?", (winner.image_id,)
        )
    assert "Technical quality" not in {
        r.method for r in compare_saved(records, [winner.image_id], db)
    }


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


def test_comparison_at_the_actual_shortlist_size_uses_exact_keepers(saved):
    _, folder, records, _ = saved
    runner = CliRunner()
    base = [
        "compare",
        "-i",
        str(folder),
        "--check-blind",
        "--top",
        "5%",
        "--against",
        "Apple Vision",
    ]
    run = runner.invoke(cli.app, base)
    assert run.exit_code == 0, run.output
    assert "Comparing the first 1 photo per ranking" in run.output
    assert "Combining all" not in run.output
    assert ".png" not in run.output and not any(
        r.image_id in run.output for r in records
    )
    rows = run.output.splitlines()
    assert next(row for row in rows if row.startswith("Curator")).endswith("+0 / -1")
    assert next(row for row in rows if row.startswith("Apple Vision ")).endswith(
        "Reference"
    )
    ranks = runner.invoke(cli.app, [*base, "--keeper-ranks"])
    assert "at rank 1" in ranks.output
    assert "at 30%" not in ranks.output
    # A separate folder must never borrow a slot, even on a small test.
    split = runner.invoke(cli.app, [*base, "--per-folder"])
    assert split.exit_code == 0
    assert "Comparing the first 0 photos per ranking" in split.output
    assert "+0 / -1" not in split.output
    custom = runner.invoke(cli.app, [*base[:-3], "3", "--against", "Curator"])
    assert custom.exit_code == 0
    assert "+2 / -0" in custom.output
    for args in ([*base, "--csv"], [*base[:-1], "Missing"], [*base[:-3], "0%"]):
        assert runner.invoke(cli.app, args).exit_code != 0


@pytest.mark.parametrize(
    "backend,weight,label",
    [
        ("quick", 0, "Library · Local estimate · 0% aesthetic"),
        ("quick", 60, "Quick · Portfolio"),
        ("local", 85, "Library · Qwen · 85% aesthetic"),
    ],
)
def test_compare_replays_the_custom_library_ranking(
    saved, tmp_path, backend, weight, label
):
    _, folder, records, keepers = saved
    runner = CliRunner()
    common = [
        "-i",
        str(folder),
        "--check-blind",
        "--backend",
        backend,
        "--aesthetic-weight",
        str(weight),
        "--group-similar",
    ]
    out = tmp_path / "shortlist"
    triage = runner.invoke(cli.app, ["triage", *common, "--top", "30%", "-o", str(out)])
    assert triage.exit_code == 0, triage.output
    selected = {p.resolve() for p in out.iterdir()}
    hits = sum(r.file_path in selected and r.image_id in keepers for r in records)
    comparison = runner.invoke(cli.app, ["compare", *common, "--csv"])
    assert comparison.exit_code == 0, comparison.output
    rows = list(csv.DictReader(comparison.stdout.splitlines()))
    assert len(rows) == len({row["method"] for row in rows})
    assert rows[0]["method"] == label
    assert int(rows[0]["hits_at_30"]) == hits
    assert rows[0]["group_similar"] == "1"
    text = runner.invoke(cli.app, ["compare", *common, "--top", "5%"])
    assert text.exit_code == 0, text.output
    assert f"compared with {label}." in text.output
    assert next(
        line for line in text.output.splitlines() if line.startswith(label)
    ).endswith("Reference")


def test_compare_custom_library_does_not_substitute_partial_or_other_reviews(saved):
    db, folder, _, picks = saved
    with sqlite3.connect(db.db_path) as connection:
        connection.execute(
            "DELETE FROM normalized_attributes WHERE image_id = ? AND model_name = ?",
            (picks[0], QuickClient.model_name),
        )
    args = ["compare", "-i", str(folder), "--check-blind", "--aesthetic-weight", "85"]
    result = CliRunner().invoke(cli.app, args)
    assert result.exit_code != 0 and "Incomplete quick library" in result.output
    assert CliRunner().invoke(cli.app, [*args, "--backend", "cloud"]).exit_code != 0


def test_keeper_paths_and_ranks_are_opt_in_and_never_part_of_csv(saved):
    _, folder, records, picks = saved
    runner = CliRunner()
    base = ["compare", "-i", str(folder), "--check-blind"]
    for flags in ([], ["--csv"], ["--csv", "--keeper-ranks"]):
        run = runner.invoke(cli.app, [*base, *flags])
        assert (run.exit_code != 0) == ("--keeper-ranks" in flags)
        assert ".png" not in run.output
        assert all(key not in run.output for key in picks)
    details = runner.invoke(cli.app, [*base, "--keeper-ranks"])
    assert details.exit_code == 0, details.output
    assert "first 3 photos at 30%" in details.output
    assert "3  Apple Vision" in details.output
    assert "10  Curator" in details.output
    assert str(folder) not in details.output
    for record in records:
        assert (record.relative_path in details.output) == (record.image_id in picks)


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
