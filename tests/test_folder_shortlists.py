"""A parent directory can contain several independently budgeted shoots."""

import csv
import sqlite3
from io import StringIO
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from photo_score import cli
from photo_score.inference.local import apple, curator
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.triage.collections import (
    collections,
    layout_id,
    rank_collections,
    trial_hash,
)
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import unique_photos
from photo_score.triage.reference import collection_id
from photo_score.triage.selection import keeper_ratings, rank_photos
from photo_score.triage.summary import SummaryGroup, folder_matches, keeper_summary


def test_equal_folders_show_counts_separately_from_cost_and_previews():
    def group(name, hits, size=100):
        order = [f"{name}-{i}" for i in range(size)]
        picks = order[:hits] + order[30 : 40 - hits]
        return SummaryGroup(
            target=30,
            eligible=order[30:],
            report=evaluate_keepers(order, picks, order, reviewed=30),
        )

    tests = [group("first", 10), group("second", 8)]
    for extra, folders in [(set(), 1), ({"first-31"}, 0)]:
        body = keeper_summary(
            tests,
            mode="apple-scenes",
            criteria="keepers",
            per_folder=True,
            grouped=False,
            blind=False,
            issue=None,
            extras=extra,
            loaded=set(),
        )
        assert f"By count  {folders}/2 folders" in body
        assert "Initial matches  18/20 (90.0% overall)." in body
        assert "Target met" not in body
        assert "Folder 2  Below 90% recall" in body
        assert ("Folder 1  Over 30% budget" in body) == bool(extra)
    assert folder_matches([tests[0].report, group("third", 10, 106).report]) is None


def _photos(parent: Path, index: int, n: int):
    parent.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        Image.new("RGB", (22, 18), (index, i, 107)).save(parent / f"{i:02}.png")


@pytest.fixture
def shoots(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setattr(apple, "revision", lambda: "test")
    monkeypatch.setattr(
        apple,
        "assess",
        lambda path: apple.VisionRating(score=1 - int(path.stem) / 100, utility=False),
    )
    root, kept = tmp_path / "album", tmp_path / "kept"
    _photos(root / "day 1", 1, 30)
    _photos(root / "day 2" / "nested", 2, 10)
    _photos(root, 3, 3)
    kept.mkdir()
    for i in range(9):
        name = f"{i:02}.png"
        (kept / name).write_bytes((root / "day 1" / name).read_bytes())
    (kept / "missed.png").write_bytes((root / "day 2/nested/09.png").read_bytes())
    return root, kept


def _invoke(*args):
    return CliRunner().invoke(cli.app, [str(a) for a in args], terminal_width=180)


def test_pooled_ninety_percent_cannot_hide_a_missed_shoot(shoots, tmp_path):
    root, kept = shoots
    output = tmp_path / "picks"
    snapshot = tmp_path / "test.txt"
    run = _invoke(
        "triage",
        "-i",
        root,
        "-o",
        output,
        "--top",
        "30%",
        "--backend",
        "apple",
        "--per-folder",
        "--keepers",
        kept,
        "--test-summary",
        snapshot,
    )
    assert run.exit_code == 0, (run.output, run.exception)
    assert "No keepers in this folder. Recall unmeasured" in run.output
    assert "Keeper recall: 9/9 (100.0%) in 9/30" in run.output
    assert "Keeper recall: 0/1 (0.0%) in 3/10" in run.output
    assert "Folders meeting both targets: 1/3. Unmeasured: 1." in run.output
    assert "Initial matches" not in run.output
    assert "Keeper recall: 9/10" not in run.output
    text = snapshot.read_text()
    assert "Folder 1  Unmeasured" in text
    assert "Folder 2  Numeric thresholds met at export (CLI)" in text
    assert "Folder 3  Below 90% recall" in text
    assert "Exact keeper recall  9/9 (100.0%). Required hits 9." in text
    assert "Review  3/10 photos (30.0%). Limit 3." in text
    assert "Target met" not in text and "9/10" not in text
    assert all(value not in text for value in (str(root), ".png", "nested", "day 1"))
    expected = {root / "day 1" / f"{i:02}.png" for i in range(9)}
    expected.update(root / "day 2/nested" / f"{i:02}.png" for i in range(3))
    assert {p.resolve() for p in output.iterdir() if p.is_symlink()} == expected

    compare = ("compare", "-i", root, "--keepers", kept)
    result = _invoke(*compare, "--per-folder", "--keeper-ranks")
    assert result.exit_code == 0, (result.output, result.exception)
    assert result.output.count("Folder: ") == 3
    assert "No keepers in this folder" in result.output
    assert "day 2/nested/09.png" in result.output
    for extra in [("--per-folder", "--csv"), ("--folder", ".."), ("--folder", ".")]:
        assert _invoke(*compare, *extra).exit_code != 0
    export = _invoke(*compare, "--csv", "--folder", "day 2/nested")
    assert export.exit_code == 0, (export.output, export.exception)
    assert "day 2" not in export.stdout and ".png" not in export.stdout
    (row,) = csv.DictReader(StringIO(export.stdout))
    assert (
        row["total_input"],
        row["keeper_count"],
        row["budget_at_30"],
        row["hits_at_30"],
    ) == ("10", "1", "3", "0")

    retry = _invoke(
        "triage",
        "-i",
        root,
        "-o",
        tmp_path / "second",
        "--top",
        "30%",
        "--backend",
        "apple",
        "--keepers",
        kept,
        "--test-summary",
        tmp_path / "second.txt",
    )
    assert "Exploratory comparison" in retry.output
    assert "Collection  Exploratory comparison" in (tmp_path / "second.txt").read_text()


def test_summary_file_cannot_overwrite_a_file_or_alter_a_collection(shoots, tmp_path):
    root, kept = shoots
    existing = tmp_path / "existing.txt"
    existing.write_text("unchanged")
    output = tmp_path / "out"
    cmd = ("triage", "-i", root, "-o", output, "--top", "30%", "--test-summary")
    assert _invoke(*cmd, tmp_path / "a.txt").exit_code != 0
    for path in (root / "out.txt", kept / "out.txt", existing, tmp_path / "out.png"):
        assert _invoke(*cmd, path, "--keepers", kept).exit_code != 0
    assert not output.exists()
    assert not (root / "out.txt").exists()
    assert not (kept / "out.txt").exists()
    assert existing.read_text() == "unchanged"


def test_extras_survive_restart_and_aliases_without_leaking_into_other_trials(tmp_path):
    db = tmp_path / "stored.db"
    ids = [f"private-{i}" for i in range(1250)]
    seen = {ids[0], ids[623], ids[-1]}
    trial = b"first"
    assert cache.Cache(db).reviewed_extras("set", trial, ids, opened=seen) == seen
    restored = cache.Cache(db)
    assert restored.reviewed_extras("set", trial, reversed(ids), opened=seen) == seen
    assert not restored.reviewed_extras("set", b"second", ids)
    assert not restored.reviewed_extras("other", trial, ids)
    with pytest.raises(ValueError):
        restored.reviewed_extras("set", trial, ids, opened=[ids[3], "unrelated"])
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT * FROM keeper_extras").fetchall()
    assert len(rows) == 3 and all(len(row) == 1 and len(row[0]) == 32 for row in rows)
    assert b"private-" not in db.read_bytes()


def test_cli_counts_previous_desktop_extras_without_rewriting_the_hits(
    shoots, tmp_path
):
    root, kept = shoots
    records = discover_images(root)
    db = cache.Cache()
    ratings, _ = keeper_ratings(records, db, mode="apple", per_folder=True)
    lists = rank_collections(
        collections(records, "30%", per_folder=True), ratings, db, group_similar=False
    )
    first = trial_hash(lists, "apple", "keepers", False)
    more = [
        photo.image_id
        for row in lists
        for photo in row.ranking.ordered[row.scope.target :]
    ]
    extra = lists[1].ranking.ordered[9].image_id
    db.reviewed_extras(collection_id(records), first, more, opened=[extra])
    report = tmp_path / "snapshot.txt"
    run = _invoke(
        "triage",
        "-i",
        root,
        "-o",
        tmp_path / "selected",
        "--backend",
        "apple",
        "--top",
        "30%",
        "--per-folder",
        "--keepers",
        kept,
        "--test-summary",
        report,
    )
    assert run.exit_code == 0, run.output
    assert "Keeper recall: 9/9 (100.0%) in 9/30" in run.output
    assert "1 extra photo opened in the desktop test: 10/30" in run.output
    assert "90% recall within 30% review: over budget" in run.output
    assert "Folders meeting both targets: 0/3" in run.output
    assert "Folder 2  Over 30% budget" in report.read_text()
    assert "Review  10/30 photos (33.33%). Limit 9." in report.read_text()


def test_small_shoots_round_down_even_if_no_slots_remain(shoots, tmp_path):
    root, kept = shoots
    output = tmp_path / "empty"
    cmd = (
        "triage",
        "-i",
        root,
        "-o",
        output,
        "--top",
        "1%",
        "--per-folder",
        "--backend",
        "apple",
    )
    assert _invoke(*cmd).exit_code != 0
    run = _invoke(*cmd, "--keepers", kept)
    assert run.exit_code == 0, (run.output, run.exception)
    assert "0/9 (0.0%) in 0/30" in run.output
    assert "Folders meeting both targets: 0/3" in run.output
    assert not output.exists()


def test_moves_without_a_score_change_the_split_but_renames_do_not(shoots):
    root, _ = shoots
    db = cache.Cache()

    def trial():
        photos = discover_images(root)
        scopes = collections(photos, "30%", per_folder=True)
        assert sorted(s.target for s in scopes) == [0, 3, 9]
        rows = rank_collections(scopes, {}, db, group_similar=False)
        return layout_id(photos), trial_hash(rows, "quick", "standout", False)

    original = trial()
    a = root / "day 1"
    b = (root / "day 2").rename(root / "another day") / "nested"
    (a / "00.png").rename(a / "copy.png")
    assert trial() == original
    (a / "copy.png").rename(b / "copy.png")
    (b / "09.png").rename(a / "moved.png")
    moved = trial()
    assert moved[0] != original[0] and moved[1] != original[1]


def test_duplicate_in_the_same_folder_is_one_photo_across_folders_is_ambiguous(
    shoots, tmp_path
):
    root, _ = shoots
    sample = (root / "00.png").read_bytes()
    (root / "copy.png").write_bytes(sample)
    assert len(unique_photos(discover_images(root), separate_folders=True)) == 43
    (root / "day 1" / "copy.png").write_bytes(sample)
    assert len(unique_photos(discover_images(root))) == 43
    with pytest.raises(ValueError, match="more than one folder"):
        unique_photos(discover_images(root), separate_folders=True)
    err = _invoke(
        "triage", "-i", root, "-o", tmp_path / "out", "--top", "30%", "--per-folder"
    )
    assert err.exit_code != 0 and "more than one folder" in err.output


def test_blend_grouping_and_count_cutoffs_match_independent_runs(shoots):
    root, _ = shoots
    records = discover_images(root)
    db = cache.Cache()

    def assess(path):
        return curator.Assessment(score=int(path.stem) / 100, embedding="A" * 4096)

    ratings, _ = keeper_ratings(
        records, db, assess, mode="apple-curator", per_folder=True
    )
    global_scores, _ = keeper_ratings(records, db, assess, mode="apple-curator")
    assert global_scores != ratings
    scopes = collections(records, "5", per_folder=True)
    rows = rank_collections(scopes, ratings, db, group_similar=True)
    assert [len(row.picks) for row in rows] == [3, 5, 5]
    for row in rows:
        local = row.scope.records
        scores, hits = keeper_ratings(local, db, assess, mode="apple-curator")
        assert hits == len(local)
        assert scores == row.ranking.ratings
        assert row.ranking == rank_photos(local, scores, db, group_similar=True)
